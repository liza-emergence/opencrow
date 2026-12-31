# OpenCrow Station — Embedded / BusyBox

Full setup for small devices: **detection + upload** on LicheeRV Nano or similar RISC-V / BusyBox / Buildroot systems.

## What's here

| File | Purpose |
|------|---------|
| `rooster_detect.cc` | C++ detector — reads raw audio from stdin, runs YAMNet via TFLite Micro, outputs EVENT log + CSV |
| `upload.sh` | POSIX sh uploader — parses EVENT log, sends to OpenCrow API via curl/wget |
| `Makefile` | Cross-compile helper |
| `musl-riscv64-toolchain.cmake` | CMake toolchain file for TFLite Micro build |

## Architecture

```
mic → arecord → rooster_detect → rooster.log (EVENT lines)
                     ↓                  ↓
                 crows.csv        upload.sh → API
```

`rooster_detect` is a ~330 KB static binary. It reads 16-bit PCM from stdin, classifies each 0.975s frame with YAMNet (521 classes), and emits events when rooster crowing is detected. No Python, no pip, no package manager needed on the device.

## Quick deploy (prebuilt binary)

If you already have a compiled `rooster_detect` binary for your architecture:

```sh
# Copy files to device
scp rooster_detect root@<device-ip>:/root/
scp upload.sh root@<device-ip>:/root/

# Download YAMNet model (~6 MB, one-time)
ssh root@<device-ip> 'wget -O /root/yamnet.tflite \
  https://storage.googleapis.com/tfhub-lite-models/google/lite-model/yamnet/tflite/1.tflite'

# Test
ssh root@<device-ip> 'chmod +x /root/rooster_detect && \
  arecord -Dhw:0,0 -f S16_LE -r 16000 -c 1 -d 3 -t raw | \
  ./rooster_detect -m yamnet.tflite -v'
```

