---
tap_version: 0.1
title: "OpenCrow Station — полный гайд по установке на LicheeRV Nano"
source_type: collaborative
authors:
  - {type: human, name: Alex, roles: [ideation, hardware, review]}
  - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [drafting]}
updated: 2027-01-01
visibility: internal
---

# 🐓 OpenCrow Station — Setup Guide: Sipeed LicheeRV Nano

Пошаговая инструкция по развёртыванию станции мониторинга петухов на **Sipeed LicheeRV Nano** (RISC-V, ~$15).

> Основано на реальном опыте установки станции **LV-01** (Видземе, Латвия, декабрь 2026).

---

## 1. Железо

| Компонент | Что используем | Цена |
|-----------|---------------|------|
| SBC | Sipeed LicheeRV Nano (C906 RISC-V, 256 MB RAM) | ~$15 |
| Микрофон | USB-микрофон (любой, поддерживающий ALSA) | ~$5 |
| Питание | USB-C 5V/1A | — |
| Хранилище | MicroSD 8 GB+ | ~$5 |
| Опционально | WiFi-модуль (есть в WiFi-варианте Nano) | — |

**Итого: ~$25 за станцию.**

---

## 2. Подготовка SD-карты

LicheeRV Nano поставляется с Buildroot-образом на SPI-флеше. Для OpenCrow используем образ на microSD.

### 2.1 Скачать образ

