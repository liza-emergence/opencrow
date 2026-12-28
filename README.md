# 🐓 OpenCrow

**Nature's original alarm clock. Now open source.**

OpenCrow is an open-source distributed network for monitoring rooster crow times and correlating them with solar data. The algorithm predicts the sun — not the rooster. Real crow data is biological ground truth.

## Why?

Sunrise calculators tell you when the sun *should* rise. Roosters tell you when the day *actually* begins. One rooster is noisy data — thousands of roosters sharpen the signal, just like more training data improved LLMs.

OpenCrow collects real crow timestamps from stations worldwide, enriches them with solar ephemeris (civil dawn, nautical dawn, sunrise), and publishes the data openly for researchers and citizen scientists.

## Architecture

```
Station (mic + edge ML) → API (Flask + PostgreSQL) → Dashboard (vanilla JS)
```

- **Stations** — Raspberry Pi / LicheeRV with microphone, running local crow detection
- **API** — Flask server with PostgreSQL, solar enrichment via `astral`
- **Dashboard** — Real-time event viewer with charts and CSV export
- **Site** — Landing page with browser-side "Your Alarm" predictor

## Project Structure

```
api/              Flask API server
  server.py       Main application
  requirements.txt
dashboard/        Real-time monitoring dashboard
  index.html
site/             Landing & about page
  index.html
scripts/          Data pipeline & utilities
  enrich_events.py
  create_simulated_stations.py
  import_lv01_dec28.py
stations/         Station configs
  LV-001.json     First station (Latvia)
plans/            Module plans with task checklists
  api-backend.md
  station-client.md
  frontend.md
  data-science.md
  devops.md
  content.md
```

## Quick Start

### API Server

```bash
cd api
pip install -r requirements.txt
python server.py
# Runs on port 18810
```

### Database

PostgreSQL, schema `rooster`:
- `stations` — registered monitoring stations
- `events` — crow timestamps with solar enrichment

## Live Demo

- **Dashboard**: [emergenti.cloud](https://emergenti.cloud)
- **About**: [emergenti.cloud/about](https://emergenti.cloud/about)

## Data License

Code: MIT  
Data: CC BY 4.0

## Status

🟡 **Early alpha** — First station (LV-01, Latvia) reporting. Network expansion in progress.

---

*Powered by nature. Maintained by humans and AI. Operated by roosters.*

*Thousands of years in production. Finally open source.*
