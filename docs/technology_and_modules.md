# SheRoute Technology and Module Design

## 1. Technology Stack

| Layer | Technology | Version / Notes |
|---|---|---|
| Backend language | Python | 3.12 |
| Backend framework | FastAPI | 0.141+ |
| ASGI server | uvicorn | 0.54+ |
| Data processing | Pandas | 3.0+ |
| Geospatial (in-memory) | Shapely + GeoPandas | 2.1 / 1.2 |
| CRS projection | pyproj | 3.8+ |
| Spatial index | scipy KDTree | 1.18+ |
| Routing algorithm | NetworkX DiGraph + Dijkstra | 3.7 |
| Database | PostgreSQL + PostGIS | 16 / 3.4 (Docker) |
| Database access | psycopg (v3) | raw SQL, no ORM |
| Frontend framework | React | 18 |
| Build tool | Vite | 5 |
| Map library | Leaflet + react-leaflet | 1.9 / 4.2 |
| Testing | pytest | 9.1 |
| Version control | Git | 2.52 |

**Technology decisions:**
- SQLAlchemy/GeoAlchemy2 were removed — raw psycopg is simpler and sufficient.
- scipy KDTree replaced an O(N) linear scan for nearest-node lookup.
- No ML framework — deferred until labeled data and evaluation procedure exist.

---

## 2. Module Design

### Module 1: Data Collection (`etl/extract/`)

Implemented. Collects road network and facility data from OpenStreetMap
via the Overpass API. Also supports GeoJSON, CSV, and Shapefile/GeoPackage
inputs for future datasets.

Key files:
- `etl/extract/__init__.py` — GeoJSON, CSV, vector extractors
- `etl/extract/osm.py` — Overpass API extractor with User-Agent, `data=` form body, and intersection-splitting

Input: Overpass API response or local files
Output: List of dicts with Shapely geometries

### Module 2: ETL and Geospatial Processing (`etl/transform/`, `etl/load/`)

Implemented. Validates, standardises, and loads datasets.

Key files:
- `etl/transform/__init__.py` — standardize_roads/accidents/facilities/reports
- `etl/load/postgis.py` — upsert loaders for all 6 PostGIS tables
- `etl/run_etl.py` — CLI with `--dry-run`, `--osm-roads`, `--osm-facilities`, synthetic guard

Input: Raw extracted records
Output: Validated internal dicts (for in-memory store) or PostGIS rows

### Module 3: Geospatial Database (`database/`)

Schema implemented in `database/schema.sql`. In-memory operation available
via `backend/services/store.py` without requiring a running database.

6 tables: `roads`, `accidents`, `facilities`, `community_reports`,
`safety_features`, `road_scores` — all with GiST spatial indices.

### Module 4: Safety Intelligence (`safety_engine/`)

Fully implemented (`baseline_v1`).

Key files:
- `safety_engine/features/__init__.py` — `build_safety_features()`, `match_points_to_roads()`, `min_facility_distance_m()`
- `safety_engine/scoring/__init__.py` — `score_roads()` with min-max normalisation and weighted sum

Current feature availability:
- `accident_count`, `severity_score` — 0 (DS-03 not acquired)
- `facility_proximity` — active (155 OSM facilities)
- `lighting_indicator` — NULL (no dataset)
- `community_report_count` — active (accumulates at runtime)

### Module 5: Routing Engine (`routing/`)

Fully implemented. Uses NetworkX Dijkstra on a directed graph built from
the road network.

Key files:
- `routing/graph.py` — `build_graph()`, `nearest_node()` (KDTree)
- `routing/engine.py` — `shortest_path_route()`, weight functions, aggregation
- `routing/fastest.py`, `safest.py`, `balanced.py` — one-line delegates

Graph stats (real Kurnool data): 10,931 nodes · 29,379 directed edges

### Module 6: Backend API (`backend/`)

Fully implemented. 9 endpoints covering routes, safety scores, facilities,
reports, emergency information, and analytics.

Key files:
- `backend/main.py` — FastAPI app with lifespan; `store.load_real()` on startup
- `backend/services/store.py` — `DataStore` with `load_real()`, `load_synthetic()`, `add_report()`
- `backend/api/` — one file per endpoint group

### Module 7: Frontend / Map Interface (`frontend/`)

Fully implemented. React 18 + Vite 5 + Leaflet.

Key file: `frontend/src/App.jsx` — single-component app with:
- Map-click origin/destination setting
- Route comparison (3 modes, coloured polylines)
- Risk colour overlay (green → red per segment)
- Facility markers (colour by type)
- Reports form with map-click placement
- Emergency tab with numbers and facilities
- Analytics tab with risk histogram

Build output: `frontend/dist/` (~310 KB JS, 9 s build time)

### Module 8: User Safety Services

Implemented across `backend/api/reports.py` and `backend/api/emergency.py`.

Community reports: stored in memory (or PostGIS when configured). Report
POST does not trigger a graph rebuild — scores update on next server restart.

Emergency info: static public numbers (112/100/101/108) + loaded facilities.
Explicit disclaimer: does not dispatch services.

### Module 9: City Safety Analytics

Implemented in `backend/api/analytics.py`.

Returns road count, accident count (currently 0), facility count, top-10
hotspots by risk score, and a 4-bucket risk histogram. All values are from
loaded processed records — no fabricated statistics.

---

## 3. Module Interaction

```
Data Collection (etl/extract/)
        ↓
ETL & Geospatial Processing (etl/transform/ + etl/load/)
        ↓
Geospatial Database (database/) ←→ In-Memory Store (backend/services/store.py)
        ↓
Safety Intelligence (safety_engine/)
        ↓
Routing Engine (routing/)
        ↓
Backend API (backend/)
        ↓
Frontend / Map Interface (frontend/)
```

User Safety Services and City Safety Analytics interact with the Backend API
and the in-memory/database store.

---

## 4. Core MVP Flow (implemented)

```
User enters source and destination (React frontend)
        ↓
POST /api/routes/all (FastAPI)
        ↓
nearest_node() snaps coordinates to graph (KDTree)
        ↓
nx.shortest_path() with fastest/safest/balanced weight functions
        ↓
Length-weighted risk aggregation across segments
        ↓
Response with mode, geometry, travel_time_s, risk_score, explanation, disclaimer
        ↓
React renders route polylines on Leaflet map
```

---

## 5. Technology Selection Rationale

**Python** — Uniform language for data processing, geospatial operations, routing,
and backend. All major libraries (GeoPandas, NetworkX, Shapely, FastAPI) are mature.

**FastAPI** — Async-capable REST framework with automatic OpenAPI docs,
Pydantic validation, and a lightweight footprint.

**NetworkX** — Provides Dijkstra shortest-path with pluggable weight functions,
allowing the same graph to serve all three routing modes without duplication.

**scipy KDTree** — O(log N) nearest-node lookup. At 10,931 nodes the previous
O(N) scan was acceptable but KDTree provides correctness guarantees at scale.

**React + Vite** — React 18 for component-based UI; Vite 5 for fast dev server
and optimised production build. react-leaflet provides a declarative wrapper
around Leaflet's imperative map API.

**PostgreSQL + PostGIS** — Industry-standard spatial database with GiST indices
for spatial queries. Accessed via raw psycopg to minimise dependencies.

**No ML framework** — The baseline_v1 scoring model is a transparent weighted sum.
No ML framework is needed until labeled data and an evaluation procedure exist.
