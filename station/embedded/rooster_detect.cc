// rooster_detect.cc — YAMNet-based rooster crow detector for LicheeRV Nano
// Usage: arecord -Dhw:0,0 -f S16_LE -r 16000 -c 1 -t raw | ./rooster_detect [options]
//
// Options:
//   -m <path>    Model file (default: yamnet.tflite)
//   -t <float>   Detection threshold (default: 0.25)
//   -g <float>   Merge gap in seconds (default: 2.0)
//   -o <path>    CSV output file (default: stdout)
//   -c <dir>     Save clips to directory
//   -v           Verbose (print every frame score)
//
// Build (cross-compile for RISC-V):
//   See README.md in this directory for full build instructions.

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <ctime>
#include <csignal>
#include <cerrno>

#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/micro/system_setup.h"

// --- Constants ---
static const int kSampleRate = 16000;
static const int kWindowSamples = 15600;   // 0.975s, one YAMNet frame
static const int kHopSamples = 7680;       // ~0.48s hop
static const int kNumClasses = 521;
static const int kClassCrowing = 96;       // "Crowing, cock-a-doodle-doo"
static const int kClassChicken = 94;       // "Chicken, rooster"

// Arena size for TFLite Micro — 4MB should be enough for MobileNet-v1
static const int kArenaSize = 4 * 1024 * 1024;

// --- Globals ---
static volatile bool g_running = true;

static void signal_handler(int) { g_running = false; }

// --- Load model file ---
static uint8_t* load_file(const char* path, size_t* out_size) {
    FILE* f = fopen(path, "rb");
    if (!f) {
        fprintf(stderr, "ERROR: Cannot open model: %s (%s)\n", path, strerror(errno));
        return nullptr;
    }
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);

    uint8_t* buf = (uint8_t*)malloc(sz);
    if (!buf) {
        fprintf(stderr, "ERROR: Cannot allocate %ld bytes for model\n", sz);
        fclose(f);
        return nullptr;
    }
    size_t rd = fread(buf, 1, sz, f);
    fclose(f);
    if ((long)rd != sz) {
        fprintf(stderr, "ERROR: Short read: %zu / %ld\n", rd, sz);
        free(buf);
        return nullptr;
    }
    *out_size = sz;
    return buf;
}

// --- WAV clip writer ---
static void write_wav_clip(const char* dir, const char* timestamp,
                           const int16_t* pcm, int num_samples) {
    char path[512];
    snprintf(path, sizeof(path), "%s/crow_%s.wav", dir, timestamp);

    FILE* f = fopen(path, "wb");
    if (!f) return;

    int data_size = num_samples * 2;
    int file_size = 44 + data_size;

    // WAV header
    uint8_t hdr[44] = {};
    memcpy(hdr, "RIFF", 4);
    *(uint32_t*)(hdr + 4) = file_size - 8;
    memcpy(hdr + 8, "WAVEfmt ", 8);
    *(uint32_t*)(hdr + 16) = 16;        // fmt chunk size
    *(uint16_t*)(hdr + 20) = 1;         // PCM
    *(uint16_t*)(hdr + 22) = 1;         // mono
    *(uint32_t*)(hdr + 24) = kSampleRate;
    *(uint32_t*)(hdr + 28) = kSampleRate * 2;
    *(uint16_t*)(hdr + 32) = 2;         // block align
    *(uint16_t*)(hdr + 34) = 16;        // bits per sample
    memcpy(hdr + 36, "data", 4);
    *(uint32_t*)(hdr + 40) = data_size;

    fwrite(hdr, 1, 44, f);
    fwrite(pcm, 2, num_samples, f);
    fclose(f);

    fprintf(stderr, "CLIP: %s\n", path);
}

// --- RMS in dBFS ---
static float compute_rms_dbfs(const int16_t* pcm, int n) {
    double sum = 0.0;
    for (int i = 0; i < n; i++) {
        double s = pcm[i] / 32768.0;
        sum += s * s;
    }
    double rms = sqrt(sum / n);
    if (rms < 1e-10) return -100.0f;
    return (float)(20.0 * log10(rms));
}

// --- Timestamp helpers ---
static void format_utc(time_t t, char* buf, int len) {
    struct tm tm;
    gmtime_r(&t, &tm);
    strftime(buf, len, "%Y-%m-%dT%H:%M:%SZ", &tm);
}

static void format_local(time_t t, char* buf, int len) {
    struct tm tm;
    localtime_r(&t, &tm);
    strftime(buf, len, "%Y-%m-%d %H:%M:%S", &tm);
}

