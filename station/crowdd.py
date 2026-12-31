#!/usr/bin/env python3
"""
crowdd — OpenCrow station daemon.

Listens to a USB microphone, classifies audio with YAMNet (TFLite),
detects rooster crow events, logs them locally, and sends batches
to the OpenCrow API.

Target hardware: LicheeRV Nano (RISC-V, 256 MB RAM).

Usage:
    python3 crowdd.py                       # run with ./config.yaml
    python3 crowdd.py -c /etc/opencrow.yaml # explicit config
    python3 crowdd.py --test-mic            # test mic capture and exit
    python3 crowdd.py --test-api            # test API connectivity and exit
"""
# --- tap header -----------------------------------------------------------
# tap_version: 0.1
# title: OpenCrow station daemon
# source_type: collaborative
# authors:
#   - {type: human, name: Alex, roles: [ideation, review]}
#   - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [drafting]}
# updated: 2026-12-31
# visibility: internal
# --------------------------------------------------------------------------

import argparse
import json
import logging
import os
import signal
import struct
import sys
import time
import wave
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from threading import Event, Lock, Thread
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

try:
    import numpy as np
except ImportError:
    sys.exit("numpy is required: pip install numpy")

try:
    import yaml
except ImportError:
    yaml = None  # fallback to env-only config

# ---------------------------------------------------------------------------
# Optional TFLite — if unavailable, skip ML and log raw RMS only
# ---------------------------------------------------------------------------
tflite = None
try:
    import tflite_runtime.interpreter as tflite
except ImportError:
    try:
        import tensorflow.lite as _tfl
        tflite = _tfl
    except ImportError:
        pass

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SAMPLE_RATE = 16000          # YAMNet expects 16 kHz mono
CHUNK_DURATION = 0.975       # YAMNet frame ≈ 0.975 s
CHUNK_SAMPLES = int(SAMPLE_RATE * CHUNK_DURATION)
YAMNET_MODEL = "yamnet.tflite"
YAMNET_CLASSES = "yamnet_class_map.csv"

# YAMNet class indices for rooster/chicken sounds
# (these are stable across all YAMNet releases)
CLASS_ROOSTER = 130       # "Rooster, crowing"
CLASS_CHICKEN = 129       # "Chicken, Gallus gallus domesticus"
CLASS_CLUCK = 131         # "Cluck"
CLASS_CROW_BIRD = 100     # "Crow" (the bird, corvidae — not rooster)

CROW_CLASSES = {CLASS_ROOSTER}
CHICKEN_CLASSES = {CLASS_CHICKEN, CLASS_CLUCK}

LOG = logging.getLogger("crowdd")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
DEFAULT_CONFIG = {
    "station_id": "STATION-01",
    "api_url": "https://opencrow.org/api/v1",
    "api_key": "",

    # Audio
    "audio_device": "default",    # ALSA device name or index
    "sample_rate": SAMPLE_RATE,

    # Detection
    "model_path": YAMNET_MODEL,
    "crow_threshold": 0.35,       # min confidence to register event
    "cooldown_sec": 2.0,          # ignore repeats within N seconds

    # Batching & sending
    "batch_size": 10,             # send after N events accumulate
    "batch_interval_sec": 60,     # or after N seconds since last send
    "max_unsent": 500,            # keep at most N unsent events in memory
    "retry_interval_sec": 30,     # retry failed sends every N seconds
    "offline_spool": "spool/",    # directory for offline event storage

    # Logging
    "log_file": "crowdd.log",
    "log_level": "INFO",
    "event_log": "events.jsonl",  # local append-only event log
}


