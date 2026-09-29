# SheRoute Data Acquisition Plan

## 1. Objective

The objective of the data acquisition phase is to identify, collect,
and document legitimate datasets required for the SheRoute pilot
implementation.

The initial pilot area is Kurnool Urban Area.

---

## 2. Required Data Categories

The project will initially investigate the following categories:

1. Road Network Data
2. Road Accident Data
3. Emergency Facility Data
4. Safety Infrastructure Data
5. Community Safety Data

---

## 3. Road Network Data

### Purpose

Road-network data is required to construct the road graph used by the
routing engine.

### Required Information

Potential attributes include:

- Road geometry
- Road name
- Road type
- Road length
- Speed-related information where available
- Road connectivity

### Candidate Source

OpenStreetMap-based road-network data will be investigated for the
pilot area.

---

## 4. Road Accident Data

### Purpose

Accident data will be used to derive accident-related safety
features for road segments.

### Required Information

Potential attributes include:

- Accident date
- Accident location
- Accident severity
- Accident count
- Other available accident characteristics

### Candidate Source

Official government road-accident records will be investigated.

Only records from legitimate sources will be used.

---

## 5. Emergency Facility Data

### Purpose

Emergency facilities can be used as safety-related spatial features.

Potential facilities include:

- Police stations
- Hospitals
- Emergency facilities

### Required Information

Potential attributes include:

- Facility name
- Facility type
- Location
- Source

Official GIS services and other legitimate geospatial sources will
be investigated.

---

## 6. Safety Infrastructure Data

Potential safety-related infrastructure includes:

- Traffic signals
- Surveillance locations
- Accident-prone locations
- Road infrastructure
- Lighting-related information where available

The actual features used in the implementation will depend on the
availability, quality, and geographic coverage of the data.

---

## 7. Community Safety Data

Community reports may be generated through the SheRoute application
after the reporting module is implemented.

User-submitted reports will be treated separately from official
historical datasets.

---

## 8. Data Source Evaluation

Each candidate dataset will be evaluated using:

| Criterion | Description |
|---|---|
| Geographic Coverage | Whether the dataset covers the pilot area |
| Data Relevance | Whether it supports a SheRoute requirement |
| Data Quality | Completeness and consistency |
| Geographic Accuracy | Reliability of spatial information |
| Accessibility | Ease of obtaining and processing the data |
| Documentation | Availability of source information |
| Update Frequency | Availability of recent data where applicable |
| License/Usage | Whether the data can be used for the project |

---

## 9. Data Authenticity Principle

SheRoute will not present fabricated or synthetic records as real-world
safety data.

If synthetic data is used for testing an algorithm or interface, it
will be explicitly identified as synthetic test data.

---

## 10. Data Acquisition Workflow

Source Identification
        ↓
Source Verification
        ↓
Data Download / Access
        ↓
Raw Data Storage
        ↓
Metadata Documentation
        ↓
Data Quality Assessment
        ↓
ETL Pipeline

---

## 11. Raw Data Preservation

Original datasets will be preserved without modification in the
appropriate raw-data directory.

Processed versions will be stored separately.

Suggested structure:

data/
├── raw/
├── processed/
└── external/

---

## 12. Dataset Metadata

For every acquired dataset, the following information should be
recorded:

- Dataset name
- Source organization
- Source URL or access method
- Date acquired
- Geographic coverage
- File format
- Important attributes
- License or usage information
- Known limitations

---

## 13. Expected Output

At the end of the data acquisition phase, SheRoute should have:

- A documented road-network source
- A documented accident-data source
- Available emergency/safety facility data
- Identified additional safety-data sources
- A dataset inventory
- Raw data stored separately from processed data

---

## 14. Data Availability Constraint

Not every planned safety feature is guaranteed to be available for
the Kurnool pilot area.

Features will only be included in the implemented safety model when
sufficient legitimate data is available.

Unavailable features will be documented as limitations rather than
replaced with fabricated real-world values.


---

## 15. Road Network Acquisition Approach (D-01 decision)

The road network for the Kurnool pilot will be obtained from
OpenStreetMap via the Overpass API.

The extractor is implemented in `etl/extract/osm.py`.

No additional Python package is required — only stdlib `urllib` and
the already-required Shapely library.

The raw Overpass response is saved to `data/raw/roads/kurnool_roads_raw.json`
for audit and re-use.

OSM data is © OpenStreetMap contributors, licensed under the Open
Database License (ODbL). The source must be acknowledged in the
dataset inventory.

---

## 16. Accident Data Limitation (D-04 decision)

Official road accident records for Kurnool Urban Area from a
government source have not been confirmed as publicly obtainable
at this stage.

**Decision:** The system will proceed without a real accident dataset
until a legitimate source is identified and documented.

Consequences:

- The `accident_count` and `severity_score` safety features will be
  zero for all road segments until real accident data is loaded.
- The safety score will be driven by `facility_proximity` and
  `community_report_count` only.
- This limitation is documented here and in the dataset inventory.
- No synthetic accident records will be presented as real Kurnool data.

If official data becomes available during the project period, it
should be placed in `data/raw/accidents/` with its source, date,
and license documented in `docs/dataset_inventory.md`.

---

## 17. Technology Decisions (D-02, D-03)

### D-02: Database access layer

Raw `psycopg` (psycopg3) is used directly for PostGIS loaders.

SQLAlchemy and GeoAlchemy2 have been removed from `requirements.txt`
as they were unused. Raw SQL with parameterised queries is simpler,
easier to inspect, and sufficient for the current scope.

### D-03: Spatial index for nearest-node lookup

`scipy.spatial.KDTree` is used in `routing/graph.py` to replace the
previous O(n) linear node scan.

The KD-tree builds in O(n log n) and queries in O(log n), making it
suitable for a real OSM graph with thousands of nodes.

scipy is listed explicitly in `requirements.txt`.
