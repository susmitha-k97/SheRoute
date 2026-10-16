# SheRoute

SheRoute: AI-Powered Urban Safety Corridor Intelligence Platform

Pilot region: **Kurnool Urban Area, Andhra Pradesh, India**

## Problem

Existing navigation systems optimise travel time and distance while giving limited
consideration to urban safety factors. This leaves vulnerable road users without
any indication of relative road-level risk when choosing a route.

## Objective

Develop an urban safety decision-support platform that evaluates road-segment
**relative risk** from available geospatial data and recommends **fastest**,
**safest** (lowest estimated risk), and **balanced** routes.

SheRoute does **not** guarantee personal safety. Scores are estimated relative
indicators based on the data available at the time of computation.

## Core Features

| Feature | Status |
|---|---|
| Explainable baseline road-level risk and safety scores | Implemented |
| Fastest / Safest / Balanced route recommendation | Implemented |
| Community incident reporting | Implemented |
| Emergency facility information and numbers | Implemented |
| Urban safety analytics | Implemented |
| Real Kurnool OSM road network (15,374 segments) | Acquired |
| Real Kurnool OSM facility data (155 nodes) | Acquired |
| Accident data integration | Not acquired — documented limitation DS-03 |
| Lighting indicators | Not acquired — documented limitation |
| ML-based scoring | Deferred — no labeled data yet |

## Documentation

| Document | Content |
|---|---|
| `docs/SRS.md` | Requirements, scope, constraints |
| `docs/architecture.md` | System components and data flow |
| `docs/database_design.md` | PostGIS schema and table design |
| `docs/safety_and_routing_design.md` | Scoring formula, routing algorithm |
| `docs/technology_and_modules.md` | Stack rationale and module design |
| `docs/data_acquisition.md` | Data sources, workflow, limitations |
| `docs/dataset_inventory.md` | DS-01 through DS-04 with counts and licenses |
| `docs/api_contracts.md` | All endpoint request/response schemas |
| `docs/testing.md` | Test strategy, test files, and results |

## Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12 · FastAPI · uvicorn |
| Data processing | Pandas · GeoPandas · Shapely |
| Geospatial CRS | EPSG:4326 storage · EPSG:32644 (UTM 44N) metric ops |
| Routing | NetworkX DiGraph · scipy KDTree |
| Database | PostgreSQL + PostGIS (Docker) |
| Frontend | React 18 · Vite 5 · Leaflet + react-leaflet |
| Testing | pytest · npm run build |

## Setup

```text
# 1. Create and activate virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows PowerShell
source .venv/bin/activate       # Linux / macOS

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Copy environment config
copy .env.example .env          # Windows
cp .env.example .env            # Linux / macOS
```

No configuration changes are needed to run with the bundled real Kurnool data.
`DATABASE_URL` in `.env` is only required for PostGIS integration.

## Run the backend

```text
uvicorn backend.main:app --reload --port 8000
```

**Startup sequence** (runs automatically):

1. Loads `data/raw/roads/kurnool_roads_raw.json` → 15,374 road segments
2. Loads `data/raw/facilities/kurnool_facilities_raw.json` → 155 facilities
3. Pre-projects 155 facility locations to UTM 44N (once)
4. Computes proximity features for all 15,374 roads
5. Applies `baseline_v1` safety scoring
6. Builds NetworkX routing graph (10,931 nodes · 29,379 edges)

Expected startup time: **~43 seconds** on a standard laptop.

The API is available at `http://127.0.0.1:8000` once the log line
`Application startup complete` appears.

Falls back to 4-road synthetic fixtures if the real data cache files are absent
(`data_mode` in `/api/health` will show `synthetic_test`).

## Run the frontend

```text
cd frontend
npm install          # first time only
npm run dev          # dev server at http://localhost:5173
```

The Vite dev server proxies `/api` to port 8000. Open `http://localhost:5173`
after the backend has finished loading.

For a production build:

```text
npm run build        # output in frontend/dist/
```

## Optional: PostGIS via Docker

```text
docker compose up -d
psql $DATABASE_URL -f database/schema.sql
python -m etl.run_etl --osm-roads --osm-facilities --database-url $DATABASE_URL
```

## Run tests

```text
# Fast unit tests (recommended — completes in under 5 seconds)
pytest tests/ -m "not integration" --ignore=tests/test_store.py -q

# Full unit suite including real-data store test (~43s for spatial matching)
pytest tests/ -m "not integration" -q

# Integration tests require DATABASE_URL pointing at a live PostGIS instance
pytest tests/ -m integration
```

Current test results: **115 unit tests pass · 5 integration tests skip** (no PostGIS).

## ETL command-line tool

```text
# Dry-run validation (no database required)
python -m etl.run_etl --osm-roads --osm-facilities --dry-run

# Download fresh OSM data from Overpass API
python -m etl.run_etl --osm-roads --osm-facilities --dry-run

# Full load into PostGIS
python -m etl.run_etl --osm-roads --osm-facilities --database-url postgresql://...
```

## Demonstration steps

1. Start the backend: `uvicorn backend.main:app --port 8000`
2. Wait for `Application startup complete` in the terminal (~43s)
3. Start the frontend: `cd frontend && npm run dev`
4. Open `http://localhost:5173` in a browser
5. Click the map to set an origin and destination within Kurnool
6. Click **Compare routes** to see Fastest, Safest, and Balanced options
7. Observe coloured route lines on the map and estimated risk scores
8. Switch to the **Reports** tab and click the map to place a safety observation
9. Switch to **Emergency** to see emergency numbers and nearby facilities
10. Switch to **Analytics** to view the risk distribution across 15,374 road segments

## Machine learning

The current implementation uses an explainable weighted baseline (`baseline_v1`).
Supervised ML is not included until labeled data and a documented evaluation
procedure exist. No accuracy, precision, recall, or F1 figures are claimed.

## Safety disclaimers

- Scores are **relative estimates** from available data. They do not mean a route
  is guaranteed safe, crime-free, or danger-free.
- This application does not replace emergency services.
- No accident dataset has been acquired for Kurnool (DS-03). Risk scores are
  therefore driven by **facility proximity only** until accident data is loaded.
  The risk range on real data is 0.00–0.20 (maximum 0.20 from infrastructure weight).

## Limitations

| Limitation | Notes |
|---|---|
| No accident data | DS-03 — see `docs/dataset_inventory.md` |
| No lighting data | Feature slot exists; value is NULL |
| Backend startup ~43s | Spatial matching: 15,374 roads × 155 facilities |
| No Docker on dev machine | PostGIS integration tests always skip |
| No git remote | Repository is local only |
| Community weight 0.15 | Applies on next server restart after reports accumulate |

## Configuration assumptions

Scoring weights and balanced-route α/β are in `.env` (see `.env.example`).
They are **project assumptions for the baseline prototype** and are not
scientifically validated weights.

Geometries are stored in EPSG:4326. Distances use EPSG:32644 (UTM zone 44N,
appropriate for Kurnool, Andhra Pradesh).
