---
tap_version: 0.1
title: OpenCrow Station — Build & Release
source_type: collaborative
authors:
  - {type: human, name: Alex, roles: [ideation, review]}
  - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [drafting]}
updated: 2027-01-01
visibility: internal
---

# 🐓 OpenCrow Station — Сборка и подготовка релиза

## Что есть в репо (исходники)

```
station/
├── crowdd.py              # Демон: микрофон → YAMNet → детект → API
├── upload.sh              # Лёгкий загрузчик (парсит лог, шлёт cURL'ом)
├── config.example.yaml    # Шаблон конфига
├── requirements.txt       # Python-зависимости
├── setup.sh               # Автоустановка (только Debian/RPi OS)
├── opencrow-station.service  # systemd unit
├── README.md              # Документация
├── SETUP_LICHEERV_NANO.md # Гайд для Buildroot/RISC-V
└── BUILD.md               # ← этот файл
```

## Что нужно станции для работы

| Файл | Размер | Откуда |
|------|--------|--------|
| `crowdd.py` | ~23 KB | Репо |
| `upload.sh` | ~2 KB | Репо |
| `config.example.yaml` | ~2 KB | Репо |
| `yamnet.tflite` | ~3.9 MB | Google TFHub¹ |
| `numpy` (wheel) | ~15 MB | PyPI |
| `PyYAML` (wheel) | ~600 KB | PyPI |
| `tflite-runtime` (wheel) | ~2 MB | PyPI / собрать² |

¹ `https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/latest/yamnet.tflite`
² Для RISC-V готового wheel нет — см. раздел ниже.

---

## Путь 1: Debian / Raspberry Pi OS (простой)

Это то, что делает `setup.sh`. Работает на RPi 3/4/5, любом ARM64 SBC с Debian.

### Шаги вручную (что setup.sh делает внутри)

```bash
# 1. Системные пакеты
apt-get update
apt-get install -y python3 python3-pip python3-venv alsa-utils

# 2. Рабочая директория
mkdir -p /opt/opencrow-station
cp crowdd.py config.example.yaml /opt/opencrow-station/
cp config.example.yaml /opt/opencrow-station/config.yaml

# 3. Python venv + зависимости
python3 -m venv /opt/opencrow-station/venv
source /opt/opencrow-station/venv/bin/activate
pip install numpy PyYAML
pip install sounddevice 2>/dev/null || true   # опционально
pip install tflite-runtime                     # на ARM64 wheel есть
deactivate

# 4. Модель YAMNet
curl -sL "https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/latest/yamnet.tflite" \
     -o /opt/opencrow-station/yamnet.tflite

# 5. systemd
cp opencrow-station.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable opencrow-station

# 6. Конфиг
nano /opt/opencrow-station/config.yaml
# → station_id, api_key, audio_device

# 7. Запуск
systemctl start opencrow-station
```

### Что получили

```
/opt/opencrow-station/
├── venv/           # Python venv (~20 MB)
├── crowdd.py       # Демон
├── yamnet.tflite   # Модель (3.9 MB)
├── config.yaml     # Конфиг станции
├── spool/          # Офлайн-очередь
├── events.jsonl    # Локальный лог детектов
└── crowdd.log      # Лог демона
```

---

## Путь 2: Buildroot / LicheeRV Nano (RISC-V)

Подробности — в `SETUP_LICHEERV_NANO.md`. Здесь суть:

- **Нет apt-get** — Python и пакеты либо в образе Buildroot, либо кросс-компилируются
- **Нет systemd** — init-скрипт `/etc/init.d/S99crowdd`
- **Нет готового tflite-runtime wheel для riscv64** — варианты:
  1. Собрать из исходников TensorFlow (долго, нужен Bazel)
  2. Использовать crowdd в RMS-only режиме (без ML)
  3. Использовать upload.sh + внешний классификатор

На LV-01 (первая станция) — пакеты ставились вручную в образ.

---

## Подготовка GitHub-релиза

### Структура релиза