// --- Main ---
int main(int argc, char** argv) {
    // Defaults
    const char* model_path = "yamnet.tflite";
    float threshold = 0.25f;
    float merge_gap = 2.0f;
    const char* csv_path = nullptr;
    const char* clip_dir = nullptr;
    bool verbose = false;

    // Parse args
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-m") && i+1 < argc) model_path = argv[++i];
        else if (!strcmp(argv[i], "-t") && i+1 < argc) threshold = atof(argv[++i]);
        else if (!strcmp(argv[i], "-g") && i+1 < argc) merge_gap = atof(argv[++i]);
        else if (!strcmp(argv[i], "-o") && i+1 < argc) csv_path = argv[++i];
        else if (!strcmp(argv[i], "-c") && i+1 < argc) clip_dir = argv[++i];
        else if (!strcmp(argv[i], "-v")) verbose = true;
        else {
            fprintf(stderr, "Usage: %s [-m model.tflite] [-t threshold] [-g merge_gap] [-o out.csv] [-c clip_dir] [-v]\n", argv[0]);
            return 1;
        }
    }

    signal(SIGINT, signal_handler);
    signal(SIGTERM, signal_handler);

    // Load model
    fprintf(stderr, "Loading model: %s\n", model_path);
    size_t model_size = 0;
    uint8_t* model_buf = load_file(model_path, &model_size);
    if (!model_buf) return 1;
    fprintf(stderr, "Model loaded: %zu bytes\n", model_size);

    const tflite::Model* model = tflite::GetModel(model_buf);
    if (!model) {
        fprintf(stderr, "ERROR: Invalid TFLite model\n");
        return 1;
    }

    // Set up op resolver — YAMNet uses exactly 14 builtin ops
    tflite::MicroMutableOpResolver<14> resolver;
    resolver.AddSlice();
    resolver.AddReshape();
    resolver.AddGather();
    resolver.AddMul();
    resolver.AddPad();
    resolver.AddFullyConnected();
    resolver.AddAdd();
    resolver.AddSqrt();
    resolver.AddLog();
    resolver.AddSplit();
    resolver.AddConv2D();
    resolver.AddDepthwiseConv2D();
    resolver.AddMean();
    resolver.AddLogistic();

    // Allocate arena
    uint8_t* arena = (uint8_t*)malloc(kArenaSize);
    if (!arena) {
        fprintf(stderr, "ERROR: Cannot allocate %d bytes for arena\n", kArenaSize);
        return 1;
    }

    // Create interpreter
    tflite::MicroInterpreter interpreter(model, resolver, arena, kArenaSize);
    TfLiteStatus status = interpreter.AllocateTensors();
    if (status != kTfLiteOk) {
        fprintf(stderr, "ERROR: AllocateTensors failed\n");
        return 1;
    }

    // Verify input/output
    TfLiteTensor* input = interpreter.input(0);
    TfLiteTensor* output = interpreter.output(0);

    fprintf(stderr, "Input:  dims=%d, shape=[%d], type=%d\n",
            input->dims->size, input->dims->data[0], input->type);
    fprintf(stderr, "Output: dims=%d, shape=[%d,%d], type=%d\n",
            output->dims->size, output->dims->data[0],
            output->dims->size > 1 ? output->dims->data[1] : -1,
            output->type);
    fprintf(stderr, "Arena used: %zu / %d bytes\n",
            interpreter.arena_used_bytes(), kArenaSize);

    if (input->dims->data[0] != kWindowSamples) {
        fprintf(stderr, "WARNING: Expected input size %d, got %d\n",
                kWindowSamples, input->dims->data[0]);
    }

    // Open CSV output
    FILE* csv_out = stdout;
    if (csv_path) {
        csv_out = fopen(csv_path, "a");
        if (!csv_out) {
            fprintf(stderr, "ERROR: Cannot open CSV: %s\n", csv_path);
            return 1;
        }
    }

    // Write CSV header if file is empty
    if (csv_path) {
        fseek(csv_out, 0, SEEK_END);
        if (ftell(csv_out) == 0) {
            fprintf(csv_out, "start_utc,start_local,duration_s,max_crow_score,max_chicken_score,rms_dbfs,clip\n");
            fflush(csv_out);
        }
    } else {
        fprintf(csv_out, "start_utc,start_local,duration_s,max_crow_score,max_chicken_score,rms_dbfs,clip\n");
        fflush(csv_out);
    }

    // Audio buffer: ring buffer for sliding window
    static const int kMaxClipSamples = kSampleRate * 10;  // max 10s clip
    int16_t* pcm_ring = (int16_t*)calloc(kMaxClipSamples, sizeof(int16_t));
    int ring_write = 0;
    int ring_total = 0;

    // Read buffer for stdin
    int16_t read_buf[kHopSamples];

    // Inference window
    float* input_data = input->data.f;

    // Event tracking for merge
    bool in_event = false;
    time_t event_start_time = 0;
    int event_start_sample = 0;
    int event_last_detect_sample = 0;
    float event_max_crow = 0.0f;
    float event_max_chicken = 0.0f;

    int merge_gap_samples = (int)(merge_gap * kSampleRate);

    fprintf(stderr, "Listening... threshold=%.2f, merge_gap=%.1fs\n", threshold, merge_gap);
    fprintf(stderr, "Pipe audio: arecord -Dhw:0,0 -f S16_LE -r 16000 -c 1 -t raw | %s\n", argv[0]);

    time_t start_wall = time(nullptr);
    int frames_processed = 0;

    while (g_running) {
        // Read one hop worth of samples
        size_t to_read = kHopSamples;
        size_t got = fread(read_buf, sizeof(int16_t), to_read, stdin);
        if (got == 0) {
            if (feof(stdin)) {
                fprintf(stderr, "EOF on stdin\n");
                break;
            }
            continue;
        }

        // Store in ring buffer
        for (size_t i = 0; i < got; i++) {
            pcm_ring[ring_write % kMaxClipSamples] = read_buf[i];
            ring_write++;
        }
        ring_total += got;

        // Need at least one full window before first inference
        if (ring_total < kWindowSamples) continue;

        // Build inference window from ring buffer
        int window_start = ring_write - kWindowSamples;
        for (int i = 0; i < kWindowSamples; i++) {
            int idx = (window_start + i) % kMaxClipSamples;
            if (idx < 0) idx += kMaxClipSamples;
            input_data[i] = pcm_ring[idx] / 32768.0f;
        }

        // Run inference
        status = interpreter.Invoke();
        if (status != kTfLiteOk) {
            fprintf(stderr, "WARNING: Invoke failed at frame %d\n", frames_processed);
            continue;
        }

        // Read scores
        const float* scores = output->data.f;
        float crow_score = scores[kClassCrowing];
        float chicken_score = scores[kClassChicken];

        bool detected = (crow_score >= threshold) || (chicken_score >= threshold);
        time_t now = time(nullptr);

        if (verbose) {
            fprintf(stderr, "[%d] crow=%.3f chicken=%.3f %s\n",
                    frames_processed, crow_score, chicken_score,
                    detected ? "<<< DETECTED" : "");
        }

        if (detected) {
            if (!in_event) {
                in_event = true;
                event_start_time = now;
                event_start_sample = ring_write - kWindowSamples;
                event_max_crow = crow_score;
                event_max_chicken = chicken_score;
            } else {
                if (crow_score > event_max_crow) event_max_crow = crow_score;
                if (chicken_score > event_max_chicken) event_max_chicken = chicken_score;
            }
            event_last_detect_sample = ring_write;
        }

        // Check if event ended (gap exceeded)
        if (in_event && !detected) {
            int gap = ring_write - event_last_detect_sample;
            if (gap >= merge_gap_samples) {
                float duration = (float)(event_last_detect_sample - event_start_sample) / kSampleRate;
                if (duration < 0.1f) duration = 0.975f;

                int clip_start = event_start_sample;
                int clip_len = event_last_detect_sample - event_start_sample;
                if (clip_len > kMaxClipSamples) clip_len = kMaxClipSamples;
                if (clip_len < kWindowSamples) clip_len = kWindowSamples;

                int16_t* clip_pcm = (int16_t*)malloc(clip_len * sizeof(int16_t));
                for (int i = 0; i < clip_len; i++) {
                    int idx = (clip_start + i) % kMaxClipSamples;
                    if (idx < 0) idx += kMaxClipSamples;
                    clip_pcm[i] = pcm_ring[idx];
                }

                float rms = compute_rms_dbfs(clip_pcm, clip_len);

                char utc_str[32], local_str[32];
                format_utc(event_start_time, utc_str, sizeof(utc_str));
                format_local(event_start_time, local_str, sizeof(local_str));

                char clip_name[64] = "";
                if (clip_dir) {
                    char ts[32];
                    struct tm tm;
                    gmtime_r(&event_start_time, &tm);
                    strftime(ts, sizeof(ts), "%Y%m%d_%H%M%S", &tm);
                    snprintf(clip_name, sizeof(clip_name), "crow_%s.wav", ts);
                    write_wav_clip(clip_dir, ts, clip_pcm, clip_len);
                }

                fprintf(csv_out, "%s,%s,%.1f,%.3f,%.3f,%.1f,%s\n",
                        utc_str, local_str, duration,
                        event_max_crow, event_max_chicken, rms, clip_name);
                fflush(csv_out);

                fprintf(stderr, "EVENT: %s dur=%.1fs crow=%.3f chicken=%.3f rms=%.1f dBFS\n",
                        local_str, duration, event_max_crow, event_max_chicken, rms);

                free(clip_pcm);
                in_event = false;
            }
        }

        frames_processed++;
    }

    // Flush any pending event
    if (in_event) {
        float duration = (float)(event_last_detect_sample - event_start_sample) / kSampleRate;
        if (duration < 0.1f) duration = 0.975f;

        char utc_str[32], local_str[32];
        format_utc(event_start_time, utc_str, sizeof(utc_str));
        format_local(event_start_time, local_str, sizeof(local_str));

        fprintf(csv_out, "%s,%s,%.1f,%.3f,%.3f,0.0,\n",
                utc_str, local_str, duration,
                event_max_crow, event_max_chicken);
        fflush(csv_out);
        fprintf(stderr, "EVENT (final): %s dur=%.1fs\n", local_str, duration);
    }

    fprintf(stderr, "Processed %d frames in %ld seconds\n",
            frames_processed, time(nullptr) - start_wall);

    if (csv_path && csv_out) fclose(csv_out);
    free(arena);
    free(model_buf);
    free(pcm_ring);
    return 0;
}
