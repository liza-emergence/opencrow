---
tap_version: 0.1
title: "OpenCrow — Data & Science Plan"
source_type: collaborative
authors:
  - {type: human, name: Alex, roles: [ideation]}
  - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [architecture, drafting]}
updated: 2026-12-28
visibility: internal
---

# Module 4: Data & Science

**Stack:** Python / SQL / astral
**Host:** штаб (10.0.0.2)
**DB:** PostgreSQL `pa`, schema `rooster`
**Code:** `scripts/`, `analysis/`

## Context

~117 событий от 5 станций (1 реальная, 4 симулированные). Solar enrichment работает. Скрипт генерации симулированных данных есть. Нет: регулярной генерации, аналитики, экспорта.

## Tasks

- [ ] **4.1 Daily simulation pipeline**
  - Cron job: каждый день в 00:05 UTC генерить события для 4 fake станций
  - Использовать `create_simulated_stations.py` как базу
  - Варьировать: кол-во событий ±30%, шум в ΔT, сезонные сдвиги
  - Зимой: раньше крик (длиннее ночь → ΔT больше отрицательный)
  - Летом: позже (короче ночь)
  - _Why:_ Пока нет реальных станций, нужен поток данных для demo

- [ ] **4.2 ΔT cross-station analysis**
  - Скрипт: `analysis/delta_t_report.py`
  - Вход: все события за N дней
  - Выход: JSON + markdown таблица
  - Метрики на станцию: mean ΔT, median, std, min, max, count
  - Сравнение по широте: scatter plot (latitude vs avg ΔT)
  - Гипотеза: ΔT зависит от широты? (высокие широты → больше разброс?)

- [ ] **4.3 Research data export**
  - Nightly dump: CSV со всеми событиями + solar data
  - Anonymize: lat/lon округлить до ±0.5° для публичного датасета
  - Full precision: доступен по запросу (research access)
  - Формат: один CSV, столбцы = API schema + solar columns
  - Лицензия: CC BY 4.0

- [ ] **4.4 Prediction model v2**
  - Вместо "civil dawn − 70 min" → обученная модель
  - Features: latitude, day_of_year, temperature (если есть), station_altitude
  - Target: actual first_crow_time
  - Метод: Ridge regression для начала (не overengineer)
  - Evaluate: MAE vs baseline (constant ΔT)
  - Deploy: модель в API endpoint (1.2) заменяет хардкод

- [ ] **4.5 "Dawn wave" visualization data**
  - Для каждого дня: время первого крика по станциям, отсортированное по долготе
  - Показать: "волна рассвета" катится по Земле с востока на запад
  - Данные в JSON, визуализация — задача фронтенда (3.2)

## Dependencies
- Needs: накопление данных (больше дней → лучше анализ)
- Provides: данные для prediction API (1.2), visualization (3.2)

## Files
- `scripts/create_simulated_stations.py` — exists (adapt for daily cron)
- `analysis/delta_t_report.py` — create
- `analysis/prediction_model.py` — create
- `exports/` — nightly CSV dumps
