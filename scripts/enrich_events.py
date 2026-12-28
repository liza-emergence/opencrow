#!/usr/bin/env python3
"""
Enrich rooster detection events with solar position data.

Takes raw events (JSON lines from LicheeRV detector) and adds:
- sunrise, sunset times
- civil / nautical / astronomical dawn
- solar elevation at event time
- ΔT (minutes from event to sunrise — negative = before sunrise)

No external API needed — pure astronomical math via `astral`.

Usage:
  # Single event from stdin
  echo '{"ts":"2026-12-28T09:27:21Z","crow":0.60,"chicken":0.73,"rms":-36.7,"dur":1.0}' | \
    python3 enrich_events.py --lat 56.95 --lon 24.10

  # File of JSON lines
  python3 enrich_events.py --lat 56.95 --lon 24.10 -i events.jsonl -o enriched.jsonl

  # Specific station config
  python3 enrich_events.py --station stations/LV-001.json -i events.jsonl
"""
# ---
# tap_version: 0.1
# title: Rooster event solar enrichment
# source_type: collaborative
# authors:
#   - {type: human, name: Alex, roles: [ideation]}
#   - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [drafting]}
# updated: 2026-12-28
# visibility: internal
# ---

import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

from astral import Observer
from astral.sun import sun, elevation


def solar_data(dt_utc: datetime, lat: float, lon: float, elev: float = 0.0) -> dict:
    """Calculate solar parameters for a given UTC datetime and location."""
    observer = Observer(latitude=lat, longitude=lon, elevation=elev)
    date = dt_utc.date()

    try:
        s = sun(observer, date=date, tzinfo=timezone.utc)
    except ValueError:
        # Polar regions: sun may not rise/set
        s = {}

    # Solar elevation at event time
    try:
        sol_elev = elevation(observer, dt_utc)
    except Exception:
        sol_elev = None

    result = {}

    # Dawn phases (earliest to latest)
    for key in ("dawn", "sunrise", "noon", "sunset", "dusk"):
        if key in s:
            result[key] = s[key].isoformat()

    # Civil dawn = "dawn" in astral (sun at -6°)
    # Also compute nautical (-12°) and astronomical (-18°) manually
    # astral.sun.dawn() defaults to depression=6 (civil)
    from astral.sun import dawn as calc_dawn
    for name, depression in [("civil_dawn", 6), ("nautical_dawn", 12), ("astronomical_dawn", 18)]:
        try:
            d = calc_dawn(observer, date=date, depression=depression, tzinfo=timezone.utc)
            result[name] = d.isoformat()
        except ValueError:
            result[name] = None

    if sol_elev is not None:
        result["solar_elevation_deg"] = round(sol_elev, 2)

    # ΔT: event time minus sunrise (negative = before sunrise)
    if "sunrise" in s:
        delta = (dt_utc - s["sunrise"]).total_seconds() / 60.0
        result["delta_t_sunrise_min"] = round(delta, 1)

    if result.get("civil_dawn") and result["civil_dawn"]:
        try:
            civil_dt = datetime.fromisoformat(result["civil_dawn"])
            delta_civil = (dt_utc - civil_dt).total_seconds() / 60.0
            result["delta_t_civil_dawn_min"] = round(delta_civil, 1)
        except Exception:
            pass

    return result


def enrich_event(event: dict, lat: float, lon: float, elev: float = 0.0,
                 station_id: str = None) -> dict:
    """Add solar data and optional station metadata to a raw event."""
    ts_str = event.get("ts") or event.get("timestamp")
    if not ts_str:
        return event

    # Parse timestamp
    dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)

    enriched = dict(event)

    # Station metadata
    if station_id:
        enriched["station_id"] = station_id
    enriched["lat"] = lat
    enriched["lon"] = lon

    # Solar enrichment
    solar = solar_data(dt, lat, lon, elev)
    enriched["solar"] = solar

    return enriched


def load_station_config(path: str) -> dict:
    """Load station config JSON: {station_id, lat, lon, elevation}."""
    with open(path) as f:
        return json.load(f)


def main():
    parser = argparse.ArgumentParser(description="Enrich rooster events with solar data")
    parser.add_argument("--lat", type=float, help="Station latitude")
    parser.add_argument("--lon", type=float, help="Station longitude")
    parser.add_argument("--elevation", type=float, default=0.0, help="Station elevation (m)")
    parser.add_argument("--station-id", type=str, default=None, help="Station identifier")
    parser.add_argument("--station", type=str, help="Station config JSON file (overrides lat/lon)")
    parser.add_argument("-i", "--input", type=str, help="Input JSONL file (default: stdin)")
    parser.add_argument("-o", "--output", type=str, help="Output JSONL file (default: stdout)")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON")
    args = parser.parse_args()

    # Station config
    lat, lon, elev, station_id = args.lat, args.lon, args.elevation, args.station_id
    if args.station:
        cfg = load_station_config(args.station)
        lat = cfg.get("lat", lat)
        lon = cfg.get("lon", lon)
        elev = cfg.get("elevation", elev)
        station_id = cfg.get("station_id", station_id)

    if lat is None or lon is None:
        print("Error: --lat and --lon required (or use --station config)", file=sys.stderr)
        sys.exit(1)

    # I/O
    fin = open(args.input) if args.input else sys.stdin
    fout = open(args.output, "w") if args.output else sys.stdout

    indent = 2 if args.pretty else None

    for line in fin:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            print(f"SKIP: {line}", file=sys.stderr)
            continue

        enriched = enrich_event(event, lat, lon, elev, station_id)
        fout.write(json.dumps(enriched, indent=indent, ensure_ascii=False) + "\n")

    if args.input:
        fin.close()
    if args.output:
        fout.close()


if __name__ == "__main__":
    main()
