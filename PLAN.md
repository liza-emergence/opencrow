---
tap_version: 0.1
title: "OpenCrow — Master Plan"
source_type: collaborative
authors:
  - {type: human, name: Alex, roles: [ideation, review]}
  - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [architecture, drafting]}
updated: 2026-12-28
visibility: internal
---

# OpenCrow — Master Plan

> Distributed rooster crow monitoring. The planet's morning pulse.

## Modules

| # | Module | Plan file | Owner | Priority |
|---|--------|-----------|-------|----------|
| 1 | API Backend | [plans/api-backend.md](plans/api-backend.md) | backend agent | 🔴 Wave 1 |
| 2 | Station Client | [plans/station-client.md](plans/station-client.md) | embedded agent | 🔴 Wave 1 |
| 3 | Frontend / Dashboard | [plans/frontend.md](plans/frontend.md) | frontend agent | 🟡 Wave 1–2 |
| 4 | Data & Science | [plans/data-science.md](plans/data-science.md) | data agent | 🟡 Wave 2 |
| 5 | DevOps & Infra | [plans/devops.md](plans/devops.md) | infra agent | 🟡 Wave 1–2 |
| 6 | Content & Community | [plans/content.md](plans/content.md) | Alex / content | ⚪ Wave 3 |

## Priority Waves

**Wave 1 — Make it real (this week):**
Station client on LicheeRV + batch API endpoint + GitHub repo

**Wave 2 — Make it useful (next 2 weeks):**
Prediction endpoint + Your Alarm widget + multi-station dashboard

**Wave 3 — Make it public (January):**
World map + station build guide + social launch + custom domain

**Wave 4 — Make it smart (February+):**
ML prediction model + research data export + station self-registration

## Current State (28 Dec 2026)

- ✅ PostgreSQL schema `rooster` on штаб
- ✅ Flask API on systemd (port 18810)
- ✅ Caddy reverse proxy `emergenti.cloud/api/*`
- ✅ Solar enrichment via `astral` at INSERT
- ✅ Dashboard at `/`, About page at `/about/`
- ✅ 5 stations (1 real LV-01 + 4 simulated), ~117 events