Официальные образы: [Sipeed Wiki — LicheeRV Nano](https://wiki.sipeed.com/hardware/en/lichee/RV_Nano/1_intro.html)

Используем **Buildroot** образ (лёгкий, busybox).

> ⚠️ Это **не Debian**. Шелл = `ash` (busybox). Нет `apt-get`, нет `systemd`. Всё минимально.

### 2.2 Прошить на карту

```bash
# На своём компьютере (macOS/Linux)
sudo dd if=licheerv_nano_buildroot.img of=/dev/sdX bs=4M status=progress
sync
```

### 2.3 Первый запуск

1. Вставить microSD в Nano
2. Подключить USB-C к компьютеру (питание + RNDIS — сеть через USB)
3. Дождаться загрузки (~15 сек)
4. Подключиться: `ssh root@192.168.42.1` (RNDIS-адрес по умолчанию)

Пароль по умолчанию зависит от образа (часто пустой или `licheepi`).

---

## 3. Настройка сети

### WiFi (если есть WiFi-модуль)

```bash
# Создать конфиг
cat > /etc/wpa_supplicant.conf << 'EOF'
network={
    ssid="ИмяСети"
    psk="Пароль"
}
EOF

# Подключиться
wpa_supplicant -B -i wlan0 -c /etc/wpa_supplicant.conf
udhcpc -i wlan0
```

### Ethernet через USB (RNDIS)

Работает из коробки — Nano появляется как сетевое устройство при подключении USB-C к компьютеру. Адрес: `192.168.42.1`.

### Проверить интернет

```bash
ping -c 3 opencrow.org
```

---

## 4. Установка компонентов

### 4.1 Создать рабочую директорию

```bash
mkdir -p /root/yamnet
cd /root/yamnet
```

### 4.2 Python и зависимости

В Buildroot Python обычно уже есть. Проверить:

```bash
python3 --version
```

Если нет — придётся либо собрать образ с Python, либо использовать другой образ.

Установить pip (если нет):
```bash
curl -sL https://bootstrap.pypa.io/get-pip.py | python3
```

Установить зависимости:
```bash
pip3 install numpy PyYAML
```

### 4.3 TFLite Runtime на RISC-V

> ⚠️ Это самый нетривиальный шаг. `pip install tflite-runtime` скорее всего **не найдёт** готовый wheel для RISC-V.

**Вариант A: Кросс-компиляция** (рекомендуемый)

На мощной машине (x86/ARM):
```bash
git clone https://github.com/tensorflow/tensorflow.git
cd tensorflow
# Собрать tflite-runtime для riscv64
# (Подробная инструкция зависит от версии TF)
```

Скопировать собранный `.whl` на Nano и установить.

**Вариант B: Предсобранный wheel**

Поискать готовые сборки для `riscv64` на PyPI или GitHub.

**Вариант C: RMS-only режим**

Без TFLite демон работает в упрощённом режиме — логирует только уровень звука (dBFS), без классификации. Полезно для тестирования аудио-тракта.

### 4.4 Скачать YAMNet модель

```bash
cd /root/yamnet
curl -sL -o yamnet.tflite \
  "https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/latest/yamnet.tflite"
ls -lh yamnet.tflite   # ~3.9 MB
```

### 4.5 Проверить USB-микрофон

```bash
# Подключить микрофон и проверить
arecord -l
# Должно показать USB Audio устройство
# Запомнить card/device номер, например card 1, device 0 → plughw:1,0

# Тестовая запись (5 секунд)
arecord -D plughw:1,0 -f S16_LE -r 16000 -d 5 /tmp/test.wav
# Если записалось без ошибок — микрофон работает
```

---

## 5. Установка демона (crowdd)

### 5.1 Скопировать файлы

С компьютера (где склонирован репо):
```bash
scp crowdd.py root@192.168.42.1:/root/yamnet/
scp config.example.yaml root@192.168.42.1:/root/yamnet/config.yaml
```

### 5.2 Настроить конфиг

```bash
vi /root/yamnet/config.yaml
```

Обязательно указать:
```yaml
station_id: "LV-01"              # Ваш ID станции
api_url: "https://opencrow.org/api/v1"
api_key: "ваш-api-ключ"          # Получить на opencrow.org/host

audio_device: "plughw:1,0"       # Из вывода arecord -l
sample_rate: 16000

crow_threshold: 0.35
log_file: "/root/yamnet/crowdd.log"       # ⚠️ АБСОЛЮТНЫЙ путь!
event_log: "/root/yamnet/events.jsonl"    # ⚠️ АБСОЛЮТНЫЙ путь!
```

> ⚠️ **Все пути должны быть абсолютными!** На Buildroot рабочая директория при запуске через cron или init — `/`, поэтому относительные пути (`crowdd.log`) приведут к ошибкам типа `-sh: crowdd.log: not found`.

### 5.3 Тест

```bash
cd /root/yamnet
python3 crowdd.py --test-mic     # проверить микрофон
python3 crowdd.py --test-api     # проверить API
python3 crowdd.py                # запустить вручную, Ctrl+C чтобы остановить
```

---

## 6. Upload-скрипт

Демон `crowdd.py` пишет события в лог-файл. Отдельный скрипт `upload.sh` читает лог и отправляет новые события на API.

### 6.1 Скопировать скрипт

```bash
scp opencrow-uploader.sh root@192.168.42.1:/root/yamnet/upload.sh
chmod +x /root/yamnet/upload.sh
```

### 6.2 Как он работает

- Читает `EVENT:` строки из лог-файла (`rooster.log` или `crowdd.log`)
- Запоминает последнюю отправленную метку времени в `.last_sent`
- Собирает новые события в JSON-батч
- POST'ит на `https://opencrow.org/api/v1/stations/{ID}/events`
- Чистый POSIX sh — работает на busybox без bash

### 6.3 Тест вручную

```bash
# Сухой прогон — покажет что отправится, не отправляя
OPENCROW_API_KEY='ваш-ключ' OPENCROW_LOG=/root/yamnet/rooster.log \
  /root/yamnet/upload.sh --dry-run

# Реальная отправка
OPENCROW_API_KEY='ваш-ключ' OPENCROW_LOG=/root/yamnet/rooster.log \
  /root/yamnet/upload.sh
```

---

## 7. Cron — автоматическая отправка

> ⚠️ **Это самая коварная часть на Buildroot.** Три вещи, которые могут пойти не так: (1) демон crond не запущен, (2) неправильные пути, (3) опечатки в переменных.

### 7.1 Убедиться что crond запущен

```bash
ps | grep crond
```

Если пусто — запустить:
```bash
crond -b
```

### 7.2 Создать init-скрипт для crond (переживёт ребут)

```bash
cat > /etc/init.d/S98crond << 'INITEOF'
#!/bin/sh
case "$1" in
start)
    mkdir -p /var/spool/cron/crontabs
    crond -b
    ;;
stop)
    killall crond 2>/dev/null
    ;;
esac
INITEOF
chmod +x /etc/init.d/S98crond
```

> На Buildroot init-скрипты в `/etc/init.d/` запускаются по номеру — `S98` значит «почти последний». Скрипт `S98crond` создаёт директорию для кронтабов и запускает `crond` в фоне.

### 7.3 Добавить задание в cron

```bash
crontab -e
```

Вставить **одну строку** (внимательно проверить пути!):

```cron
* * * * * OPENCROW_API_KEY='ваш-api-ключ' OPENCROW_LOG=/root/yamnet/rooster.log /root/yamnet/upload.sh >> /root/yamnet/upload.log 2>&1
```

Разбор:
- `* * * * *` — каждую минуту
- `OPENCROW_API_KEY='...'` — ключ передаётся через env (крон не наследует окружение)
- `OPENCROW_LOG=/root/yamnet/rooster.log` — **абсолютный** путь к лог-файлу демона
- `/root/yamnet/upload.sh` — **абсолютный** путь к скрипту
- `>> /root/yamnet/upload.log 2>&1` — логирование вывода скрипта

### 7.4 Проверить что cron подхватил

```bash
crontab -l
# Должна показать вашу строку

# Файл хранится здесь (busybox crond):
cat /var/spool/cron/crontabs/root
```

### 7.5 Проверить что работает

Подождать 1–2 минуты, затем:

```bash
tail -5 /root/yamnet/upload.log
```

Ожидаемый вывод:
```
2027-01-01 14:30:01 Found 3 new events
2027-01-01 14:30:01 Sent 3 events — OK (201)
```

Если пусто — скрипт вышел без новых событий (нормально, если rooster.log не обновился).

---

## 8. Типичные ошибки и решения

### ❌ `-sh: */30: not found`

**Причина:** В кронтабе было `*/30 * * * *`, но busybox ash интерпретировал строку неправильно (возможно, в файле кронтаба не было правильного перевода строки).

**Решение:** Использовать `* * * * *` (каждую минуту) — скрипт сам пропускает уже отправленные события. Или `*/10 * * * *` — каждые 10 минут.

### ❌ `-sh: crowdd.log: not found`

**Причина:** Переменная `OPENCROW_LOG=crowdd.log` указана без полного пути. Cron запускает скрипт с рабочей директорией `/`, поэтому busybox ищет `/crowdd.log`.

**Решение:** Всегда использовать абсолютные пути:
```
OPENCROW_LOG=/root/yamnet/rooster.log
```

### ❌ crond не работает после ребута

**Причина:** На Buildroot нет systemd. Crond нужно запускать явно.

**Решение:** Создать init-скрипт `/etc/init.d/S98crond` (см. раздел 7.2).

### ❌ Данные приходят большими батчами, а не каждую минуту

**Причина:** Crond не был запущен. Данные отправились только когда запустили `upload.sh` вручную.

**Решение:** Проверить `ps | grep crond`. Если пусто — `crond -b` и проверить init-скрипт.

### ❌ Дубли в базе данных

**Причина:** При повторном запуске upload.sh без `.last_sent` маркера (или при его удалении) все события отправляются заново.

**Решение:** Не удалять файл `/root/yamnet/.last_sent`. Если дубли появились — очистить на сервере:
```sql
DELETE FROM events a USING events b
WHERE a.id > b.id
  AND a.station_id = b.station_id
  AND a.observed_at = b.observed_at
  AND a.crow_confidence = b.crow_confidence
  AND a.chicken_confidence = b.chicken_confidence
  AND a.rms_dbfs = b.rms_dbfs;
```

### ❌ Время на устройстве неправильное

**Причина:** LicheeRV Nano не имеет батарейки для RTC. После ребута время сбрасывается.

**Решение:** Синхронизировать через NTP при загрузке:
```bash
# Добавить в init или в начало скрипта демона:
ntpd -q -p pool.ntp.org 2>/dev/null || true
```

Или в `/etc/init.d/S50ntp`:
```bash
#!/bin/sh
case "$1" in
start) ntpd -q -p pool.ntp.org &;;
esac
```

### ❌ PermissionError при записи лога API-сервером

Это ошибка на стороне **сервера** (не станции). API на multi-сервере пытается писать в `/var/log/caddy/opencrow-api.log` без прав.

---

## 9. Мониторинг станции

### Проверить что демон работает

```bash
ps | grep python
# Должен быть процесс crowdd.py
```

### Проверить последние события

```bash
tail -10 /root/yamnet/rooster.log
# EVENT: 2027-01-01 05:39:49 dur=1.5s crow=0.720 chicken=0.884 rms=-36.9 dBFS
```

### Проверить последний аплоад

```bash
tail -5 /root/yamnet/upload.log
cat /root/yamnet/.last_sent
# 2027-01-01T05:39:49   ← последняя отправленная метка
```

### Проверить на сервере

```bash
curl -s "https://opencrow.org/api/v1/events?station=LV-01&date=$(date +%Y-%m-%d)&limit=5" | python3 -m json.tool
```

Или открыть https://opencrow.org — данные обновляются каждые 60 секунд.

---

## 10. Файловая структура на устройстве

```
/root/yamnet/
├── crowdd.py            # Демон-классификатор
├── config.yaml          # Конфигурация станции
├── yamnet.tflite        # YAMNet модель (3.9 MB)
├── upload.sh            # Скрипт отправки событий
├── rooster.log          # Лог событий демона (EVENT: строки)
├── upload.log           # Лог аплоадера (cron вывод)
├── .last_sent           # Маркер последней отправки (timestamp)
├── events.jsonl         # Локальный JSON-лог событий
└── spool/               # Очередь при офлайне
```

```
/etc/init.d/
├── S98crond             # Init-скрипт для cron-демона
└── S50ntp               # (опционально) NTP-синхронизация
```

---

## 11. Чеклист после установки

- [ ] USB-микрофон виден в `arecord -l`
- [ ] `python3 crowdd.py --test-mic` проходит
- [ ] `python3 crowdd.py --test-api` проходит (ответ 200/201)
- [ ] Демон запущен и пишет в `rooster.log`
- [ ] `crond` запущен (`ps | grep crond` — не пусто)
- [ ] Init-скрипт `/etc/init.d/S98crond` на месте и `+x`
- [ ] `crontab -l` показывает строку с upload.sh
- [ ] Все пути в кронтабе — **абсолютные**
- [ ] `OPENCROW_LOG` указывает на правильный файл (rooster.log, не ooster.log!)
- [ ] `upload.log` обновляется каждую минуту
- [ ] Время на устройстве правильное (`date`)
- [ ] Данные видны на https://opencrow.org
- [ ] `.last_sent` файл существует после первой отправки

---

## Ссылки

- Проект: https://opencrow.org
- GitHub: https://github.com/liza-emergence/opencrow
- API документация: https://api.opencrow.org
- Sipeed LicheeRV Nano Wiki: https://wiki.sipeed.com/hardware/en/lichee/RV_Nano/1_intro.html
