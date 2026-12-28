#!/usr/bin/env python3
"""
Create simulated rooster stations in different countries and generate
realistic events based on solar math. Events cluster around civil dawn
with typical rooster behavior patterns.

tap_version: 0.1
source_type: ai-only
authors:
  - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [drafting]}
updated: 2026-12-28
"""

import psycopg2
import secrets
import random
from datetime import datetime, timezone, timedelta
from astral import Observer
from astral.sun import sun, dawn as calc_dawn, elevation

DB_DSN = 'dbname=pa'

STATIONS = [
    {
        'station_id': 'ES-01',
        'name': 'Andalusia Farm',
        'country_code': 'ES',
        'region': 'Andalucía',
        'lat': 37.4, 'lon': -4.5,
        'elevation': 200,
        'timezone': 'Europe/Madrid',
        'device': 'Raspberry Pi 4',
        'notes': 'Simulated — olive grove near Córdoba',
    },
    {
        'station_id': 'KE-01',
        'name': 'Nairobi Outskirts',
        'country_code': 'KE',
        'region': 'Nairobi',
        'lat': -1.3, 'lon': 36.8,
        'elevation': 1660,
        'timezone': 'Africa/Nairobi',
        'device': 'Orange Pi Zero',
        'notes': 'Simulated — equatorial station, nearly constant sunrise',
    },
    {
        'station_id': 'JP-01',
        'name': 'Chiba Rural',
        'country_code': 'JP',
        'region': 'Chiba',
        'lat': 35.6, 'lon': 140.1,
        'elevation': 30,
        'timezone': 'Asia/Tokyo',
        'device': 'LicheeRV Nano',
        'notes': 'Simulated — rice paddy village east of Tokyo',
    },
    {
        'station_id': 'BR-01',
        'name': 'Minas Gerais Fazenda',
        'country_code': 'BR',
        'region': 'Minas Gerais',
        'lat': -19.9, 'lon': -43.9,
        'elevation': 850,
        'timezone': 'America/Sao_Paulo',
        'device': 'Raspberry Pi Zero W',
        'notes': 'Simulated — coffee farm near Belo Horizonte',
    },
]


def generate_events(lat, lon, elev, d, num_roosters=2):
    """
    Generate realistic rooster events for one day.
    Roosters typically start 60-90 min before sunrise (civil dawn area),
    with peak crowing around 30 min before sunrise.
    Morning burst, then sporadic through the day.
    """
    observer = Observer(latitude=lat, longitude=lon, elevation=elev)
    try:
        s = sun(observer, date=d, tzinfo=timezone.utc)
        sunrise = s['sunrise']
        civil = calc_dawn(observer, date=d, depression=6, tzinfo=timezone.utc)
    except ValueError:
        return []

    events = []

    # Pre-dawn burst: civil_dawn - 30min to sunrise + 30min
    burst_start = civil - timedelta(minutes=random.randint(20, 45))
    burst_end = sunrise + timedelta(minutes=random.randint(10, 40))

    # Number of events in morning burst: 15-30
    n_burst = random.randint(12, 28)
    for _ in range(n_burst):
        offset_sec = random.gauss(
            (sunrise - burst_start).total_seconds() * 0.4,
            (burst_end - burst_start).total_seconds() * 0.25
        )
        ts = burst_start + timedelta(seconds=max(0, offset_sec))
        if ts > burst_end:
            ts = burst_end - timedelta(seconds=random.randint(0, 60))

        # Crow score higher near civil dawn
        minutes_from_civil = (ts - civil).total_seconds() / 60.0
        base_crow = max(0.05, 0.6 - abs(minutes_from_civil) * 0.008)
        crow = min(1.0, base_crow + random.gauss(0, 0.12))
        crow = max(0.02, crow)

        chicken = max(0.01, random.gauss(0.4, 0.15))
        dur = round(random.choice([1.0, 1.0, 1.5, 1.5, 2.0, 2.4, 2.9]), 1)
        rms = round(-random.uniform(33, 42), 1)

        events.append({
            'ts': ts,
            'crow': round(crow, 3),
            'chicken': round(chicken, 3),
            'dur': dur,
            'rms': rms,
        })

    # Sporadic daytime crowing: 3-8 events
    n_day = random.randint(3, 8)
    for _ in range(n_day):
        ts = sunrise + timedelta(minutes=random.randint(60, 420))
        crow = max(0.02, random.gauss(0.2, 0.15))
        chicken = max(0.01, random.gauss(0.35, 0.15))
        dur = round(random.choice([1.0, 1.0, 1.5]), 1)
        rms = round(-random.uniform(34, 40), 1)
        events.append({
            'ts': ts,
            'crow': round(crow, 3),
            'chicken': round(chicken, 3),
            'dur': dur,
            'rms': rms,
        })

    events.sort(key=lambda e: e['ts'])
    return events