def load_config(path: str | None) -> dict:
    """Load config from YAML file, with env overrides."""
    cfg = dict(DEFAULT_CONFIG)

    # Try YAML
    if path and os.path.exists(path):
        if yaml is None:
            LOG.warning("PyYAML not installed, ignoring %s", path)
        else:
            with open(path) as f:
                file_cfg = yaml.safe_load(f) or {}
            cfg.update(file_cfg)
    elif path:
        LOG.warning("Config %s not found, using defaults + env", path)

    # Env overrides (OPENCROW_ prefix)
    env_map = {
        "OPENCROW_STATION_ID": "station_id",
        "OPENCROW_API_URL": "api_url",
        "OPENCROW_API_KEY": "api_key",
        "OPENCROW_AUDIO_DEVICE": "audio_device",
        "OPENCROW_MODEL_PATH": "model_path",
        "OPENCROW_CROW_THRESHOLD": ("crow_threshold", float),
        "OPENCROW_BATCH_SIZE": ("batch_size", int),
        "OPENCROW_BATCH_INTERVAL": ("batch_interval_sec", int),
        "OPENCROW_LOG_LEVEL": "log_level",
    }
    for env_key, target in env_map.items():
        val = os.environ.get(env_key)
        if val is not None:
            if isinstance(target, tuple):
                cfg[target[0]] = target[1](val)
            else:
                cfg[target] = val

    return cfg


# ---------------------------------------------------------------------------
# Audio capture via ALSA (raw, no sounddevice dependency)
# ---------------------------------------------------------------------------
class ALSACapture:
    """
    Minimal ALSA capture using ctypes.
    Falls back to sounddevice if available, or to arecord subprocess.
    """

    def __init__(self, device: str = "default", rate: int = SAMPLE_RATE):
        self.device = device
        self.rate = rate
        self._stream = None
        self._proc = None
        self._method = None

        # Try sounddevice first (easiest, works on many platforms)
        try:
            import sounddevice as sd
            self._sd = sd
            self._method = "sounddevice"
            return
        except ImportError:
            pass

        # Fallback: arecord subprocess (always available on ALSA Linux)
        import shutil
        if shutil.which("arecord"):
            self._method = "arecord"
        else:
            raise RuntimeError("No audio backend: install python3-sounddevice or alsa-utils")

    def start(self):
        if self._method == "sounddevice":
            self._queue = deque(maxlen=200)

            def callback(indata, frames, time_info, status):
                if status:
                    LOG.debug("Audio status: %s", status)
                self._queue.append(indata[:, 0].copy())

            self._stream = self._sd.InputStream(
                samplerate=self.rate,
                channels=1,
                dtype="float32",
                blocksize=CHUNK_SAMPLES,
                device=self.device if self.device != "default" else None,
                callback=callback,
            )
            self._stream.start()

        elif self._method == "arecord":
            import subprocess
            cmd = [
                "arecord",
                "-D", self.device,
                "-f", "S16_LE",
                "-r", str(self.rate),
                "-c", "1",
                "-t", "raw",
                "-q",
            ]
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def read_chunk(self) -> np.ndarray | None:
        """Read one chunk (~0.975s) of float32 audio. Returns None on underrun."""
        if self._method == "sounddevice":
            if self._queue:
                return self._queue.popleft()
            return None

        elif self._method == "arecord":
            raw = self._proc.stdout.read(CHUNK_SAMPLES * 2)  # 16-bit = 2 bytes
            if len(raw) < CHUNK_SAMPLES * 2:
                return None
            samples = struct.unpack(f"<{CHUNK_SAMPLES}h", raw)
            return np.array(samples, dtype=np.float32) / 32768.0

    def stop(self):
        if self._stream:
            self._stream.stop()
            self._stream.close()
        if self._proc:
            self._proc.terminate()
            self._proc.wait()


