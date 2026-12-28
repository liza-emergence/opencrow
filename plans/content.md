---
tap_version: 0.1
title: "OpenCrow — Content & Community Plan"
source_type: collaborative
authors:
  - {type: human, name: Alex, roles: [ideation]}
  - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [architecture, drafting]}
updated: 2026-12-28
visibility: internal
---

# Module 6: Content & Community

**Channels:** GitHub, website, social media
**Language:** English (global audience)

## Context

About page написана с нарративом "10 000 лет" + объяснение "зачем, если есть алгоритм" + аналогия с LLM и объёмом данных. Нужно: отполировать, добавить визуалы, запустить присутствие.

## Tasks

- [ ] **6.1 About page polish**
  - Tighten copy: shorter sentences, punchier
  - Add inline data visualization: sample ΔT chart (static SVG or small canvas)
  - Photo/illustration: rooster silhouette against dawn
  - Mobile reading experience: comfortable line length, good spacing

- [ ] **6.2 "Build a Station" guide**
  - Hardware list with links and prices (~$25–45 total)
  - Step-by-step: flash SD → boot → install → register → deploy
  - Photos of assembled station
  - Troubleshooting: no mic detected, no wifi, can't reach API
  - Page: `/docs/build-station/` or section in README

- [ ] **6.3 GitHub README**
  - Hero: one-line description + architecture diagram
  - Badges: CI status, license, stations count
  - Quick start: run API locally, test with curl
  - Contributing guide: how to add station, submit PR, report bugs
  - _First impression for developers_

- [ ] **6.4 Social launch**
  - Twitter/X: check @opencrow availability, create if free
  - Reddit posts:
    - r/citizenscience: "We're building a global rooster monitoring network"
    - r/raspberry_pi: "LicheeRV Nano as a wildlife sensor"
    - r/dataisbeautiful: "The dawn wave — when roosters crow around the world"
  - Hacker News: "Show HN: OpenCrow" (when multi-station + map work)
  - Timing: after Wave 2 (working product, not vaporware)

- [ ] **6.5 Data stories / blog**
  - Post 1: "Day one — 31 events from a Latvian rooster"
  - Post 2: "Why roosters are better than your alarm clock (and worse)"
  - Post 3: "The dawn wave — visualizing morning across timezones"
  - Format: on the website or GitHub discussions
  - Monthly: "State of the network" report

- [ ] **6.6 Logo / visual identity**
  - Icon: rooster + sound wave + dawn gradient
  - Color palette: keep current dark dashboard theme (cyan + amber)
  - Favicon: rooster silhouette SVG
  - Social card (og:image): for link previews

## Dependencies
- 6.2 needs: working station client (module 2)
- 6.4 needs: multi-station dashboard (3.1) + map (3.2)
- 6.5 needs: accumulated data (at least 1 week)

## Tone & Voice
- Scientific but accessible
- Dry humor welcome ("Funded by: one bag of chicken feed")
- No corporate marketing speak
- Let the data speak — show charts, not adjectives