```
opencrow-station-v0.1.0/
├── crowdd.py
├── upload.sh
├── config.example.yaml
├── requirements.txt
├── setup.sh
├── opencrow-station.service
├── yamnet.tflite              ← модель в комплекте
├── README.md
├── SETUP_LICHEERV_NANO.md
└── wheels/                    ← опционально, pre-built wheels
    ├── aarch64/               # RPi / ARM64
    │   ├── numpy-*.whl
    │   ├── PyYAML-*.whl
    │   └── tflite_runtime-*.whl
    └── riscv64/               # LicheeRV Nano
        ├── numpy-*.whl
        └── PyYAML-*.whl
```

### Скрипт сборки релизного архива

```bash
#!/bin/bash
# build-release.sh — собрать релизный архив для GitHub
set -euo pipefail

VERSION="${1:-0.1.0}"
NAME="opencrow-station-v${VERSION}"
OUTDIR="/tmp/${NAME}"
YAMNET_URL="https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/latest/yamnet.tflite"

echo "Building ${NAME}..."

rm -rf "${OUTDIR}"
mkdir -p "${OUTDIR}/wheels/aarch64"

# Исходники
cp crowdd.py upload.sh config.example.yaml requirements.txt \
   setup.sh opencrow-station.service README.md SETUP_LICHEERV_NANO.md \
   "${OUTDIR}/"

# Модель
if [ ! -f yamnet.tflite ]; then
    echo "Downloading YAMNet model..."
    curl -sL "${YAMNET_URL}" -o yamnet.tflite
fi
cp yamnet.tflite "${OUTDIR}/"

# Wheels для ARM64 (скачать на ARM64-машине или использовать pip download)
echo "Downloading ARM64 wheels..."
pip download --only-binary=:all: --platform manylinux2014_aarch64 \
    --python-version 311 -d "${OUTDIR}/wheels/aarch64" \
    numpy PyYAML tflite-runtime 2>/dev/null || {
    echo "⚠ Could not download aarch64 wheels (run on ARM64 or use --platform)"
    echo "  Alternatively: pip download on the target device"
}

# Архив
cd /tmp
tar czf "${NAME}.tar.gz" "${NAME}/"
echo "✅ /tmp/${NAME}.tar.gz ($(du -h /tmp/${NAME}.tar.gz | cut -f1))"

# SHA256
sha256sum "/tmp/${NAME}.tar.gz"
```

### Установка из релиза (на станции)

```bash
# Скачать релиз
wget https://github.com/liza-emergence/opencrow/releases/download/v0.1.0/opencrow-station-v0.1.0.tar.gz
tar xzf opencrow-station-v0.1.0.tar.gz
cd opencrow-station-v0.1.0

# Вариант A: Debian (автоматически)
sudo bash setup.sh

# Вариант B: Debian (из wheels, без интернета на станции)
python3 -m venv /opt/opencrow-station/venv
/opt/opencrow-station/venv/bin/pip install wheels/aarch64/*.whl
cp crowdd.py yamnet.tflite config.example.yaml /opt/opencrow-station/

# Вариант C: Buildroot (см. SETUP_LICHEERV_NANO.md)
```

---

## Как LV-01 была собрана (декабрь 2026)

Для истории — как реально ставилась первая станция:

1. **Устройство**: LicheeRV Nano, Buildroot-образ на microSD
2. **Сеть**: WiFi, статический IP
3. **Python**: уже был в образе Buildroot (3.11)
4. **numpy**: `pip install numpy` — wheel для riscv64 нашёлся
5. **tflite-runtime**: на riscv64 wheel не нашёлся → работает через upload.sh + лог
6. **Модель**: `yamnet.tflite` скопирован вручную через SCP
7. **Детектор**: пишет в `/root/yamnet/rooster.log`
8. **Загрузчик**: `upload.sh` читает лог, шлёт на API через cURL
9. **Крон**: busybox crond, `*/1 * * * *`, env-переменные прямо в crontab
10. **Автозапуск crond**: `/etc/init.d/S98crond`

### Уроки с LV-01

- **crond не запускался сам** — надо init-скрипт (в Buildroot нет systemd)
- **Опечатка в crontab** (`ooster.log` вместо `rooster.log`) — upload молча не работал
- **Дубликаты** — если `.last_sent` маркер потерялся, upload.sh перезаливает всё → нужен dedup на сервере
- **Timezone** — станция в Europe/Riga (UTC+2 зимой), API хранит UTC
