---
tap_version: 0.1
title: "OpenCrow — Frontend Plan"
source_type: collaborative
authors:
  - {type: human, name: Alex, roles: [ideation]}
  - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [architecture, drafting]}
updated: 2026-12-28
visibility: internal
---

# Module 3: Frontend / Dashboard

**Stack:** vanilla HTML / CSS / JS (no frameworks)
**Deploy:** Caddy on liza.st (10.0.0.5), `/var/www/emergenti.cloud/`
**Code:** `dashboard/` + `site/`

## Context

Dashboard (Rocket Silence от ChatGPT/Astra) уже на `/`. Показывает LV-01: chart, event log, stats. Подключён к API с fallback на хардкод. Landing page (Your Alarm / About / Join) на `/about/`. Нав-меню добавлено в хедер дашборда.

## Tasks

- [ ] **3.1 Multi-station dashboard**
  - Station selector в хедере (dropdown или кнопки)
  - Fetch data from API по выбранной станции
  - URL scheme: `/?station=LV-01` (query param)
  - Default: последняя активная станция или LV-01
  - Compare mode: наложить 2 станции по оси ΔT (не по времени)

- [ ] **3.2 World map**
  - Leaflet.js + OpenStreetMap (лёгкий, без API key)
  - Plot all stations: зелёная точка = online, серая = offline
  - Popup on click: station name, last event, ΔT, event count
  - Click → navigate to station dashboard
  - Replace "coming soon" placeholder in `/about/`

- [ ] **3.3 "Your Alarm" widget upgrade**
  - Connect to prediction API (1.2) instead of local JS solar math
  - Show confidence level (high/medium/low)
  - City search input (geocode via Nominatim free API)
  - Display: predicted time, civil dawn, sunrise, nearest station
  - Share button: "My rooster alarm is 05:28 🐓" → clipboard

- [ ] **3.4 Rebrand to OpenCrow**
  - Title: "OpenCrow" everywhere (done in header, need meta/footer/etc.)
  - Favicon: rooster silhouette or sound wave icon (SVG)
  - `<meta>` tags: description, og:title, og:image for social sharing
  - Footer: "OpenCrow · open-source citizen science · 2026"

- [ ] **3.5 Stations index page** `/stations/`
  - Grid layout: card per station
  - Card: flag emoji, station_id, name, last event time, ΔT, event count, online badge
  - Sort: by last activity or by ΔT
  - Click card → station dashboard (`/?station=XX-01`)

- [ ] **3.6 Mobile responsive polish**
  - Test on 320px, 375px, 414px widths
  - Chart: horizontal scroll or simplified view on small screens
  - Nav: hamburger menu on mobile
  - Touch: pinch-zoom on chart if possible

- [ ] **3.7 Dark/light theme** (low priority)
  - Current dark theme is excellent, keep as default
  - Optional: auto switch based on `prefers-color-scheme`
  - Only if someone asks

## Dependencies
- Needs: Prediction API (1.2) for 3.3
- Needs: Aggregation API (1.5) for 3.5 station cards
- Needs: Heartbeat data (1.6) for online/offline status

## URL Structure
```
/                   → dashboard (station=LV-01 default)
/?station=ES-01     → dashboard for specific station
/about/             → landing page (Your Alarm, About, Join)
/stations/          → all stations grid
```

## Files
- `dashboard/index.html` — main dashboard (exists, modify)
- `site/index.html` — landing/about page (exists)
- `site/stations/index.html` — stations grid (create)
- `site/favicon.svg` — icon (create)