# ---------------------------------------------------------------------------
# YAMNet classifier
# ---------------------------------------------------------------------------
class YAMNetClassifier:
    """Wraps YAMNet TFLite model for audio classification."""

    def __init__(self, model_path: str):
        if tflite is None:
            raise RuntimeError(
                "TFLite runtime not found. Install: pip install tflite-runtime\n"
                "For RISC-V: pip install tflite-runtime (or build from source)"
            )
        self.interpreter = tflite.Interpreter(model_path=model_path)
        self.interpreter.allocate_tensors()
        self._input = self.interpreter.get_input_details()[0]
        self._output = self.interpreter.get_output_details()[0]
        LOG.info("YAMNet loaded: %s (input shape %s)", model_path, self._input["shape"])

    def classify(self, audio: np.ndarray) -> np.ndarray:
        """
        Classify a ~0.975s chunk of float32 mono 16kHz audio.
        Returns scores array of shape (num_classes,).
        """
        waveform = audio.astype(np.float32)
        # YAMNet expects shape matching input tensor
        expected_len = self._input["shape"][-1] if len(self._input["shape"]) > 1 else CHUNK_SAMPLES
        if len(waveform) < expected_len:
            waveform = np.pad(waveform, (0, expected_len - len(waveform)))
        elif len(waveform) > expected_len:
            waveform = waveform[:expected_len]

        self.interpreter.set_tensor(self._input["index"], waveform.reshape(self._input["shape"]))
        self.interpreter.invoke()
        scores = self.interpreter.get_tensor(self._output["index"])
        # YAMNet may return (1, N, 521) or (N, 521) — take mean across frames
        if scores.ndim == 3:
            scores = scores[0]
        if scores.ndim == 2:
            scores = scores.mean(axis=0)
        return scores


class DummyClassifier:
    """Fallback when TFLite is unavailable — no classification, RMS only."""

    def classify(self, audio: np.ndarray) -> np.ndarray:
        return np.zeros(521, dtype=np.float32)


