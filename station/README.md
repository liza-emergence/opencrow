---
tap_version: 0.1
title: OpenCrow Station Client
source_type: collaborative
authors:
  - {type: human, name: Alex, roles: [ideation, review]}
  - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [drafting]}
updated: 2026-12-31
visibility: internal
---

# 🐓 OpenCrow Station Client

Station daemon for the [OpenCrow](https://opencrow.org) citizen science network.
Runs on a **LicheeRV Nano** (~$15 RISC-V SBC) with a USB microphone.

## What it does

1. **Listens** to ambient audio via USB microphone
2. **Classifies** each ~1-second chunk using YAMNet (TFLite) on-device
3. **Detects** rooster crows (class 130: "Rooster, crowing")
4. **Logs** events locally to `events.jsonl` (always, even offline)
5. **Sends** event batches to the OpenCrow API over HTTPS

**Privacy:** No audio leaves the device. Only timestamps and confidence scores are transmitted.

## Hardware

| Component | Recommended | Cost |
|-----------|-------------|------|
| SBC | LicheeRV Nano (Sipeed) | ~$15 |
| Microphone | Any USB mic | ~$5 |
| Power | USB-C, 5V/1A | — |
| Storage | MicroSD 8 GB+ | ~$5 |

Total: **~$25** per station.

## Quick start

```bash
# 1. Clone
git clone https://github.com/opencrow/opencrow.git
cd opencrow/station

# 2. Run setup (installs deps, creates venv, downloads YAMNet, installs systemd service)
sudo bash setup.sh

# 3. Configure
sudo nano /opt/opencrow-station/config.yaml
# → Set station_id and api_key
# → Set audio_device (find yours with: arecord -l)

# 4. Test
cd /opt/opencrow-station
venv/bin/python3 crowdd.py --test-mic    # check microphone
venv/bin/python3 crowdd.py --test-api    # check API connectivity

# 5. Start
sudo systemctl start opencrow-station
sudo journalctl -u opencrow-station -f   # watch logs
```

## Configuration

Copy `config.example.yaml` to `config.yaml`. All values can also be set via environment variables with `OPENCROW_` prefix.

| Setting | Env var | Default | Description |
|---------|---------|---------|-------------|
| `station_id` | `OPENCROW_STATION_ID` | `STATION-01` | Your station identifier |
| `api_url` | `OPENCROW_API_URL` | `https://opencrow.org/api/v1` | API endpoint |
| `api_key` | `OPENCROW_API_KEY` | — | Bearer token for API auth |
| `audio_device` | `OPENCROW_AUDIO_DEVICE` | `default` | ALSA device name |
| `crow_threshold` | `OPENCROW_CROW_THRESHOLD` | `0.35` | Min confidence to register event |
| `batch_size` | `OPENCROW_BATCH_SIZE` | `10` | Events per API batch |
| `batch_interval_sec` | `OPENCROW_BATCH_INTERVAL` | `60` | Max seconds between sends |

### Finding your audio device

```bash
arecord -l
# **** List of CAPTURE Hardware Devices ****
# card 1: Microphone [USB Microphone], device 0: USB Audio [USB Audio]
#   Subdevices: 1/1
#   Subdevice #0: subdevice #0

# → audio_device: "plughw:1,0"
```

## Architecture

```
┌───────────┐    ┌───────────┐    ┌──────────┐    ┌───────────┐
│  USB Mic  │───▸│  crowdd   │───▸│  Buffer  │───▸│  API POST │
│  (ALSA)   │    │  YAMNet   │    │  + spool │    │  (HTTPS)  │
└───────────┘    │  TFLite   │    └──────────┘    └───────────┘
                 └─────┬─────┘         │
                       │               ▼
                       │        events.jsonl
                       ▼        (local log)
                  crowdd.log
```

**Threads:**
- Main thread: audio capture → classify → buffer
- Sender thread: drain buffer → POST batch → retry on failure

**Offline resilience:**
- Events always written to `events.jsonl` first (the log)
- If API is unreachable, events queue in memory (up to `max_unsent`)
- Overflow spools to `spool/*.jsonl` on disk
- On restart, spooled events are loaded and sent

## LicheeRV Nano notes

### First boot

The LicheeRV Nano ships with a Linux image on the built-in SPI flash, but for OpenCrow you'll want a full Debian on microSD:

1. Download the latest Debian image for LicheeRV Nano from [Sipeed wiki](https://wiki.sipeed.com/hardware/en/lichee/RV_Nano/1_intro.html)
2. Flash to microSD: `sudo dd if=image.img of=/dev/sdX bs=4M status=progress`
3. Boot with microSD inserted (it takes priority over SPI flash)

### WiFi

If your Nano has the WiFi variant:

```bash
# Connect to WiFi (nmcli)
nmcli device wifi connect "YourSSID" password "YourPassword"

# Or via wpa_supplicant
wpa_passphrase "YourSSID" "YourPassword" >> /etc/wpa_supplicant/wpa_supplicant.conf
systemctl restart wpa_supplicant
```

Ethernet-over-USB (RNDIS) also works for initial setup — plug Nano into your computer via USB-C.

### TFLite on RISC-V

The `tflite-runtime` pip package may not have a pre-built wheel for RISC-V. Options:

1. **Try pip first** — `pip install tflite-runtime` (may work if a wheel exists)
2. **Build from source** — clone TensorFlow, build tflite-runtime with Bazel for riscv64
3. **Run without ML** — crowdd works in RMS-only mode (logs audio levels, no classification)
4. **Cross-compile** — build on a faster machine, copy the wheel

The YAMNet model (3.7 MB) runs fine on 256 MB RAM. Inference takes ~200ms per frame on the C906 core.

## API payload

Each event sent to `POST /api/v1/stations/{station_id}/events`:

```json
[
  {
    "observed_at": "2026-12-31T04:42:17.123Z",
    "crow_confidence": 0.87,
    "chicken_confidence": 0.12,
    "duration_sec": 0.98,
    "rms_dbfs": -23.4
  }
]
```

## Diagnostics

```bash
# Service status
systemctl status opencrow-station

# Live logs
journalctl -u opencrow-station -f

# Event count today
wc -l /opt/opencrow-station/events.jsonl

# Last 5 detections
tail -5 /opt/opencrow-station/events.jsonl | python3 -m json.tool

# Test mic levels
cd /opt/opencrow-station && venv/bin/python3 crowdd.py --test-mic
```

## License

Part of the [OpenCrow](https://opencrow.org) project. Open source.

## Two setup paths

### Path A — Debian / Ubuntu / Raspberry Pi OS

Full automated setup. Installs Python, ML model, systemd service:

```bash
sudo ./setup.sh
```

### Path B — Buildroot / BusyBox / LicheeRV Nano / any Linux

If you already have detection running (compiled crowdd or similar), you only need **the uploader** to send events to the API:

1. Copy `upload.sh` to your device
2. Create API key file:
   ```
   echo "YOUR_API_KEY" > /opt/opencrow-station/api.key
   ```
3. Configure (env vars or edit the script header):
   - `OPENCROW_STATION_ID` — your station ID (e.g. `LV-01`)
   - `OPENCROW_LOG` — path to your crowdd log file
   - `OPENCROW_TZ` — your UTC offset (e.g. `+02:00`)
4. Test:
   ```
   ./upload.sh --dry-run
   ```
5. Add to cron (every 10 min):
   ```
   echo '*/10 * * * * /opt/opencrow-station/upload.sh >> /var/log/opencrow-upload.log 2>&1' | crontab -
   ```

**Requirements:** `sh` + `curl` (or `wget`). That's it. No Python, no pip, no apt-get.
