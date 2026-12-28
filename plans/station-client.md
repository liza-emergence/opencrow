---
tap_version: 0.1
title: "OpenCrow — Station Client Plan"
source_type: collaborative
authors:
  - {type: human, name: Alex, roles: [ideation]}
  - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [architecture, drafting]}
updated: 2026-12-28
visibility: internal
---

# Module 2: Station Client

**Stack:** Python 3
**Target hardware:** LicheeRV Nano (RISC-V), also Raspberry Pi Zero W
**Deploy:** runs as systemd service on station device
**Code:** `station-client/`

## Context

Пока клиента нет. События LV-01 были импортированы из offline-лога вручную. Нужен полноценный клиент, который слушает и шлёт.

## Tasks

- [ ] **2.1 HTTP sender module** `station-client/sender.py`
  - Config: load from `station.json` (station_id, api_key, api_url)
  - Queue: SQLite `events_queue` table — write events immediately
  - Batch send: every 5 min, pop up to 100 from queue → POST to batch endpoint (1.1)
  - On success: delete from queue
  - On failure: increment retry counter, exponential backoff (30s → 1min → 5min → 15min)
  - On 401: log auth error, stop retrying (broken key)
  - Offline resilience: queue can grow to 10K events (days of buffer)

- [ ] **2.2 Detection bridge** `station-client/detector.py`
  - Interface with existing crow detection model
  - Input: audio stream from USB mic (ALSA / pyaudio)
  - Output per detection: `{timestamp_utc, crow_score, chicken_score, duration_sec, dbfs}`
  - Dedup: ignore event if same score within 3 sec of previous
  - Write to sender queue (2.1)
  - _Note:_ ML model details TBD — initially can use simple amplitude threshold as placeholder

- [ ] **2.3 Heartbeat reporter** `station-client/heartbeat.py`
  - Every 15 min: POST to heartbeat endpoint (1.6)
  - Collect: `uptime` (from /proc), `disk_free` (df), `cpu_temp` (thermal zone), `noise_floor` (RMS of last 10s audio)
  - If API unreachable: log locally, retry next cycle

- [ ] **2.4 Station config + bootstrap**
  - `station.json`: station_id, api_key, api_url, mic_device, detection_threshold
  - First-run wizard: `python3 setup.py` → prompts for station details → calls registration API (1.3) → saves station.json
  - Validate mic input: record 5s, check not silence

- [ ] **2.5 Systemd service**
  - `opencrow-station.service` — starts detector + sender + heartbeat
  - Restart on failure, start on boot
  - Logs to journald
  - Watchdog: if no detection for 6h during daytime → restart audio

- [ ] **2.6 OTA updates**
  - On boot: `git pull` from GitHub (if online)
  - Compare version file, restart service if changed
  - Rollback: keep previous version, revert if new crashes within 2 min
  - Remote config: check API for config overrides (threshold, send interval)

- [ ] **2.7 First real deployment 🔴**
  - Flash LicheeRV Nano image
  - Install client, configure for LV-01
  - Place at rooster coop location
  - Verify: events appear in API within 5 min
  - Run 72h burn-in: check uptime, queue depth, event rate
  - Document any hardware issues

## Dependencies
- Needs: API batch endpoint (1.1) — can use single-event POST as interim
- Needs: API heartbeat endpoint (1.6) — optional, can skip initially
- Needs: API station registration (1.3) — optional, can configure manually

## Hardware BOM (per station)
- LicheeRV Nano: ~$10
- USB microphone: ~$5–15
- MicroSD card 16GB: ~$5
- USB power supply: ~$5
- Weatherproof enclosure: ~$5–10 (optional)
- **Total: ~$25–45**

## Files
- `station-client/sender.py` — HTTP batch sender with SQLite queue
- `station-client/detector.py` — audio detection bridge
- `station-client/heartbeat.py` — health reporter
- `station-client/setup.py` — first-run config wizard
- `station-client/station.json.example` — config template
- `station-client/opencrow-station.service` — systemd unit
