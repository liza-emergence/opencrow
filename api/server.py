#!/usr/bin/env python3
"""
Rooster Network API Server

Receives events from stations, enriches with solar data, stores in PostgreSQL.
Serves data to the dashboard.

Endpoints:
  POST /api/v1/events          — station submits event (requires API key)
  GET  /api/v1/events          — get events (query: station, date, limit)
  GET  /api/v1/stations        — list active stations
  GET  /api/v1/stations/{id}   — station details + today's summary
"""
# ---
# tap_version: 0.1
# title: Rooster Network API Server
# source_type: collaborative
# authors:
#   - {type: human, name: Alex, roles: [ideation, review]}
#   - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [drafting]}
# updated: 2026-12-28
# visibility: internal
# ---

import os
import json
import logging
from datetime import datetime, timezone, date, timedelta
from contextlib import asynccontextmanager

import psycopg2
import psycopg2.extras
from flask import Flask, request, jsonify
from flask_cors import CORS

from astral import Observer
from astral.sun import sun, elevation, dawn as calc_dawn

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger('rooster-api')

DB_DSN = os.environ.get('DATABASE_URL', 'dbname=pa')
API_PORT = int(os.environ.get('ROOSTER_API_PORT', '18810'))

app = Flask(__name__)
CORS(app)


def get_db():
    """Get a database connection."""
    conn = psycopg2.connect(DB_DSN)
    conn.autocommit = True
    return conn


def solar_enrich(ts_utc: datetime, lat: float, lon: float, elev: float = 0) -> dict:
    """Calculate solar data for event."""
    observer = Observer(latitude=lat, longitude=lon, elevation=elev)
    d = ts_utc.date()
    result = {}

    try:
        s = sun(observer, date=d, tzinfo=timezone.utc)
        result['sunrise'] = s.get('sunrise')
        result['sunset'] = s.get('sunset')
    except ValueError:
        return result

    # Civil dawn (-6°)
    try:
        result['civil_dawn'] = calc_dawn(observer, date=d, depression=6, tzinfo=timezone.utc)
    except ValueError:
        pass

    # Nautical dawn (-12°)
    try:
        result['nautical_dawn'] = calc_dawn(observer, date=d, depression=12, tzinfo=timezone.utc)
    except ValueError:
        pass

    # Solar elevation at event time
    try:
        result['solar_elevation_deg'] = round(elevation(observer, ts_utc), 2)
    except Exception:
        pass

    # Delta T
    if result.get('sunrise'):
        delta = (ts_utc - result['sunrise']).total_seconds() / 60.0
        result['delta_t_sunrise_min'] = round(delta, 1)

    if result.get('civil_dawn'):
        delta = (ts_utc - result['civil_dawn']).total_seconds() / 60.0
        result['delta_t_civil_dawn_min'] = round(delta, 1)

    return result


# ─── Station auth ───

def authenticate_station(req):
    """Validate station API key from Authorization header."""
    auth = req.headers.get('Authorization', '')
    if not auth.startswith('Bearer '):
        return None
    token = auth[7:]
    conn = get_db()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SELECT * FROM rooster.stations WHERE api_key = %s", (token,))
        station = cur.fetchone()
        return dict(station) if station else None
    finally:
        conn.close()


# ─── POST /api/v1/events ───

