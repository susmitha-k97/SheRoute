"""SheRoute ETL runner.

Runs the full Extract → Standardize → Validate → Feature-build →
Score → Load pipeline for one or more dataset types.

Usage examples
--------------
# Dry-run: validate a roads file without touching the database
python -m etl.run_etl --roads data/raw/roads/kurnool_roads_raw.json --dry-run

# Load roads + facilities from files
python -m etl.run_etl \\
    --roads    data/raw/roads/kurnool_roads.geojson \\
    --facilities data/raw/facilities/kurnool_facilities.geojson

# Download road network from Overpass then load (requires DATABASE_URL)
python -m etl.run_etl --osm-roads --database-url postgresql://sheroute:sheroute@localhost/sheroute

# Full pipeline from files (reads DATABASE_URL from .env if not supplied)
python -m etl.run_etl \\
    --roads     data/raw/roads/kurnool_roads.geojson \\
    --accidents data/raw/accidents/kurnool_accidents.csv \\
    --facilities data/raw/facilities/kurnool_facilities.geojson \\
    --reports   data/raw/community_reports/reports.csv

Notes
-----
- Accidents are optional (see docs/data_acquisition.md section 16).
  If --accidents is omitted, accident_count and severity_score will be 0
  for all road segments.
- --dry-run validates and reports statistics without writing to the DB.
- All records loaded from official sources must have their metadata
  documented in docs/dataset_inventory.md before loading.
- Synthetic test data lives in data/fixtures/synthetic/ and must NOT
  be passed to this script as if it were official data.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Make sure the project root is on sys.path when run as a script.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from etl.common.errors import ETLError, ExtractError, ValidationError
from etl.extract import extract_csv, extract_geojson, extract_vector
from etl.extract.osm import (
    extract_osm_facilities,
    extract_osm_roads,
    load_osm_facilities_from_cache,
    load_osm_roads_from_cache,
)
from etl.load.postgis import (
    load_accidents,
    load_facilities,
    load_features,
    load_reports,
    load_roads,
    load_scores,
)
from etl.transform import (
    standardize_accidents,
    standardize_facilities,
    standardize_reports,
    standardize_roads,
)
from safety_engine.features import build_safety_features
from safety_engine.scoring import score_roads
from sheroute.config import SYNTHETIC_SOURCE, get_settings
from sheroute.logutil import configure_logging, get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Internal pipeline steps
# ---------------------------------------------------------------------------

def _step_extract_roads(args: argparse.Namespace) -> list[dict]:
    if args.osm_roads:
        root = Path(__file__).resolve().parent.parent
        cache = root / "data" / "raw" / "roads" / "kurnool_roads_raw.json"
        if cache.exists():
            logger.info("Using cached Overpass roads file: %s", cache)
            return load_osm_roads_from_cache(cache)
        logger.info("Downloading road network from Overpass API …")
        return extract_osm_roads()
    if args.roads:
        logger.info("Extracting roads from %s …", args.roads)
        return extract_vector(args.roads)
    return []


def _step_extract_accidents(args: argparse.Namespace) -> list[dict]:
    if args.accidents:
        logger.info("Extracting accidents from %s …", args.accidents)
        return extract_vector(args.accidents)
    logger.info(
        "No --accidents path provided. "
        "accident_count and severity_score will be 0 for all segments. "
        "See docs/data_acquisition.md section 16."
    )
    return []


def _step_extract_facilities(args: argparse.Namespace) -> list[dict]:
    if args.osm_facilities:
        root = Path(__file__).resolve().parent.parent
        cache = root / "data" / "raw" / "facilities" / "kurnool_facilities_raw.json"
        if cache.exists():
            logger.info("Using cached Overpass facilities file: %s", cache)
            return load_osm_facilities_from_cache(cache)
        logger.info("Downloading facilities from Overpass API …")
        return extract_osm_facilities()
    if args.facilities:
        logger.info("Extracting facilities from %s …", args.facilities)
        return extract_vector(args.facilities)
    return []


def _step_extract_reports(args: argparse.Namespace) -> list[dict]:
    if args.reports:
        logger.info("Extracting community reports from %s …", args.reports)
        return extract_csv(args.reports)
    return []


def _step_standardize(
    raw_roads: list[dict],
    raw_accidents: list[dict],
    raw_facilities: list[dict],
    raw_reports: list[dict],
) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    logger.info("Standardizing and validating …")
    roads = standardize_roads(raw_roads) if raw_roads else []
    accidents = standardize_accidents(raw_accidents) if raw_accidents else []
    facilities = standardize_facilities(raw_facilities) if raw_facilities else []
    reports = standardize_reports(raw_reports) if raw_reports else []
    return roads, accidents, facilities, reports


def _step_check_synthetic(datasets: dict[str, list[dict]]) -> None:
    """Warn loudly if any record has source='synthetic_test'.

    This guards against accidentally running the ETL on test fixtures
    as if they were real data.
    """
    for label, records in datasets.items():
        flagged = [r for r in records if r.get("source") == SYNTHETIC_SOURCE]
        if flagged:
            logger.warning(
                "WARN: %d %s record(s) have source='%s'. "
                "These are test fixtures, not official data. "
                "Remove them from the load or re-label the source.",
                len(flagged),
                label,
                SYNTHETIC_SOURCE,
            )


def _step_build_features_and_scores(
    roads: list[dict],
    accidents: list[dict],
    facilities: list[dict],
    reports: list[dict],
) -> tuple[list[dict], list[dict]]:
    if not roads:
        logger.info("No roads to score — skipping feature build.")
        return [], []
    logger.info("Building safety features …")
    features = build_safety_features(roads, accidents, facilities, reports)
    logger.info("Scoring road segments …")
    scores = score_roads(features)
    return features, scores


def _step_load(
    database_url: str,
    roads: list[dict],
    accidents: list[dict],
    facilities: list[dict],
    reports: list[dict],
    features: list[dict],
    scores: list[dict],
) -> dict[str, int]:
    counts: dict[str, int] = {}
    if roads:
        counts["roads"] = load_roads(database_url, roads)
    if accidents:
        counts["accidents"] = load_accidents(database_url, accidents)
    if facilities:
        counts["facilities"] = load_facilities(database_url, facilities)
    if reports:
        counts["reports"] = load_reports(database_url, reports)
    if features:
        counts["features"] = load_features(database_url, features)
    if scores:
        counts["scores"] = load_scores(database_url, scores)
    return counts


def _print_summary(
    roads: list[dict],
    accidents: list[dict],
    facilities: list[dict],
    reports: list[dict],
    features: list[dict],
    scores: list[dict],
    dry_run: bool,
    load_counts: dict[str, int] | None,
) -> None:
    print()
    print("=" * 60)
    print("SheRoute ETL summary")
    print("=" * 60)
    print(f"  Roads standardized   : {len(roads)}")
    print(f"  Accidents            : {len(accidents)}")
    print(f"  Facilities           : {len(facilities)}")
    print(f"  Community reports    : {len(reports)}")
    print(f"  Safety features built: {len(features)}")
    print(f"  Road scores computed : {len(scores)}")
    if dry_run:
        print()
        print("  DRY-RUN — no data written to the database.")
    elif load_counts:
        print()
        print("  Records loaded into PostGIS:")
        for table, count in load_counts.items():
            print(f"    {table:<16}: {count}")
    print("=" * 60)
    print()
    if not dry_run and scores:
        print(
            "IMPORTANT: These scores are relative risk estimates (baseline_v1).\n"
            "They are not validated against real-world outcomes.\n"
            "Document any newly loaded datasets in docs/dataset_inventory.md."
        )
        print()


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m etl.run_etl",
        description=(
            "SheRoute ETL runner — extract, validate, score, and load "
            "road-network and safety data into PostGIS."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    src = parser.add_argument_group("data sources (at least one required)")
    src.add_argument(
        "--roads",
        metavar="PATH",
        help="Path to a roads file (.geojson, .json, .shp, .gpkg).",
    )
    src.add_argument(
        "--osm-roads",
        action="store_true",
        help=(
            "Download roads for the Kurnool bbox directly from the "
            "Overpass API and save to data/raw/roads/kurnool_roads_raw.json."
        ),
    )
    src.add_argument(
        "--osm-facilities",
        action="store_true",
        help=(
            "Download hospitals, police stations, pharmacies and fire stations "
            "for the Kurnool bbox from Overpass API."
        ),
    )
    src.add_argument(
        "--accidents",
        metavar="PATH",
        help="Path to an accidents file (.geojson, .csv). Optional.",
    )
    src.add_argument(
        "--facilities",
        metavar="PATH",
        help="Path to a facilities file (.geojson, .csv).",
    )
    src.add_argument(
        "--reports",
        metavar="PATH",
        help="Path to a community reports CSV file.",
    )
    opt = parser.add_argument_group("options")
    opt.add_argument(
        "--database-url",
        metavar="URL",
        help=(
            "PostgreSQL connection URL. "
            "Defaults to DATABASE_URL from .env / environment."
        ),
    )
    opt.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Validate and score without writing to the database. "
            "Useful for checking a new dataset before loading it."
        ),
    )
    opt.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: INFO).",
    )
    return parser


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def run(args: argparse.Namespace) -> int:
    """Execute the ETL pipeline. Returns 0 on success, 1 on error."""
    configure_logging(args.log_level)

    # Resolve database URL
    db_url = args.database_url or get_settings().database_url
    if not args.dry_run and not db_url:
        logger.error(
            "No database URL found. "
            "Set DATABASE_URL in .env or pass --database-url. "
            "Use --dry-run to validate without a database."
        )
        return 1

    # Require at least one data source
    has_source = any([args.roads, args.osm_roads, args.accidents, args.facilities, args.osm_facilities, args.reports])
    if not has_source:
        logger.error(
            "No data source specified. "
            "Provide at least one of: --roads, --osm-roads, --accidents, "
            "--facilities, --reports."
        )
        return 1

    try:
        # --- Extract ---
        raw_roads = _step_extract_roads(args)
        raw_accidents = _step_extract_accidents(args)
        raw_facilities = _step_extract_facilities(args)
        raw_reports = _step_extract_reports(args)

        # --- Standardize & validate ---
        roads, accidents, facilities, reports = _step_standardize(
            raw_roads, raw_accidents, raw_facilities, raw_reports
        )

        # --- Synthetic data guard ---
        _step_check_synthetic(
            {"roads": roads, "accidents": accidents,
             "facilities": facilities, "reports": reports}
        )

        # --- Feature build & scoring ---
        features, scores = _step_build_features_and_scores(
            roads, accidents, facilities, reports
        )

        # --- Load ---
        load_counts = None
        if not args.dry_run:
            logger.info("Loading into PostGIS …")
            load_counts = _step_load(
                db_url, roads, accidents, facilities, reports, features, scores
            )

        # --- Summary ---
        _print_summary(
            roads, accidents, facilities, reports, features, scores,
            args.dry_run, load_counts,
        )

    except (ExtractError, ValidationError) as exc:
        logger.error("ETL failed during extract/validate: %s", exc)
        return 1
    except ETLError as exc:
        logger.error("ETL error: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected error: %s", exc)
        return 1

    return 0


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    sys.exit(run(args))


if __name__ == "__main__":
    main()
