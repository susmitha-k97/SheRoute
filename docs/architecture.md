# SheRoute System Architecture

## 1. System Overview

SheRoute is a modular urban safety intelligence and safety-aware routing platform.

The system integrates heterogeneous urban safety-related datasets, processes them
through an ETL pipeline, stores geospatial information, calculates road-level
safety/risk scores, and generates route recommendations based on travel time and
estimated risk.

The initial implementation focuses on **Kurnool Urban Area, Andhra Pradesh** as
the pilot region.

---

## 2. High-Level Architecture

```
Real Kurnool OSM Data
        ↓
ETL Pipeline  (etl/)
        ↓
In-Memory Store  (backend/services/store.py)   ←→   PostgreSQL + PostGIS (optional)
        ↓
Safety Intelligence Engine  (safety_engine/)
        ↓
Road-Level Safety/Risk Scores (baseline_v1)
        ↓
Routing Engine  (routing/)
        ↓
Fastest / Safest / Balanced Routes
        ↓
FastAPI Backend  (backend/)
        ↓
React + Leaflet Frontend  (frontend/)
```

---

## 3. Data Sources (current implementation)

| Dataset | Source | Status | Records |
|---|---|---|---|
| Road network | OpenStreetMap via Overpass API | Acquired | 5,962 OSM ways → 15,374 segments |
| Emergency facilities | OpenStreetMap via Overpass API | Acquired | 155 nodes |
| Accident data | Official government records | Not acquired (DS-03) | — |
| Lighting indicators | Infrastructure dataset | Not acquired | — |
| Community reports | User submission via app | Live (accumulates) | — |

Only legitimate and documented data sources are used. Fabricated data is
explicitly prohibited. See `docs/dataset_inventory.md` for full details.

---

## 4. ETL Pipeline (`etl/`)

### Extract (`etl/extract/`)

- `__init__.py` — GeoJSON, CSV, Shapefile/GeoPackage extractors
- `osm.py` — Overpass API extractor for roads and facilities

OSM ways are **split at intersection nodes** during extraction to ensure the
routing graph is properly connected. Without splitting, the graph was found to
have 4,184 strongly connected components (largest: 38 nodes, 0.4% coverage).
After splitting: 85 SCCs, largest covers 97.6% of nodes.

Road ID format after splitting: `osm-{way_id}-{segment_index}`

### Transform (`etl/transform/__init__.py`)

- Coordinate validation (WGS84 range checks)
- Geometry type enforcement (LineString for roads, Point for points)
- Duplicate ID detection
- Speed limit fallback by road type
- Missing field handling

### Load (`etl/load/postgis.py`)

Upsert loaders for all 6 PostGIS tables using raw psycopg. All loaders
use `ON CONFLICT ... DO UPDATE` for idempotency.

### CLI runner (`etl/run_etl.py`)

```
python -m etl.run_etl --osm-roads --osm-facilities --dry-run
```

Includes a synthetic data guard: records with `source=synthetic_test`
trigger a warning to prevent test fixtures being loaded as real data.

---

## 5. Geospatial Database

PostgreSQL with PostGIS — 6 core tables defined in `database/schema.sql`.
All geometries stored in EPSG:4326. Metric distances computed in EPSG:32644
(UTM 44N — Kurnool, Andhra Pradesh).

Tables: `roads`, `accidents`, `facilities`, `community_reports`,
`safety_features`, `road_scores`.

GiST spatial indices on all geometry columns. Foreign-key constraints with
`ON DELETE CASCADE` from `safety_features` and `road_scores` to `roads`.

**In-memory mode:** The backend also operates without PostGIS using an
in-memory store (`backend/services/store.py`). On startup, `load_real()`
loads from the Overpass cache files in `data/raw/`. This is the default
mode for development and demonstration.

---

## 6. Safety Intelligence Engine (`safety_engine/`)

### Feature engineering (`safety_engine/features/__init__.py`)

Computes per-road features by spatial matching:
- Accident and report points matched to roads via nearest-road search
  within `snap_radius_m` (default 50 m)
- Facility proximity: minimum UTM-projected distance from road to any facility

