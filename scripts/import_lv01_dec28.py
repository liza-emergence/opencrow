#!/usr/bin/env python3
"""Import 31 real LV-01 events from Dec 28, 2026 into the API."""
import requests
from datetime import datetime, timezone

API = "http://localhost:18810/api/v1/events"
KEY = "jxwlOyWnmz7XRUF7-fpg03hUQYanwrjmB7EnauRgq48"

# Raw data from dashboard: HHMMSS crow*1000 chicken*1000 dur_sec rms_abs
RAW = """052747 31 378 1 39.4
053325 35 267 1 39
055331 284 562 1 36.4
055401 72 309 2.9 36.3
055442 118 482 2.4 36.2
055521 293 655 1.5 38.5
055548 376 699 1 37.1
055728 69 262 1 38.6
060229 243 470 2.9 37.1
060305 39 311 1 38.2
062405 84 270 1 38.8
073145 182 388 1.5 35.9
074830 98 493 1.5 38.1
075522 355 528 1 38.1
080751 51 261 1 35.9
081124 208 527 1 35.6
082138 82 357 1 38.3
085826 366 686 1.5 37.3
085945 602 871 1.9 38.2
090153 626 831 1 36.7
092048 155 441 1.5 37.9
092055 243 362 1 38.3
094945 40 267 1 34.9
095011 83 294 1 35.4
095705 48 405 1 33.6
100536 273 503 1 36.4
102352 438 618 1.5 38.3
102412 183 373 1.5 38.4
114823 290 636 1 37.3
114837 391 618 1 38
125105 124 285 1 38.4"""

ok = 0
dup = 0
err = 0

for line in RAW.strip().split('\n'):
    parts = line.split()
    t = parts[0]
    hh, mm, ss = t[:2], t[2:4], t[4:6]
    ts = f"2026-12-28T{hh}:{mm}:{ss}Z"

    crow = int(parts[1]) / 1000.0
    chicken = int(parts[2]) / 1000.0
    dur = float(parts[3])
    rms = -float(parts[4])

    resp = requests.post(API, json={
        'ts': ts,
        'crow': crow,
        'chicken': chicken,
        'dur': dur,
        'rms': rms
    }, headers={'Authorization': f'Bearer {KEY}'})

    j = resp.json()
    if resp.status_code == 201:
        ok += 1
    elif j.get('duplicate'):
        dup += 1
    else:
        err += 1
        print(f"ERROR {ts}: {j}")

print(f"Done: {ok} inserted, {dup} duplicates, {err} errors")
