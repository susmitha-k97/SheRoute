# SheRoute Database Design

## 1. Database Technology

- **Database:** PostgreSQL 16
- **Spatial extension:** PostGIS 3.4
- **Docker image:** `postgis/postgis:16-3.4`
- **Schema file:** `database/schema.sql`

All geometries are stored in **EPSG:4326** (WGS84).
Metric distance calculations use **EPSG:32644** (UTM Zone 44N — Kurnool).

The database is optional for development. The backend operates with an
in-memory store (`backend/services/store.py`) using the same data structures.
PostGIS is required for persistent production storage and integration tests.

---

## 2. Core Tables

| Table | Purpose | Geometry |
|---|---|---|
| `roads` | Road network for routing | `geometry(LineString, 4326)` |
| `accidents` | Accident records (DS-03 — not yet populated) | `geometry(Point, 4326)` |
| `facilities` | Emergency and safety facilities | `geometry(Point, 4326)` |
| `safety_features` | Per-road derived safety features | None (FK → roads) |
| `road_scores` | Per-road risk and safety scores | None (FK → roads) |
| `community_reports` | User-submitted safety observations | `geometry(Point, 4326)` |

---

## 3. `roads`

Stores the road segments used by the routing engine.

```sql
CREATE TABLE IF NOT EXISTS roads (
    road_id      TEXT PRIMARY KEY,          -- e.g. 'osm-22838751-0'
    name         TEXT,
    road_type    TEXT,                       -- OSM highway tag
    speed_limit  DOUBLE PRECISION,           -- km/h; fallback by road type
    length_m     DOUBLE PRECISION NOT NULL,  -- projected to UTM 44N
    geometry     geometry(LineString, 4326) NOT NULL,
    source       TEXT,                       -- 'openstreetmap'
    oneway       BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS roads_geom_gix ON roads USING GIST (geometry);
```

**Real data:** 15,374 segments from 5,962 OSM ways (post intersection-splitting).
Road IDs follow the format `osm-{way_id}-{segment_index}`.

---

## 4. `accidents`

Stores validated accident records from legitimate sources.

```sql
CREATE TABLE IF NOT EXISTS accidents (
    accident_id  TEXT PRIMARY KEY,
    date         TEXT,
    severity     DOUBLE PRECISION,
    latitude     DOUBLE PRECISION NOT NULL,
    longitude    DOUBLE PRECISION NOT NULL,
    location     geometry(Point, 4326) NOT NULL,
    source       TEXT
);
CREATE INDEX IF NOT EXISTS accidents_loc_gix ON accidents USING GIST (location);
```

**Current status:** Table defined; **no records loaded** (DS-03 — official Kurnool
accident data not yet acquired). `accident_count` and `severity_score` features
are 0 for all road segments until a legitimate dataset is provided.

---

## 5. `facilities`

Stores safety and emergency-related facilities.

```sql
CREATE TABLE IF NOT EXISTS facilities (
    facility_id   TEXT PRIMARY KEY,          -- e.g. 'osm-2712517224'
    name          TEXT NOT NULL,
    facility_type TEXT NOT NULL,             -- hospital | pharmacy | police | fire_station
    latitude      DOUBLE PRECISION NOT NULL,
    longitude     DOUBLE PRECISION NOT NULL,
    location      geometry(Point, 4326) NOT NULL,
    source        TEXT
);
CREATE INDEX IF NOT EXISTS facilities_loc_gix ON facilities USING GIST (location);
```

**Real data:** 155 OSM facility nodes — 94 hospital, 33 clinic→hospital, 18 doctors→hospital,
9 pharmacy, 1 police, 0 fire station. Source: OpenStreetMap (ODbL).

Note: OSM amenity tags `clinic` and `doctors` are mapped to `facility_type = 'hospital'`
during ETL. The raw OSM tags are preserved in the Overpass cache at
`data/raw/facilities/kurnool_facilities_raw.json`.

---

## 6. `safety_features`

Per-road derived features, computed by `safety_engine/features/__init__.py`.

