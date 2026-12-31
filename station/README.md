# OpenCrow Station

Station software that listens for rooster crows and reports events to the OpenCrow API.

## Choose your setup

| Path | For | What you get |
|------|-----|-------------|
| **This directory** (`station/`) | Debian, Ubuntu, Raspberry Pi OS | Full install: Python detector + ML model + systemd service |
| **[`embedded/`](embedded/)** | LicheeRV Nano, Buildroot, BusyBox, OpenWrt | Uploader only — if detection already runs on the device |

## Debian / Ubuntu / Raspberry Pi OS

Full automated setup. Installs Python, ML model, systemd service:

```bash
git clone https://github.com/liza-emergence/opencrow
cd opencrow/station
sudo ./setup.sh
```

Then:

1. Edit config: `nano /opt/opencrow-station/config.yaml`
2. Test mic: `cd /opt/opencrow-station && venv/bin/python3 crowdd.py --test-mic`
3. Test API: `venv/bin/python3 crowdd.py --test-api`
4. Start: `systemctl start opencrow-station`

## Embedded / BusyBox

See [`embedded/README.md`](embedded/README.md) — just `upload.sh` + cron, no Python needed.

## How it works

1. **Listen** — continuously samples audio from the microphone
2. **Classify** — YAMNet ML model scores each sound as rooster / chicken / noise
3. **Report** — sends timestamps + scores to the API (audio never leaves the device)

## Privacy

No audio is recorded or transmitted. Only event metadata (timestamp, duration, confidence scores, dBFS level) is sent to the API.
