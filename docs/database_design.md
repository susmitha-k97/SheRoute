# SheRoute Database Design

## 1. Database Technology

Database:
PostgreSQL

Spatial Extension:
PostGIS

The database will store road-network data, safety-related information,
emergency facilities, community reports, derived safety features, and
road-level safety scores.

---

## 2. Core Tables

The initial database design contains the following core tables:

1. roads
2. accidents
3. facilities
4. safety_features
5. road_scores
6. community_reports

---

## 3. roads

Purpose:
Stores the road network used by the routing engine.

Main attributes:

- road_id
- name
- road_type
- speed_limit
- length_m
- geometry

The geometry column will use a PostGIS LineString geometry.

---

## 4. accidents

Purpose:
Stores validated accident records obtained from legitimate data
sources.

Main attributes:

- accident_id
- date
- severity
- latitude
- longitude
- location
- source

The location column will use a PostGIS Point geometry.

---

## 5. facilities

Purpose:
Stores safety and emergency-related facilities.

Examples:

- Police stations
- Hospitals
- Emergency facilities

Main attributes:

- facility_id
- name
- facility_type
- latitude
- longitude
- location
- source

The location column will use a PostGIS Point geometry.

---

## 6. safety_features

Purpose:
Stores safety-related features derived for individual road segments
through ETL and geospatial processing.

Main attributes:

- feature_id
- road_id
- accident_count
- severity_score
- facility_proximity
- lighting_indicator
- community_report_count
- updated_at

Only features supported by available and validated data will be used.

---

## 7. road_scores

Purpose:
Stores the calculated relative risk and safety scores for road
segments.

Main attributes:

- score_id
- road_id
- risk_score
- safety_score
- model_version
- calculated_at

The scores represent relative risk estimates for decision support
and do not guarantee actual safety.

---

## 8. community_reports

Purpose:
Stores user-submitted safety observations or incident reports.

Main attributes:

- report_id
- report_type
- description
- latitude
- longitude
- location
- created_at
- status

---

## 9. Spatial Relationships

The roads table contains road segments represented as LineString
geometries.

Accident, facility, and community-report records contain Point
geometries.

PostGIS spatial operations will be used to associate point-based
records with nearby road segments.

These spatial relationships will be used to derive road-level
safety features.

---

## 10. Data Flow

Raw Data
    ↓
ETL
    ↓
Validated Spatial Data
    ↓
PostgreSQL + PostGIS
    ↓
Spatial Feature Engineering
    ↓
Safety Features
    ↓
Road-Level Risk/Safety Scores
    ↓
Routing Engine

---

## 11. Data Integrity

The database should maintain:

- Unique identifiers
- Valid geographic coordinates
- Valid spatial geometries
- Consistent data types
- Source information for external datasets
- Timestamps for derived data

Invalid or incomplete records should be identified during the ETL
validation stage.

---

## 12. Data Availability Principle

The system will use only legitimate and documented datasets.

If a planned safety feature is not supported by reliable data for the
pilot area, it will not be represented as real data.

The feature may instead be marked as unavailable and documented as a
project limitation.

---

## 13. Scalability

The database design should support expansion beyond the Kurnool pilot
area.

Additional cities, datasets, and safety indicators should be
integrable without redesigning the complete application.