Skip to [Running](#running) if you have the binary. Read on to build from source.

---

## Building from source

Build machine: any x86_64 Linux (Debian/Ubuntu). Target: RISC-V 64-bit (rv64gc) with musl libc.

### Step 1: Install cross-compilation toolchain

```sh
# Download musl.cc toolchain (~50 MB)
cd /tmp
wget https://musl.cc/riscv64-linux-musl-cross.tgz
tar xf riscv64-linux-musl-cross.tgz

export MUSL_TOOLCHAIN=/tmp/riscv64-linux-musl-cross

# Verify
$MUSL_TOOLCHAIN/bin/riscv64-linux-musl-gcc --version
```

Also need cmake:
```sh
apt install cmake make    # or your distro equivalent
```

### Step 2: Build TFLite Micro for RISC-V

TFLite Micro is Google's embedded ML runtime — it loads `.tflite` models with zero OS dependencies.

```sh
# Clone TFLite Micro
cd /tmp
git clone https://github.com/tensorflow/tflite-micro.git
cd tflite-micro

# Cross-compile static library
cmake -B /tmp/tflm-riscv-build \
  -DCMAKE_TOOLCHAIN_FILE=$(pwd)/../opencrow/station/embedded/musl-riscv64-toolchain.cmake \
  -DMUSL_TOOLCHAIN=$MUSL_TOOLCHAIN \
  -DCMAKE_BUILD_TYPE=Release

cd /tmp/tflm-riscv-build
make -j$(nproc) tflm_micro

# Result: /tmp/tflm-riscv-build/libtflm_micro.a (~3 MB static lib)
ls -lh libtflm_micro.a
```

**Note:** musl libc doesn't have locale functions. If build errors mention `locale`, add `-DTFLM_NO_LOCALE=1` or ignore — the toolchain cmake handles this.

### Step 3: Build rooster_detect

```sh
cd /path/to/opencrow/station/embedded

make \
  MUSL_TOOLCHAIN=/tmp/riscv64-linux-musl-cross \
  TFLM_BUILD=/tmp/tflm-riscv-build \
  TFLM_SRC=/tmp/tflite-micro

# Output: rooster_detect (~330 KB, static-linked RISC-V binary)
file rooster_detect
# rooster_detect: ELF 64-bit LSB executable, UCB RISC-V, ...
```

Or manually:
```sh
CXX=$MUSL_TOOLCHAIN/bin/riscv64-linux-musl-g++
STRIP=$MUSL_TOOLCHAIN/bin/riscv64-linux-musl-strip

$CXX -std=c++17 -O2 -march=rv64gc -mabi=lp64d \
  -DNDEBUG -DTF_LITE_STATIC_MEMORY \
  -I/tmp/tflite-micro \
  -I/tmp/tflm-riscv-build/genfiles \
  -I/tmp/tflite-micro/tensorflow/lite/micro/tools/make/downloads/flatbuffers/include \
  -I/tmp/tflite-micro/tensorflow/lite/micro/tools/make/downloads/gemmlowp \
  -o rooster_detect rooster_detect.cc \
  -static -no-pie -Wl,-z,notext \
  -L/tmp/tflm-riscv-build -ltflm_micro \
  -latomic -lstdc++ -lm

$STRIP rooster_detect
```

### Step 4: Get the YAMNet model

```sh
# Google's YAMNet TFLite — 521 audio classes, ~6 MB float32
wget -O yamnet.tflite \
  'https://storage.googleapis.com/tfhub-lite-models/google/lite-model/yamnet/tflite/1.tflite'
```

The model takes 15600 float32 samples (0.975s @ 16kHz) as input and outputs 521 class scores. Key classes:
- **96** — "Crowing, cock-a-doodle-doo" (primary trigger)
- **94** — "Chicken, rooster"

---

## Deploy to device

```sh
# Copy binary + model + uploader
scp rooster_detect root@<device-ip>:/root/
scp yamnet.tflite root@<device-ip>:/root/
scp upload.sh root@<device-ip>:/root/

# On the device
chmod +x /root/rooster_detect /root/upload.sh
```

## Running

### Test microphone

```sh
# 3-second test — should show frame scores
arecord -Dhw:0,0 -f S16_LE -r 16000 -c 1 -d 3 -t raw | \
  ./rooster_detect -m yamnet.tflite -v
```

Expected output:
```
Loading model: yamnet.tflite
Model loaded: 6061524 bytes
Arena used: 687936 / 4194304 bytes
Listening... threshold=0.25, merge_gap=2.0s
[0] crow=0.000 chicken=0.001
[1] crow=0.000 chicken=0.000
[2] crow=0.000 chicken=0.000
```

### Run detection daemon

```sh
# Basic — log to stderr, CSV to file
arecord -Dhw:0,0 -f S16_LE -r 16000 -c 1 -t raw | \
  ./rooster_detect -m yamnet.tflite -t 0.25 -o crows.csv \
  2>> rooster.log &

# With bigger ALSA buffer (reduces overrun warnings)
arecord -Dhw:0,0 -f S16_LE -r 16000 -c 1 -t raw --buffer-size=32000 | \
  ./rooster_detect -m yamnet.tflite -t 0.25 -o crows.csv \
  2>> rooster.log &

# With audio clip saving
mkdir -p clips
arecord -Dhw:0,0 -f S16_LE -r 16000 -c 1 -t raw --buffer-size=32000 | \
  ./rooster_detect -m yamnet.tflite -t 0.25 -o crows.csv -c clips \
  2>> rooster.log &
```

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `-m` | `yamnet.tflite` | Path to YAMNet TFLite model |
| `-t` | `0.25` | Detection threshold (0.0–1.0) |
| `-g` | `2.0` | Merge gap — seconds of silence before closing an event |
| `-o` | stdout | CSV output file (append mode) |
| `-c` | — | Directory to save WAV clips of detections |
| `-v` | off | Verbose — print every frame's scores |

### Performance on LicheeRV Nano

- **CPU:** SG2002 C906 @ 1 GHz (RISC-V 64-bit, no SIMD)
- **Inference:** ~350 ms per frame (hop = 480 ms → real-time OK)
- **RAM:** ~20 MB (4 MB arena + 6 MB model + buffers)
- **Binary:** ~330 KB (static, zero runtime dependencies)

## Upload events to API

See `upload.sh`. It parses EVENT lines from `rooster.log`:

```
EVENT: 2026-12-28 05:27:47 dur=1.0s crow=0.031 chicken=0.378 rms=-39.4 dBFS
```

### Setup uploader

```sh
# Create API key file
echo "YOUR_API_KEY" > /root/api.key

# Configure (edit upload.sh or set env vars)
export OPENCROW_STATION_ID=LV-01
export OPENCROW_LOG=/root/rooster.log
export OPENCROW_TZ=+02:00

# Test
./upload.sh --dry-run
```

### Cron — periodic upload (BusyBox)

Buildroot / BusyBox ships `crond` but the spool directory may not exist:

```sh
# Create spool directory (one-time)
mkdir -p /var/spool/cron/crontabs

# Write crontab: upload every 30 min + daily log rotation
cat > /var/spool/cron/crontabs/root << 'EOF'
*/30 * * * * OPENCROW_API_KEY=$(cat /root/api.key) OPENCROW_LOG=/root/rooster.log /root/upload.sh >> /root/upload.log 2>&1
0 0 * * * cp /root/rooster.log /root/rooster.log.1 && : > /root/rooster.log
EOF

# Start crond (runs in background)
crond -b

# Verify
ps | grep crond
```

> **Note:** On full Linux (Debian, Ubuntu), use the standard `crontab -e` instead.

## Autostart on boot

For Buildroot systems without systemd, add to `/etc/init.d/S99opencrow`:

```sh
#!/bin/sh
case "$1" in
start)
    echo "Starting OpenCrow..."
    # Ensure crond spool exists and start cron daemon
    mkdir -p /var/spool/cron/crontabs
    crond -b
    # Start detection pipeline
    cd /root
    arecord -Dhw:0,0 -f S16_LE -r 16000 -c 1 -t raw --buffer-size=32000 | \
      ./rooster_detect -m yamnet.tflite -t 0.25 -o crows.csv 2>> rooster.log &
    ;;
stop)
    killall rooster_detect arecord crond 2>/dev/null
    ;;
esac
```

```sh
chmod +x /etc/init.d/S99opencrow
```

## Tested on

- **LicheeRV Nano** — SG2002, RISC-V 64-bit, Buildroot, 256 MB RAM
- Any Linux with ALSA + BusyBox + curl/wget (for upload)