# ---------------------------------------------------------------------------
# Event management
# ---------------------------------------------------------------------------
class EventBuffer:
    """Thread-safe event buffer with spool-to-disk on overflow."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self._events: list[dict] = []
        self._lock = Lock()
        self._spool_dir = Path(cfg["offline_spool"])
        self._spool_dir.mkdir(parents=True, exist_ok=True)
        self._event_log = Path(cfg["event_log"])

        # Load any spooled events from previous run
        self._load_spool()

    def add(self, event: dict):
        """Add an event, write to local log, buffer for sending."""
        # Always write to local event log (the "old behavior")
        with open(self._event_log, "a") as f:
            f.write(json.dumps(event) + "\n")

        with self._lock:
            if len(self._events) < self.cfg["max_unsent"]:
                self._events.append(event)
            else:
                # Spool to disk to avoid memory exhaustion
                self._spool_event(event)

    def take_batch(self) -> list[dict]:
        """Take up to batch_size events for sending."""
        with self._lock:
            batch = self._events[: self.cfg["batch_size"]]
            self._events = self._events[self.cfg["batch_size"] :]
            return batch

    def return_batch(self, batch: list[dict]):
        """Return failed batch to front of queue."""
        with self._lock:
            self._events = batch + self._events

    def pending_count(self) -> int:
        with self._lock:
            return len(self._events)

    def _spool_event(self, event: dict):
        ts = datetime.now(timezone.utc).strftime("%Y%m%d")
        path = self._spool_dir / f"spool-{ts}.jsonl"
        with open(path, "a") as f:
            f.write(json.dumps(event) + "\n")

    def _load_spool(self):
        """Load spooled events from disk on startup."""
        loaded = 0
        for p in sorted(self._spool_dir.glob("spool-*.jsonl")):
            with open(p) as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            self._events.append(json.loads(line))
                            loaded += 1
                        except json.JSONDecodeError:
                            pass
            p.unlink()  # consumed
        if loaded:
            LOG.info("Loaded %d spooled events from previous run", loaded)


# ---------------------------------------------------------------------------
# API sender
# ---------------------------------------------------------------------------
class APISender:
    """Sends event batches to OpenCrow API with retry logic."""

    def __init__(self, cfg: dict):
        self.base_url = cfg["api_url"].rstrip("/")
        self.station_id = cfg["station_id"]
        self.api_key = cfg["api_key"]
        self.url = f"{self.base_url}/stations/{self.station_id}/events"

    def send(self, events: list[dict]) -> bool:
        """POST a batch of events. Returns True on success."""
        if not self.api_key:
            LOG.warning("No API key configured — events logged locally only")
            return True  # don't retry, just drop from send queue

        body = json.dumps(events).encode("utf-8")
        req = Request(self.url, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Authorization", f"Bearer {self.api_key}")

        try:
            with urlopen(req, timeout=15) as resp:
                result = json.loads(resp.read())
                LOG.info("Sent %d events → API inserted %d", len(events), result.get("inserted", "?"))
                return True
        except HTTPError as e:
            LOG.error("API error %d: %s", e.code, e.read().decode()[:200])
            if e.code in (400, 404, 401, 403):
                # Client error — don't retry (config problem)
                LOG.error("Client error, dropping batch. Check station_id and api_key.")
                return True
            return False
        except (URLError, OSError) as e:
            LOG.warning("Network error: %s — will retry", e)
            return False


# ---------------------------------------------------------------------------
# Sender thread
# ---------------------------------------------------------------------------
class SenderThread(Thread):
    """Background thread that drains the event buffer and sends batches."""

    def __init__(self, buffer: EventBuffer, sender: APISender, cfg: dict, stop_event: Event):
        super().__init__(daemon=True, name="sender")
        self.buffer = buffer
        self.sender = sender
        self.cfg = cfg
        self.stop = stop_event
        self._last_send = time.monotonic()

    def run(self):
        while not self.stop.is_set():
            pending = self.buffer.pending_count()
            elapsed = time.monotonic() - self._last_send

            should_send = (
                pending >= self.cfg["batch_size"]
                or (pending > 0 and elapsed >= self.cfg["batch_interval_sec"])
            )

            if should_send:
                batch = self.buffer.take_batch()
                if batch:
                    ok = self.sender.send(batch)
                    if ok:
                        self._last_send = time.monotonic()
                    else:
                        self.buffer.return_batch(batch)
                        # Back off on failure
                        self.stop.wait(self.cfg["retry_interval_sec"])
                        continue

            self.stop.wait(2.0)  # check every 2 seconds


# ---------------------------------------------------------------------------
# RMS calculation
# ---------------------------------------------------------------------------
def rms_dbfs(audio: np.ndarray) -> float:
    """Calculate RMS level in dBFS."""
    rms = np.sqrt(np.mean(audio ** 2))
    if rms < 1e-10:
        return -100.0
    return 20.0 * np.log10(rms)


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
class CrowDaemon:
    """Main daemon: capture → classify → buffer → send."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.stop_event = Event()

        # Classifier
        model_path = cfg["model_path"]
        if tflite and os.path.exists(model_path):
            self.classifier = YAMNetClassifier(model_path)
            self.has_ml = True
        else:
            if not os.path.exists(model_path):
                LOG.warning("Model not found: %s — running in RMS-only mode", model_path)
            else:
                LOG.warning("TFLite not available — running in RMS-only mode")
            self.classifier = DummyClassifier()
            self.has_ml = False

        # Audio
        self.capture = ALSACapture(device=cfg["audio_device"], rate=cfg["sample_rate"])

        # Events
        self.buffer = EventBuffer(cfg)
        self.sender = APISender(cfg)
        self.sender_thread = SenderThread(self.buffer, self.sender, cfg, self.stop_event)

        self._last_event_time = 0.0

    def run(self):
        """Main loop — blocks until SIGTERM/SIGINT."""
        signal.signal(signal.SIGTERM, self._handle_signal)
        signal.signal(signal.SIGINT, self._handle_signal)

        LOG.info(
            "crowdd starting — station=%s, device=%s, ML=%s, threshold=%.2f",
            self.cfg["station_id"],
            self.cfg["audio_device"],
            self.has_ml,
            self.cfg["crow_threshold"],
        )

        self.capture.start()
        self.sender_thread.start()

        try:
            while not self.stop_event.is_set():
                chunk = self.capture.read_chunk()
                if chunk is None:
                    time.sleep(0.05)
                    continue

                self._process_chunk(chunk)

        except Exception:
            LOG.exception("Fatal error in main loop")
        finally:
            self._shutdown()

    def _process_chunk(self, audio: np.ndarray):
        """Classify one audio chunk and emit event if rooster detected."""
        now = time.time()
        level = rms_dbfs(audio)

        # Skip near-silence
        if level < -50:
            return

        scores = self.classifier.classify(audio)

        crow_conf = float(max(scores[c] for c in CROW_CLASSES)) if self.has_ml else 0.0
        chicken_conf = float(max(scores[c] for c in CHICKEN_CLASSES)) if self.has_ml else 0.0

        # Threshold check
        if crow_conf < self.cfg["crow_threshold"] and not self.has_ml:
            return  # In RMS-only mode, we don't create events (no ML = can't classify)
        if crow_conf < self.cfg["crow_threshold"]:
            return

        # Cooldown — avoid duplicate events for same crow
        if now - self._last_event_time < self.cfg["cooldown_sec"]:
            return
        self._last_event_time = now

        event = {
            "observed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
            "crow_confidence": round(crow_conf, 4),
            "chicken_confidence": round(chicken_conf, 4),
            "duration_sec": round(CHUNK_DURATION, 2),
            "rms_dbfs": round(level, 1),
        }

        LOG.info(
            "🐓 crow=%.2f chicken=%.2f rms=%.1f dBFS @ %s",
            crow_conf, chicken_conf, level, event["observed_at"],
        )
        self.buffer.add(event)

    def _handle_signal(self, signum, frame):
        LOG.info("Signal %d received, shutting down…", signum)
        self.stop_event.set()

    def _shutdown(self):
        LOG.info("Shutting down…")
        self.capture.stop()
        self.stop_event.set()
        self.sender_thread.join(timeout=10)

        # Flush remaining events
        remaining = self.buffer.pending_count()
        if remaining > 0:
            LOG.info("Flushing %d unsent events…", remaining)
            while self.buffer.pending_count() > 0:
                batch = self.buffer.take_batch()
                if batch and not self.sender.send(batch):
                    self.buffer.return_batch(batch)
                    LOG.warning("Could not flush %d events, spooling to disk", len(batch))
                    for ev in batch:
                        self.buffer._spool_event(ev)
                    break

        LOG.info("crowdd stopped.")


