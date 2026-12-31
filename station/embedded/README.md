# OpenCrow Station — Embedded / BusyBox

Minimal setup for small devices (LicheeRV Nano, OpenWrt routers, any BusyBox/Buildroot system).

**Use this when:** your device already detects rooster crows and writes a log file. You just need to upload events to the OpenCrow API.

**Requirements:** `sh` + `curl` (or busybox `wget`). No Python, no pip, no apt.

## Setup

```sh
# 1. Copy upload.sh to the device
scp upload.sh root@your-device:/opt/opencrow-station/

# 2. Create API key file
echo "YOUR_API_KEY" > /opt/opencrow-station/api.key

# 3. Edit config (top of upload.sh or env vars)
#    OPENCROW_STATION_ID=LV-01
#    OPENCROW_LOG=/path/to/crowdd.log
#    OPENCROW_TZ=+02:00

# 4. Test
./upload.sh --dry-run

# 5. Cron
crontab -l > /tmp/cron.bak 2>/dev/null
cat >> /tmp/cron.bak << 'CRON'
*/10 * * * * /opt/opencrow-station/upload.sh >> /var/log/opencrow-upload.log 2>&1
0 0 * * * cp /opt/opencrow-station/crowdd.log /opt/opencrow-station/crowdd.log.1 && : > /opt/opencrow-station/crowdd.log
CRON
crontab /tmp/cron.bak
```

## Log format

upload.sh expects EVENT lines in this format:

```
EVENT: 2026-12-28 05:27:47 dur=1.0s crow=0.031 chicken=0.378 rms=-39.4 dBFS
```

## Tested on

- LicheeRV Nano (Buildroot, RISC-V)
- Any Linux with BusyBox and curl/wget
