# SheRoute System Architecture

## 1. System Overview

SheRoute is designed as a modular urban safety intelligence and
safety-aware routing platform.

The system integrates heterogeneous urban safety-related datasets,
processes them through an ETL pipeline, stores geospatial information,
calculates road-level safety/risk scores, and generates route
recommendations based on travel time and estimated risk.

The initial implementation focuses on Kurnool Urban Area as the pilot
region.

---

## 2. High-Level Architecture

The major components of SheRoute are:

1. Data Sources
2. ETL Pipeline
3. Geospatial Database
4. Safety Intelligence Engine
5. Routing Engine
6. Backend API
7. Frontend / Map Interface
8. User Safety Services
9. City Safety Analytics

### System Flow

Data Sources
    ↓
ETL Pipeline
    ↓
PostgreSQL + PostGIS
    ↓
Safety Intelligence Engine
    ↓
Road-Level Safety/Risk Scores
    ↓
Routing Engine
    ↓
Fastest / Safest / Balanced Routes
    ↓
FastAPI Backend
    ↓
React.js Frontend

---

## 3. Data Sources Layer

The Data Sources layer provides the raw information required by
SheRoute.

Potential data categories include:

- Road network data
- Road accident data
- Road infrastructure information
- Lighting-related information where available
- Emergency facility locations
- Police station locations
- Hospital locations
- Traffic-related infrastructure
- Community safety reports

Only legitimate and documented data sources will be used.

---

## 4. ETL Pipeline

The ETL pipeline prepares heterogeneous datasets for use by the
application.

### Extract

Raw data is collected from available structured or geospatial sources.

### Transform

The transformation stage performs:

- Data cleaning
- Missing-value handling
- Data-type standardization
- Duplicate removal
- Coordinate standardization
- Attribute normalization
- Geospatial processing

### Validate

Data is checked for:

- Invalid coordinates
- Missing required fields
- Duplicate records
- Inconsistent values
- Invalid geometries

### Load

Validated data is loaded into the PostgreSQL + PostGIS database.

---

## 5. Geospatial Database

PostgreSQL with the PostGIS extension will be used for storing and
querying spatial data.

The database will contain information such as:

- Road segments
- Accident locations
- Safety-related infrastructure
- Emergency facilities
- Community reports
- Derived road-level safety features
- Safety/risk scores

PostGIS will support spatial operations such as proximity analysis,
point-to-road association, and spatial joins.

---

## 6. Safety Intelligence Engine

The Safety Intelligence Engine converts available safety-related
features into a relative road-level risk/safety score.

Possible features include:

- Accident frequency
- Accident severity
- Proximity to accident-prone locations
- Lighting-related indicators
- Proximity to emergency facilities
- Other validated safety-related infrastructure indicators

The initial implementation will use an explainable scoring baseline.

If sufficient labeled data becomes available, machine-learning models
may be evaluated against the baseline.

The safety score represents relative risk for decision support and does
not guarantee actual safety.

---

## 7. Routing Engine

The Routing Engine generates route alternatives using road-network
information and safety/risk scores.

### Fastest Route

The routing objective prioritizes minimum estimated travel time.

### Safest Route

The routing objective prioritizes minimum estimated safety risk.

### Balanced Route

The routing objective combines travel time and estimated safety risk.

Conceptually:

Cost = α × Travel Time + β × Risk

where α and β represent the relative importance assigned to travel time
and safety risk.

---

## 8. Backend Layer

FastAPI will provide REST APIs between the frontend and the internal
SheRoute services.

The backend will handle:

- Location requests
- Route requests
- Safety-score requests
- Community reports
- Emergency information
- Analytics requests

---

## 9. Frontend Layer

React.js will provide the user-facing interface.

The interface will support:

- Source and destination input
- Interactive map
- Route visualization
- Fastest route
- Safest route
- Balanced route
- Route safety explanation
- Safety reporting
- Emergency information

---

## 10. User Safety Services

The User Safety Services module will support:

### Community Reporting

Users can submit safety-related observations or incidents associated
with a location.

### Emergency Assistance

The system can display relevant emergency service information and
facilities available within the pilot area.

---

## 11. City Safety Analytics

The analytics module will provide authorized users with summarized
safety-related information.

Possible outputs include:

- Accident-prone locations
- Distribution of safety-related incidents
- Safety-risk patterns
- Report density
- Other validated spatial patterns

---

## 12. Security Considerations

The system should protect user-submitted information and restrict
administrative functionality.

Sensitive user information should not be unnecessarily exposed.

---

## 13. Scalability

The initial system will focus on Kurnool Urban Area.

The architecture will remain modular so that additional cities and
datasets can be integrated later without redesigning the entire
system.

---

## 14. Design Principle

The system follows the principle:

Data → ETL → Geospatial Features → Safety Intelligence
→ Risk Score → Route Optimization → User Interface

SheRoute is a decision-support system and does not guarantee that a
recommended route is completely safe.