```sql
CREATE TABLE IF NOT EXISTS safety_features (
    feature_id             TEXT PRIMARY KEY,  -- 'feat-{road_id}'
    road_id                TEXT NOT NULL REFERENCES roads (road_id) ON DELETE CASCADE,
    accident_count         INTEGER NOT NULL DEFAULT 0,
    severity_score         DOUBLE PRECISION,
    facility_proximity     DOUBLE PRECISION,  -- metres; NULL if no facilities loaded
    lighting_indicator     DOUBLE PRECISION,  -- NULL — no dataset available
    community_report_count INTEGER NOT NULL DEFAULT 0,
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS safety_features_road_idx ON safety_features (road_id);
```

`lighting_indicator` is NULL by design when no lighting dataset is available —
not a default zero, which would imply "good lighting."

---

## 7. `road_scores`

Per-road relative risk and safety scores.

```sql
CREATE TABLE IF NOT EXISTS road_scores (
    score_id      TEXT PRIMARY KEY,          -- 'score-{road_id}'
    road_id       TEXT NOT NULL REFERENCES roads (road_id) ON DELETE CASCADE,
    risk_score    DOUBLE PRECISION NOT NULL, -- [0, 1]
    safety_score  DOUBLE PRECISION NOT NULL, -- 1 − risk_score
    model_version TEXT NOT NULL,             -- 'baseline_v1'
    calculated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS road_scores_road_idx ON road_scores (road_id);
```

`model_version = 'baseline_v1'` identifies the explainable weighted-sum model.
Scores represent **relative** risk estimates for decision support — not absolute
safety measurements.

---

## 8. `community_reports`

User-submitted safety observations.

```sql
CREATE TABLE IF NOT EXISTS community_reports (
    report_id    TEXT PRIMARY KEY,            -- 'usr-{uuid12}'
    report_type  TEXT NOT NULL,               -- poor_lighting | harassment_concern | road_hazard | other
    description  TEXT,
    latitude     DOUBLE PRECISION NOT NULL,
    longitude    DOUBLE PRECISION NOT NULL,
    location     geometry(Point, 4326) NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status       TEXT NOT NULL DEFAULT 'open',
    source       TEXT                         -- 'user_submitted'
);
CREATE INDEX IF NOT EXISTS reports_loc_gix ON community_reports USING GIST (location);
```

Reports are stored in memory during development; persisted to PostGIS in
production. Community weight in the risk formula is 0.15.

---

## 9. Spatial Relationships

```
roads (LineString)
  ← point-to-road spatial matching (snap_radius_m = 50 m, UTM 44N) →
accidents (Point)          community_reports (Point)

facilities (Point)
  ← min_facility_distance_m() (UTM 44N projected distance) →
roads (LineString)
```

Spatial matching assigns accident and report counts to their nearest road.
Facility proximity is computed as the minimum Shapely `line.distance(point)`
in UTM 44N metres.

---

## 10. Data Flow

```
Raw Overpass JSON (data/raw/)
        ↓
ETL Extract + Transform + Validate
        ↓
Standardised Internal Dicts
        ↓
In-Memory Store  OR  PostgreSQL + PostGIS
        ↓
Safety Feature Engineering
        ↓
Baseline Risk + Safety Scores (baseline_v1)
        ↓
NetworkX Routing Graph
        ↓
FastAPI Endpoints
```

---

## 11. Data Integrity

- Unique identifiers enforced by PRIMARY KEY constraints
- Valid geographic coordinates enforced during ETL (WGS84 range checks)
- Geometry validity enforced by `validate_geometry()` in `etl/transform/__init__.py`
- Foreign keys with `ON DELETE CASCADE` from `safety_features` and `road_scores` to `roads`
- Source field (`openstreetmap`, `user_submitted`, `synthetic_test`) required on all records

---

## 12. Applying the Schema

```bash
# Start PostGIS
docker compose up -d

# Apply schema
psql $DATABASE_URL -f database/schema.sql

# Load real data
python -m etl.run_etl --osm-roads --osm-facilities --database-url $DATABASE_URL
```

`database/seed.sql` is intentionally empty — synthetic records must not be
seeded into production tables.
