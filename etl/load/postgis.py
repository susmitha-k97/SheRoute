"""Optional PostGIS loaders. Unit tests do not require a live database."""

from __future__ import annotations

from typing import Any

from shapely import wkb

from sheroute.logutil import get_logger

logger = get_logger(__name__)


def _connect(database_url: str):
    import psycopg

    return psycopg.connect(database_url)


def load_roads(database_url: str, roads: list[dict[str, Any]]) -> int:
    sql = """
        INSERT INTO roads (road_id, name, road_type, speed_limit, length_m, geometry, source, oneway)
        VALUES (%s, %s, %s, %s, %s, ST_SetSRID(ST_GeomFromWKB(%s), 4326), %s, %s)
        ON CONFLICT (road_id) DO UPDATE SET
            name = EXCLUDED.name,
            road_type = EXCLUDED.road_type,
            speed_limit = EXCLUDED.speed_limit,
            length_m = EXCLUDED.length_m,
            geometry = EXCLUDED.geometry,
            source = EXCLUDED.source,
            oneway = EXCLUDED.oneway
    """
    with _connect(database_url) as conn:
        with conn.cursor() as cur:
            for road in roads:
                cur.execute(
                    sql,
                    (
                        road["road_id"],
                        road.get("name"),
                        road.get("road_type"),
                        road.get("speed_limit"),
                        road["length_m"],
                        wkb.dumps(road["geometry"]),
                        road.get("source"),
                        road.get("oneway", False),
                    ),
                )
        conn.commit()
    logger.info("Loaded %s roads into PostGIS", len(roads))
    return len(roads)


def load_accidents(database_url: str, accidents: list[dict[str, Any]]) -> int:
    sql = """
        INSERT INTO accidents (accident_id, date, severity, latitude, longitude, location, source)
        VALUES (%s, %s, %s, %s, %s, ST_SetSRID(ST_GeomFromWKB(%s), 4326), %s)
        ON CONFLICT (accident_id) DO UPDATE SET
            date = EXCLUDED.date,
            severity = EXCLUDED.severity,
            latitude = EXCLUDED.latitude,
            longitude = EXCLUDED.longitude,
            location = EXCLUDED.location,
            source = EXCLUDED.source
    """
    with _connect(database_url) as conn:
        with conn.cursor() as cur:
            for rec in accidents:
                cur.execute(
                    sql,
                    (
                        rec["accident_id"],
                        rec.get("date"),
                        rec.get("severity"),
                        rec["latitude"],
                        rec["longitude"],
                        wkb.dumps(rec["location"]),
                        rec.get("source"),
                    ),
                )
        conn.commit()
    logger.info("Loaded %s accidents into PostGIS", len(accidents))
    return len(accidents)


def load_facilities(database_url: str, facilities: list[dict[str, Any]]) -> int:
    sql = """
        INSERT INTO facilities (facility_id, name, facility_type, latitude, longitude, location, source)
        VALUES (%s, %s, %s, %s, %s, ST_SetSRID(ST_GeomFromWKB(%s), 4326), %s)
        ON CONFLICT (facility_id) DO UPDATE SET
            name = EXCLUDED.name,
            facility_type = EXCLUDED.facility_type,
            latitude = EXCLUDED.latitude,
            longitude = EXCLUDED.longitude,
            location = EXCLUDED.location,
            source = EXCLUDED.source
    """
    with _connect(database_url) as conn:
        with conn.cursor() as cur:
            for rec in facilities:
                cur.execute(
                    sql,
                    (
                        rec["facility_id"],
                        rec["name"],
                        rec["facility_type"],
                        rec["latitude"],
                        rec["longitude"],
                        wkb.dumps(rec["location"]),
                        rec.get("source"),
                    ),
                )
        conn.commit()
    logger.info("Loaded %s facilities into PostGIS", len(facilities))
    return len(facilities)


def load_reports(database_url: str, reports: list[dict[str, Any]]) -> int:
    """Upsert community reports into the community_reports table."""
    sql = """
        INSERT INTO community_reports
            (report_id, report_type, description, latitude, longitude, location, status, source)
        VALUES (%s, %s, %s, %s, %s, ST_SetSRID(ST_GeomFromWKB(%s), 4326), %s, %s)
        ON CONFLICT (report_id) DO UPDATE SET
            report_type = EXCLUDED.report_type,
            description = EXCLUDED.description,
            latitude    = EXCLUDED.latitude,
            longitude   = EXCLUDED.longitude,
            location    = EXCLUDED.location,
            status      = EXCLUDED.status,
            source      = EXCLUDED.source
    """
    with _connect(database_url) as conn:
        with conn.cursor() as cur:
            for rec in reports:
                cur.execute(
                    sql,
                    (
                        rec["report_id"],
                        rec["report_type"],
                        rec.get("description"),
                        rec["latitude"],
                        rec["longitude"],
                        wkb.dumps(rec["location"]),
                        rec.get("status", "open"),
                        rec.get("source"),
                    ),
                )
        conn.commit()
    logger.info("Loaded %s community reports into PostGIS", len(reports))
    return len(reports)


def load_features(database_url: str, features: list[dict[str, Any]]) -> int:
    """Upsert road-level safety features into the safety_features table.

    lighting_indicator is stored as-is (NULL when data is unavailable —
    this is intentional; see docs/safety_and_routing_design.md).
    """
    sql = """
        INSERT INTO safety_features
            (feature_id, road_id, accident_count, severity_score,
             facility_proximity, lighting_indicator, community_report_count)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (feature_id) DO UPDATE SET
            road_id               = EXCLUDED.road_id,
            accident_count        = EXCLUDED.accident_count,
            severity_score        = EXCLUDED.severity_score,
            facility_proximity    = EXCLUDED.facility_proximity,
            lighting_indicator    = EXCLUDED.lighting_indicator,
            community_report_count = EXCLUDED.community_report_count,
            updated_at            = NOW()
    """
    with _connect(database_url) as conn:
        with conn.cursor() as cur:
            for feat in features:
                cur.execute(
                    sql,
                    (
                        feat["feature_id"],
                        feat["road_id"],
                        int(feat.get("accident_count", 0)),
                        feat.get("severity_score"),
                        feat.get("facility_proximity"),   # NULL when no facilities matched
                        feat.get("lighting_indicator"),   # NULL when data unavailable
                        int(feat.get("community_report_count", 0)),
                    ),
                )
        conn.commit()
    logger.info("Loaded %s safety features into PostGIS", len(features))
    return len(features)


def load_scores(database_url: str, scores: list[dict[str, Any]]) -> int:
    """Upsert road-level risk/safety scores into the road_scores table.

    Scores are relative estimates (baseline_v1). No accuracy is claimed.
    """
    sql = """
        INSERT INTO road_scores
            (score_id, road_id, risk_score, safety_score, model_version)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (score_id) DO UPDATE SET
            road_id       = EXCLUDED.road_id,
            risk_score    = EXCLUDED.risk_score,
            safety_score  = EXCLUDED.safety_score,
            model_version = EXCLUDED.model_version,
            calculated_at = NOW()
    """
    with _connect(database_url) as conn:
        with conn.cursor() as cur:
            for score in scores:
                cur.execute(
                    sql,
                    (
                        score["score_id"],
                        score["road_id"],
                        float(score["risk_score"]),
                        float(score["safety_score"]),
                        score["model_version"],
                    ),
                )
        conn.commit()
    logger.info("Loaded %s road scores into PostGIS", len(scores))
    return len(scores)