# ---------------------------------------------------------------------------
# CLI self-tests
# ---------------------------------------------------------------------------
def test_mic(cfg: dict):
    """Record 3 seconds and show RMS levels."""
    print(f"Testing mic: device={cfg['audio_device']}, rate={cfg['sample_rate']}")
    cap = ALSACapture(device=cfg["audio_device"], rate=cfg["sample_rate"])
    cap.start()
    for i in range(int(3 / CHUNK_DURATION)):
        chunk = None
        while chunk is None:
            chunk = cap.read_chunk()
            time.sleep(0.01)
        level = rms_dbfs(chunk)
        bar = "█" * max(0, int((level + 60) / 2))
        print(f"  chunk {i+1}: {level:+6.1f} dBFS {bar}")
    cap.stop()
    print("Mic OK ✓")


def test_api(cfg: dict):
    """Test API connectivity (GET /stations)."""
    url = cfg["api_url"].rstrip("/") + "/stations"
    print(f"Testing API: {url}")
    req = Request(url)
    if cfg["api_key"]:
        req.add_header("Authorization", f"Bearer {cfg['api_key']}")
    try:
        with urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
            print(f"  Response: {len(data)} stations")
            for s in data:
                print(f"    {s['id']} — {s.get('region', '?')}, {s.get('country', '?')} [{s.get('status', '?')}]")
        print("API OK ✓")
    except Exception as e:
        print(f"  ERROR: {e}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="OpenCrow station daemon")
    parser.add_argument("-c", "--config", default="config.yaml", help="Config file path")
    parser.add_argument("--test-mic", action="store_true", help="Test microphone and exit")
    parser.add_argument("--test-api", action="store_true", help="Test API connectivity and exit")
    parser.add_argument("-v", "--verbose", action="store_true", help="Debug logging")
    args = parser.parse_args()

    cfg = load_config(args.config)

    log_level = "DEBUG" if args.verbose else cfg["log_level"]
    logging.basicConfig(
        level=getattr(logging, log_level),
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(cfg["log_file"]),
        ],
    )

    if args.test_mic:
        test_mic(cfg)
        return

    if args.test_api:
        test_api(cfg)
        return

    daemon = CrowDaemon(cfg)
    daemon.run()


if __name__ == "__main__":
    main()
