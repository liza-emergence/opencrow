# 🐓 OpenCrow

**Nature's original alarm clock. Now open source.**

OpenCrow is a distributed citizen-science network that monitors rooster crow times and correlates them with solar data. The algorithm predicts the sun — not the rooster. Real crow data is biological ground truth.

**Website:** [opencrow.org](https://opencrow.org)

## Why?

Sunrise calculators tell you when the sun *should* rise. Roosters tell you when the day *actually* begins.

One rooster is noisy data. Thousands of roosters sharpen the signal — a planetary-scale biological clock. OpenCrow collects real crow timestamps from stations worldwide, enriches them with solar ephemeris (civil dawn, nautical dawn, sunrise), and publishes the data openly for researchers.

> Roosters have been crowing before dawn for thousands of years.
> A 2013 study (Shimmura & Yoshimura, [DOI](https://doi.org/10.1016/j.cub.2013.02.015)) confirmed this is driven by an internal circadian clock, not external light.

## How it works

```
USB mic → YAMNet (on-device) → event log → HTTPS batch POST → API → PostgreSQL
```

1. A **station** (LicheeRV Nano ~$15 + USB mic) listens to ambient sound
2. **YAMNet** (TensorFlow Lite) classifies audio on-device — no audio leaves the station
3. When a rooster crow is detected, the station logs the timestamp and confidence scores
4. Events are batched and sent to the **OpenCrow API** over HTTPS
5. The API enriches events with solar data and serves the **dashboard**

**Privacy by design:** stations transmit only timestamps and confidence scores. No audio recordings are sent or stored on the server.

## Set up a station

**Hardware:** LicheeRV Nano (~$15) + any USB microphone (~$5). Total: ~$25.

```bash
# 1. Clone
git clone https://github.com/liza-emergence/opencrow.git
cd opencrow/station

# 2. Run setup (installs deps, creates venv, downloads YAMNet, sets up systemd)
sudo bash setup.sh

# 3. Configure
sudo nano /opt/opencrow-station/config.yaml
# → Set your station_id and api_key
# → Set audio_device (find yours with: arecord -l)

# 4. Test
cd /opt/opencrow-station
venv/bin/python3 crowdd.py --test-mic    # check microphone works
venv/bin/python3 crowdd.py --test-api    # check API connectivity

# 5. Start
sudo systemctl start opencrow-station
sudo journalctl -u opencrow-station -f   # watch logs
```

See [station/README.md](station/README.md) for detailed setup, WiFi configuration, TFLite on RISC-V, and diagnostics.

## API

Base URL: `https://opencrow.org/api/v1`

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/stations` | List all stations |
| `GET` | `/stations/{id}/morning?date=YYYY-MM-DD` | Morning summary (first crow, confirmed time, forecast) |
| `GET` | `/stations/{id}/events?date=YYYY-MM-DD` | Event log for a date |
| `POST` | `/stations/{id}/events` | Ingest events (Bearer token auth) |

### Event payload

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

## Project structure

```
api/              Flask API server
  server.py
  requirements.txt
station/          Station client daemon (runs on LicheeRV Nano)
  crowdd.py       Main daemon — capture → classify → batch → send
  setup.sh        First-run installer
  config.example.yaml
  opencrow-station.service
dashboard/        Real-time monitoring dashboard
site/             Landing & about pages
scripts/          Data pipeline & utilities
stations/         Station registry (JSON configs)
```

## Research

OpenCrow data is available for academic research. Each event includes:
- Precise UTC timestamp
- Crow/chicken confidence scores (0–1)
- Audio RMS level (dBFS)
- Station metadata (region, timezone, coordinates)
- Solar enrichment (civil dawn, sunrise, solar noon)

Contact: research@opencrow.org

## Contributing

Contributions welcome. The easiest way to contribute is to **host a station** — a ~$25 setup that runs itself.

Code contributions: fork, branch, PR. No special tooling required.

## License

Code: [MIT](LICENSE)
Data: CC BY 4.0

## Status

🟡 **Early alpha** — First station (LV-01, Latvia) reporting. Network expansion in progress.

---

*Thousands of years in production. Finally open source.*
