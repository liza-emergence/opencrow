---
tap_version: 0.1
title: "OpenCrow — DevOps & Infra Plan"
source_type: collaborative
authors:
  - {type: human, name: Alex, roles: [ideation]}
  - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [architecture, drafting]}
updated: 2026-12-28
visibility: internal
---

# Module 5: DevOps & Infra

**Hosts:** штаб (10.0.0.2) = API + DB, liza.st (10.0.0.5) = Caddy + static
**Code:** project root configs, `.github/`

## Context

API на systemd, Caddy reverse proxy работает, UFW настроен. Нет: GitHub repo, CI/CD, мониторинга, бэкапов.

## Tasks

- [ ] **5.1 GitHub repo** 🔴
  - Repo name: `opencrow` (Alex создаёт)
  - Structure:
    ```
    api/            — Flask API server
    station-client/ — station software
    dashboard/      — web dashboard
    site/           — landing/about pages
    analysis/       — data scripts
    docs/           — documentation
    plans/          — this plan files
    .github/        — CI/CD workflows
    ```
  - README.md: project description, architecture diagram, quickstart
  - LICENSE: MIT (code), mention CC BY 4.0 (data) in README

- [ ] **5.2 CI: lint + test**
  - GitHub Actions workflow: `.github/workflows/ci.yml`
  - On: push/PR to main
  - Steps: Python lint (ruff), pytest for API
  - API tests: health endpoint, insert event, query, predict
  - Use SQLite in-memory for test DB (no PG dependency in CI)

- [ ] **5.3 CD: deploy on merge**
  - Two targets:
    - API → SSH to штаб: git pull + restart `rooster-api` service
    - Frontend → SCP to liza.st /var/www/emergenti.cloud/
  - Trigger: merge to `main` branch
  - Deploy key: SSH key pair, store in GitHub secrets
  - Alternative: webhook on штаб that listens for GitHub push events

- [ ] **5.4 DB backup**
  - Cron daily 03:00 UTC: `pg_dump -n rooster pa | gzip > /backups/rooster-YYYY-MM-DD.sql.gz`
  - Retain: 30 days
  - Location: separate directory on штаб (or mount)
  - Test restore monthly

- [ ] **5.5 Monitoring**
  - Health check: ping `emergenti.cloud/health` every 5 min
  - Alert: Telegram message if down > 10 min
  - Можно через OpenClaw automation или внешний UptimeRobot
  - Dashboard: uptime %, response time (simple, not Grafana)

- [ ] **5.6 Domain + DNS** (when ready)
  - Register: opencrow.org (или .cloud / .app — Alex решает)
  - DNS: A record → liza.st IP
  - Caddy: add new vhost for opencrow.org
  - Redirect: emergenti.cloud/api/* → opencrow.org/api/*
  - SSL: auto via Caddy ACME

- [ ] **5.7 Logging**
  - API: structured JSON logs (not print statements)
  - Log: request method, path, station_id, response code, latency_ms
  - Rotate: logrotate or max file size
  - Grep-friendly for debugging

## Dependencies
- 5.1 blocks everything else in this module
- 5.3 needs 5.1 (GitHub repo) + SSH keys
- 5.6 needs domain purchase (Alex)

## Infra Map
```
[Internet] → Caddy (liza.st:443) → Flask API (штаб:18810) → PostgreSQL (штаб:5432)
                                  → Static files (/var/www/emergenti.cloud/)

[Station devices] → Internet → Caddy → Flask API → PostgreSQL
```
