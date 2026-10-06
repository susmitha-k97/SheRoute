# SheRoute Dataset Inventory

Records every dataset used by the SheRoute Kurnool pilot.
Update this file whenever a new dataset is acquired or replaced.

---

## DS-01: Kurnool Urban Road Network

| Field | Value |
|---|---|
| Dataset name | Kurnool Urban Road Network |
| Source organisation | OpenStreetMap contributors |
| Source URL | https://www.openstreetmap.org |
| Access method | Overpass API — `etl/extract/osm.py:extract_osm_roads()` |
| Query | `way["highway"~"..."]` within bbox 77.95–78.15°E, 15.75–15.90°N |
| Date acquired | 2026-09-29 |
| Raw file | `data/raw/roads/kurnool_roads_raw.json` |
| Raw file size | 3,382 KB |
| Format | Overpass JSON (converted to internal road rows by ETL) |
| Geographic coverage | Kurnool Urban Area, Andhra Pradesh, India |
| Records | 5,962 OSM road ways → **15,374 road segments** after intersection splitting; 25,755 OSM nodes |
| Road type breakdown | residential 4885 · tertiary 273 · unclassified 225 · service 190 · trunk 141 · primary 85 · secondary 71 · trunk_link 46 · living_street 21 · primary_link 14 · tertiary_link 6 · secondary_link 5 (counts refer to OSM ways; each way may produce multiple segments) |
| road_id format | `osm-{way_id}-{segment_index}` (e.g. `osm-22838751-0`) |
| License | Open Database License (ODbL) 1.0 |
| Attribution required | © OpenStreetMap contributors |
| Internal source label | `openstreetmap` |
| Known limitations | Speed limits sparse; `maxspeed` tag absent for most roads — speed falls back to `DEFAULT_SPEED_KMH_BY_TYPE` in `sheroute/config.py`. OSM coverage may be incomplete for minor residential lanes. Backend startup takes ~75 seconds when loading real data due to spatial matching (15,374 roads × 155 facilities). |

---

## DS-02: Kurnool Safety Facilities

| Field | Value |
|---|---|
| Dataset name | Kurnool Safety-Relevant Facilities |
| Source organisation | OpenStreetMap contributors |
| Source URL | https://www.openstreetmap.org |
| Access method | Overpass API — `etl/extract/osm.py:extract_osm_facilities()` |
| Query | `node["amenity"~"hospital\|clinic\|doctors\|pharmacy\|police\|fire_station"]` within bbox |
| Date acquired | 2026-09-29 |
| Raw file | `data/raw/facilities/kurnool_facilities_raw.json` |
| Raw file size | 50 KB |
| Format | Overpass JSON (converted to internal facility rows by ETL) |
| Geographic coverage | Kurnool Urban Area, Andhra Pradesh, India |
| Records | 155 facility nodes |
| Facility type breakdown | hospital 94 · clinic 33 · doctors 18 · pharmacy 9 · police 1 · fire_station 0 |
| License | Open Database License (ODbL) 1.0 |
| Attribution required | © OpenStreetMap contributors |
| Internal source label | `openstreetmap` |
| Known limitations | Only 1 police station and 0 fire stations found in the bbox. OSM coverage of emergency services in Kurnool appears incomplete. These gaps reduce the quality of the `infrastructure` safety feature for affected road segments. Fire station coverage is a documented limitation. |

---

## DS-03: Accident Data

| Field | Value |
|---|---|
| Dataset name | Kurnool Road Accidents |
| Status | **NOT ACQUIRED** |
| Reason | Official government accident records for Kurnool district were not obtainable from a publicly documented source at the time of development. |
| Consequence | `accident_count` and `severity_score` safety features are 0 for all road segments. The safety score is driven entirely by `facility_proximity` and `community_report_count`. |
| Decision reference | `docs/data_acquisition.md` section 16 |
| Action required | If official AP road accident data becomes available, place in `data/raw/accidents/` and document here before loading. |

---

## DS-04: Community Safety Reports

| Field | Value |
|---|---|
| Dataset name | User-submitted community safety observations |
| Source | SheRoute application (user submission via POST /api/reports) |
| Storage | In-memory during development; PostGIS `community_reports` table in production |
| Format | Internal record dict (report_id, report_type, description, latitude, longitude) |
| Status | Live (submitted reports accumulate during a session) |
| Internal source label | `user_submitted` |
| Known limitations | Reports are not verified. They are used as a soft signal in the community risk feature weight (w=0.15 by default). |

---

## Notes on synthetic test fixtures

The files under `data/fixtures/synthetic/` are **not real datasets**.
They exist only for unit tests and the local demo.
Every synthetic record carries `source = synthetic_test`.
They must not be added to this inventory or loaded into PostGIS as real data.

---

## Acquisition summary

| ID | Dataset | Status | Records |
|---|---|---|---|
| DS-01 | Road network | ✅ Acquired | 5,962 road segments |
| DS-02 | Safety facilities | ✅ Acquired | 155 nodes |
| DS-03 | Accident data | ❌ Not acquired | — |
| DS-04 | Community reports | ✅ Live (user-submitted) | Accumulates at runtime |