**Performance:** 155 facility geometries are projected to UTM 44N once
before the per-road loop, reducing pyproj calls from 2,382,970 to 155.
Startup time: ~43 s (down from ~73 s before optimization).

### Scoring (`safety_engine/scoring/__init__.py`)

Model `baseline_v1` — explainable weighted sum after min-max normalisation.
See `docs/safety_and_routing_design.md` for the full formula.

---

## 7. Routing Engine (`routing/`)

| File | Responsibility |
|---|---|
| `graph.py` | Build NetworkX DiGraph; KDTree nearest-node lookup |
| `engine.py` | Shortest-path search; length-weighted risk aggregation; disclaimer |
| `fastest.py` | Minimise travel time |
| `safest.py` | Minimise risk × length (exposure-style) |
| `balanced.py` | α × norm(time) + β × risk |

Real Kurnool graph: **10,931 nodes · 29,379 directed edges**.

---

## 8. Backend API (`backend/`)

FastAPI application with 9 endpoints. On startup the lifespan function
calls `store.load_real()` which runs the full ETL → feature → scoring →
graph pipeline (~43 s). Falls back to 4-road synthetic fixtures if the
real cache files are absent.

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | GET | Data mode, road count |
| `/api/routes/{mode}` | POST | fastest / safest / balanced |
| `/api/routes/all` | POST | All three modes in one call |
| `/api/safety/roads` | GET | Per-road risk scores |
| `/api/facilities` | GET | Emergency facility list |
| `/api/reports` | GET/POST | Community safety reports |
| `/api/emergency` | GET | Numbers + facilities (no dispatch) |
| `/api/analytics/summary` | GET | Hotspots, risk histogram |

All score-bearing responses include a `disclaimer` field. No response
claims a route is guaranteed safe.

---

## 9. Frontend (`frontend/`)

React 18 + Vite 5 + Leaflet + react-leaflet.

Features:
- Interactive Leaflet map centred on Kurnool (15.825°N, 78.035°E)
- Click-to-set origin and destination
- Route comparison (fastest/safest/balanced as coloured polylines)
- Risk colour overlay on active route (green → red)
- Facility markers colour-coded by type
- Community report submission with map-click placement
- Emergency tab with numbers and facility list
- Analytics tab with hotspot list and risk histogram

Vite dev proxy forwards `/api` → port 8000. Production build output:
`frontend/dist/` (~310 KB JS, ~17 KB CSS).

---

## 10. User Safety Services

Community reporting: `POST /api/reports` accepts observations with
location, type, and optional description. Reports are stored in memory
(or PostGIS when configured). Reports do **not** trigger a graph rebuild
on submission; scores update on the next server restart.

Emergency information: `GET /api/emergency` returns static public
emergency numbers (112, 100, 101, 108) plus all loaded facility locations.
The endpoint explicitly states it does not dispatch emergency services.

---

## 11. City Safety Analytics

`GET /api/analytics/summary` returns:
- Total road and facility counts from loaded data
- Top 10 road segments by risk score (hotspots)
- Risk histogram across 4 buckets (0–0.25, 0.25–0.50, 0.50–0.75, 0.75–1.00)

Analytics are computed from the in-memory loaded data only. With no accident
data, all roads fall in the 0–0.25 bucket — this is correct and documented.

---

## 12. Security Considerations

- User-submitted reports are stored but not verified
- No authentication is implemented in the current prototype
- `.env` contains database credentials — never committed to version control
- No sensitive user information beyond submitted coordinates is stored
- Community report coordinates are self-reported and approximate

---

## 13. Scalability

The architecture supports expansion beyond Kurnool. Changing the
`KURNOOL_BBOX_WGS84` in `sheroute/config.py` and re-running the ETL
would load a different city's road and facility data. The scoring
and routing modules have no hardcoded geographic assumptions.

---

## 14. Design Principle

SheRoute is a **decision-support system**.

```
Data → ETL → Geospatial Features → Safety Intelligence
  → Risk Score → Route Optimisation → User Interface
```

It does not guarantee that a recommended route is completely safe.
