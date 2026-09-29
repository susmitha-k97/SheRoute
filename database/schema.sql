-- SheRoute PostGIS schema (Kurnool pilot, expandable by adding rows).
-- Geometries stored in EPSG:4326.

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS roads (
    road_id TEXT PRIMARY KEY,
    name TEXT,
    road_type TEXT,
    speed_limit DOUBLE PRECISION,
    length_m DOUBLE PRECISION NOT NULL,
    geometry geometry(LineString, 4326) NOT NULL,
    source TEXT,
    oneway BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS accidents (
    accident_id TEXT PRIMARY KEY,
    date TEXT,
    severity DOUBLE PRECISION,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    location geometry(Point, 4326) NOT NULL,
    source TEXT
);

CREATE TABLE IF NOT EXISTS facilities (
    facility_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    facility_type TEXT NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    location geometry(Point, 4326) NOT NULL,
    source TEXT
);

CREATE TABLE IF NOT EXISTS community_reports (
    report_id TEXT PRIMARY KEY,
    report_type TEXT NOT NULL,
    description TEXT,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    location geometry(Point, 4326) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status TEXT NOT NULL DEFAULT 'open',
    source TEXT
);

CREATE TABLE IF NOT EXISTS safety_features (
    feature_id TEXT PRIMARY KEY,
    road_id TEXT NOT NULL REFERENCES roads (road_id) ON DELETE CASCADE,
    accident_count INTEGER NOT NULL DEFAULT 0,
    severity_score DOUBLE PRECISION,
    facility_proximity DOUBLE PRECISION,
    lighting_indicator DOUBLE PRECISION,
    community_report_count INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS road_scores (
    score_id TEXT PRIMARY KEY,
    road_id TEXT NOT NULL REFERENCES roads (road_id) ON DELETE CASCADE,
    risk_score DOUBLE PRECISION NOT NULL,
    safety_score DOUBLE PRECISION NOT NULL,
    model_version TEXT NOT NULL,
    calculated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS roads_geom_gix ON roads USING GIST (geometry);
CREATE INDEX IF NOT EXISTS accidents_loc_gix ON accidents USING GIST (location);
CREATE INDEX IF NOT EXISTS facilities_loc_gix ON facilities USING GIST (location);
CREATE INDEX IF NOT EXISTS reports_loc_gix ON community_reports USING GIST (location);
CREATE INDEX IF NOT EXISTS safety_features_road_idx ON safety_features (road_id);
CREATE INDEX IF NOT EXISTS road_scores_road_idx ON road_scores (road_id);
