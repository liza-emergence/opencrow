---
tap_version: 0.1
title: "OpenCrow — API Backend Plan"
source_type: collaborative
authors:
  - {type: human, name: Alex, roles: [ideation]}
  - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [architecture, drafting]}
updated: 2026-12-28
visibility: internal
---

# Module 1: API Backend

**Stack:** Python / Flask
**Host:** штаб (10.0.0.2), port 18810, systemd `rooster-api`
**DB:** PostgreSQL `pa`, schema `rooster`
**Code:** `api/server.py`

## Context

API уже работает. Есть: POST/GET events, GET stations, GET health, solar enrichment при INSERT. Bearer-auth по станциям. CORS включён.

## Tasks

- [ ] **1.1 Batch endpoint** `POST /api/v1/events/batch`
  - Accept JSON array of events (max 100 per call)
  - Same Bearer auth (one station per batch)
  - Solar enrichment per event (call existing `enrich()`)
  - Response: `{inserted: N, duplicates: N, errors: [{index, reason}]}`
  - Duplicate detection: same station + timestamp within 2 sec = skip
  - _Why:_ Devices buffer offline and send chunks every 5 min

- [ ] **1.2 Prediction endpoint** `GET /api/v1/predict?lat=&lon=`
  - Input: lat, lon (floats). Optional: `date` (default tomorrow)
  - Output: `{predicted_first_crow, civil_dawn, sunrise, delta_t_min, nearest_station, confidence}`
  - Logic: `astral` civil dawn for coordinates + average ΔT from closest station by latitude
  - If no station within 15° latitude: use global average ΔT ≈ −70 min
  - Confidence: "high" if station < 5° lat, "medium" < 15°, "low" if global fallback
  - _Why:_ Powers "Your Alarm" widget on landing page

- [ ] **1.3 Station registration** `POST /api/v1/stations/register`
  - Input: `{name, lat, lon, timezone, device, contact_email}`
  - Generate: station_id = `{country_code}-{next_seq:02d}` (e.g. `DE-01`)
  - Generate: API key (48-char random)
  - Store email in separate `station_contacts` table (not exposed in GET stations)
  - Response: `{station_id, api_key}` — show once, never again
  - _Why:_ Self-service onboarding for new station operators

- [ ] **1.4 Extended events query**
  - `station` param accepts comma-separated: `?station=LV-01,ES-01`
  - Add `date_from=&date_to=` for range queries
  - Add `format=csv` → return CSV instead of JSON
  - Pagination: `offset=&limit=` (default 100, max 1000)
  - _Why:_ Researchers and multi-station dashboard need flexible queries

- [ ] **1.5 Aggregation endpoint** `GET /api/v1/stats`
  - Response: `{total_stations, total_events, countries, date_range, avg_delta_t, stations_online}`
  - Per-station breakdown: `avg_delta_t, median_crow_score, event_count, active_days, last_event`
  - Cache: recompute every 5 min, serve from cache
  - _Why:_ Landing page stats strip + future dashboards

- [ ] **1.6 Heartbeat endpoint** `POST /api/v1/stations/{id}/heartbeat`
  - Input: `{uptime_sec, disk_free_mb, cpu_temp_c, noise_floor_dbfs}`
  - Store in `station_heartbeats` table, update `stations.last_heartbeat`
  - Station is "online" if heartbeat < 20 min ago
  - _Why:_ Monitor station health, show online/offline in dashboard

- [ ] **1.7 Rate limiting + hardening**
  - Rate limit: 100 req/min per IP (Flask-Limiter)
  - Max 1000 events/day per station
  - Validate: crow_score [0,1], lat [-90,90], lon [-180,180]
  - Reject future timestamps (> 5 min ahead of server UTC)
  - Log rejected requests for analysis

## Dependencies
- None upstream (this is the foundation)
- Station Client (module 2) needs 1.1 first
- Frontend (module 3) needs 1.2 for Your Alarm

## Files
- `api/server.py` — main server (exists, extend)
- `api/requirements.txt` — deps (exists)
- `api/tests/` — to create