@app.route('/api/v1/events', methods=['POST'])
def post_event():
    station = authenticate_station(request)
    if not station:
        return jsonify({'error': 'Invalid or missing API key'}), 401

    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'JSON body required'}), 400

    # Parse timestamp
    ts_str = data.get('ts')
    if not ts_str:
        return jsonify({'error': 'ts field required (ISO 8601 UTC)'}), 400

    try:
        ts = datetime.fromisoformat(ts_str.replace('Z', '+00:00'))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
    except ValueError:
        return jsonify({'error': 'Invalid timestamp format'}), 400

    crow = data.get('crow')
    if crow is None:
        return jsonify({'error': 'crow field required'}), 400

    # Solar enrichment
    solar = solar_enrich(ts, station['lat'], station['lon'], station.get('elevation', 0))

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO rooster.events
                (station_id, ts, crow_score, chicken_score, rms_dbfs, duration_sec,
                 sunrise, civil_dawn, nautical_dawn, solar_elevation_deg,
                 delta_t_sunrise_min, delta_t_civil_dawn_min, is_simulated)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (station_id, ts) DO NOTHING
            RETURNING id
        """, (
            station['station_id'], ts,
            float(crow),
            data.get('chicken'),
            data.get('rms'),
            data.get('dur'),
            solar.get('sunrise'),
            solar.get('civil_dawn'),
            solar.get('nautical_dawn'),
            solar.get('solar_elevation_deg'),
            solar.get('delta_t_sunrise_min'),
            solar.get('delta_t_civil_dawn_min'),
            station.get('is_simulated', False)
        ))
        result = cur.fetchone()
        if result:
            log.info(f"Event {result[0]} from {station['station_id']} at {ts}")
            return jsonify({'ok': True, 'id': result[0]}), 201
        else:
            return jsonify({'ok': True, 'duplicate': True}), 200
    except Exception as e:
        log.error(f"DB error: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


# ─── GET /api/v1/events ───

@app.route('/api/v1/events', methods=['GET'])
def get_events():
    station_id = request.args.get('station')
    date_str = request.args.get('date')  # YYYY-MM-DD
    limit = min(int(request.args.get('limit', 500)), 2000)
    min_crow = float(request.args.get('min_crow', 0))

    conditions = ["crow_score >= %s"]
    params = [min_crow]

    if station_id:
        conditions.append("station_id = %s")
        params.append(station_id)

    if date_str:
        try:
            d = date.fromisoformat(date_str)
            conditions.append("ts >= %s AND ts < %s")
            params.extend([
                datetime(d.year, d.month, d.day, tzinfo=timezone.utc),
                datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(days=1)
            ])
        except ValueError:
            return jsonify({'error': 'Invalid date format, use YYYY-MM-DD'}), 400

    where = " AND ".join(conditions)

    conn = get_db()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(f"""
            SELECT id, station_id, ts, crow_score, chicken_score, rms_dbfs, duration_sec,
                   sunrise, civil_dawn, solar_elevation_deg,
                   delta_t_sunrise_min, delta_t_civil_dawn_min
            FROM rooster.events
            WHERE {where}
            ORDER BY ts DESC
            LIMIT %s
        """, params + [limit])
        rows = cur.fetchall()

        # Serialize datetimes
        events = []
        for r in rows:
            e = dict(r)
            for k, v in e.items():
                if isinstance(v, datetime):
                    e[k] = v.isoformat()
            events.append(e)

        return jsonify({'events': events, 'count': len(events)})
    finally:
        conn.close()


# ─── GET /api/v1/stations ───

@app.route('/api/v1/stations', methods=['GET'])
def list_stations():
    conn = get_db()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("""
            SELECT s.station_id, s.name, s.country_code, s.region,
                   s.lat, s.lon, s.timezone, s.device,
                   COUNT(e.id) as total_events,
                   MAX(e.ts) as last_event,
                   MAX(e.crow_score) FILTER (WHERE e.ts > NOW() - INTERVAL '24 hours') as peak_crow_24h,
                   COUNT(e.id) FILTER (WHERE e.ts > NOW() - INTERVAL '24 hours') as events_24h
            FROM rooster.stations s
            LEFT JOIN rooster.events e ON e.station_id = s.station_id
            WHERE NOT s.is_simulated OR s.is_simulated = (COALESCE(%s, 'true'))::boolean
            GROUP BY s.station_id
            ORDER BY s.station_id
        """, (request.args.get('include_simulated', 'true'),))
        stations = []
        for r in cur.fetchall():
            st = dict(r)
            for k, v in st.items():
                if isinstance(v, datetime):
                    st[k] = v.isoformat()
            stations.append(st)
        return jsonify({'stations': stations})
    except Exception as e:
        log.error(f"DB error: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


# ─── GET /api/v1/stations/<id> ───

@app.route('/api/v1/stations/<station_id>', methods=['GET'])
def get_station(station_id):
    conn = get_db()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("""
            SELECT station_id, name, country_code, region, lat, lon, timezone, device, notes, created_at
            FROM rooster.stations WHERE station_id = %s
        """, (station_id,))
        station = cur.fetchone()
        if not station:
            return jsonify({'error': 'Station not found'}), 404

        st = dict(station)
        for k, v in st.items():
            if isinstance(v, datetime):
                st[k] = v.isoformat()
        return jsonify(st)
    finally:
        conn.close()


# ─── Health ───

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok', 'service': 'rooster-network-api'})


if __name__ == '__main__':
    log.info(f"Starting Rooster Network API on port {API_PORT}")
    app.run(host='0.0.0.0', port=API_PORT, debug=False)