def main():
    conn = psycopg2.connect(DB_DSN)
    conn.autocommit = True
    cur = conn.cursor()

    # Register stations
    for st in STATIONS:
        api_key = secrets.token_urlsafe(32)
        try:
            cur.execute("""
                INSERT INTO rooster.stations
                    (station_id, name, country_code, region, lat, lon, elevation,
                     timezone, device, api_key, is_simulated, notes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, %s)
                ON CONFLICT (station_id) DO NOTHING
            """, (
                st['station_id'], st['name'], st['country_code'], st['region'],
                st['lat'], st['lon'], st['elevation'],
                st['timezone'], st['device'], api_key, st['notes']
            ))
            print(f"Station {st['station_id']} registered")
        except Exception as e:
            print(f"Station {st['station_id']} error: {e}")

    # Generate events for Dec 28, 2026
    from astral.sun import dawn as calc_dawn_fn
    from datetime import date

    d = date(2026, 12, 28)

    for st in STATIONS:
        events = generate_events(st['lat'], st['lon'], st['elevation'], d)
        observer = Observer(latitude=st['lat'], longitude=st['lon'], elevation=st['elevation'])

        inserted = 0
        for ev in events:
            ts = ev['ts']
            # Solar enrichment
            try:
                s = sun(observer, date=d, tzinfo=timezone.utc)
                sunrise_t = s['sunrise']
            except ValueError:
                sunrise_t = None

            try:
                civil_dawn_t = calc_dawn(observer, date=d, depression=6, tzinfo=timezone.utc)
            except ValueError:
                civil_dawn_t = None

            try:
                nautical_dawn_t = calc_dawn(observer, date=d, depression=12, tzinfo=timezone.utc)
            except ValueError:
                nautical_dawn_t = None

            try:
                solar_elev = round(elevation(observer, ts), 2)
            except Exception:
                solar_elev = None

            dt_sunrise = round((ts - sunrise_t).total_seconds() / 60.0, 1) if sunrise_t else None
            dt_civil = round((ts - civil_dawn_t).total_seconds() / 60.0, 1) if civil_dawn_t else None

            try:
                cur.execute("""
                    INSERT INTO rooster.events
                        (station_id, ts, crow_score, chicken_score, rms_dbfs, duration_sec,
                         sunrise, civil_dawn, nautical_dawn, solar_elevation_deg,
                         delta_t_sunrise_min, delta_t_civil_dawn_min, is_simulated)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
                    ON CONFLICT (station_id, ts) DO NOTHING
                """, (
                    st['station_id'], ts,
                    ev['crow'], ev['chicken'], ev['rms'], ev['dur'],
                    sunrise_t, civil_dawn_t, nautical_dawn_t,
                    solar_elev, dt_sunrise, dt_civil
                ))
                inserted += 1
            except Exception as e:
                print(f"  Event error: {e}")

        print(f"  {st['station_id']}: {inserted} events generated for {d}")

    conn.close()
    print("Done!")


if __name__ == '__main__':
    main()
