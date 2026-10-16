# SheRoute

## Software Requirements Specification

### Project Title

SheRoute: AI-Powered Urban Safety Corridor Intelligence Platform

### Version

1.0

### Purpose

SheRoute is an urban safety intelligence and routing platform designed
to integrate heterogeneous safety-related data and provide safety-aware
route recommendations.

### Primary Users

* Women and vulnerable road users
* General commuters
* City authorities

### Pilot Area

Kurnool Urban Area

## Functional Requirements

### FR-01: Location Input

The system shall allow the user to provide a source location and
destination location for route planning.

### FR-02: Road Network Integration

The system shall obtain and maintain a digital road network for the
selected pilot area.

### FR-03: Safety Data Integration

The system shall integrate relevant urban safety data such as road
accidents, road infrastructure, lighting-related information,
emergency facilities, and other available safety indicators.

### FR-04: ETL Pipeline

The system shall perform Extract, Transform, and Load (ETL) operations
to clean, standardize, validate, and prepare heterogeneous safety data
for analysis.

### FR-05: Road-Level Safety Features

The system shall associate relevant safety-related features with road
segments using geospatial processing.

### FR-06: Safety Score Generation

The system shall calculate a relative safety/risk score for road
segments using the available safety features.

### FR-07: Route Recommendation

The system shall generate multiple route options based on different
optimization objectives, including:

* Fastest Route
* Safest Route
* Balanced Route

### FR-08: Route Explanation

The system shall provide an explanation of the major factors
contributing to the safety/risk score of a recommended route.

### FR-09: Community Reporting

The system shall allow users to report safety-related observations
or incidents associated with a location.

### FR-10: Emergency Assistance

The system shall provide access to emergency assistance information
and relevant emergency services available within the pilot area.

### FR-11: City Safety Analytics

The system shall provide analytical views of safety-related patterns,
such as accident-prone locations and other identified safety concerns,
for authorized users or city authorities.

## Non-Functional Requirements

### NFR-01: Performance

The system should generate route recommendations within a reasonable
response time for the selected pilot area.

### NFR-02: Usability

The system should provide a simple and understandable interface for
entering locations, viewing routes, and interpreting safety information.

### NFR-03: Reliability

The system should validate input and data-processing errors and handle
missing or inconsistent data appropriately.

### NFR-04: Security

The system shall protect user-submitted information and restrict
access to administrative or analytical functions where required.

### NFR-05: Scalability

The system architecture should support expansion from the Kurnool pilot
area to other urban areas.

### NFR-06: Explainability

The system should provide understandable reasons for the generated
safety/risk scores rather than presenting the score as an unexplained
prediction.

### NFR-07: Maintainability

The system should use modular components so that individual data
sources, scoring methods, routing methods, or application components
can be modified independently.

## Project Scope

### In Scope

* Kurnool Urban Area as the pilot region
* Urban road network integration
* Safety-related data integration
* ETL and data preprocessing
* Geospatial data processing
* Road-level safety/risk scoring
* Fastest, Safest, and Balanced route recommendations
* Route explanation
* Community safety reporting
* Emergency assistance information
* Basic city safety analytics

### Out of Scope

* Guaranteeing personal safety
* Replacing emergency services or law enforcement
* Real-time crime prediction without appropriate real-world data
* Nationwide deployment in the initial implementation
* Autonomous decision-making in emergency situations

## Project Constraints

* Availability and quality of location-specific safety data
* Accuracy and completeness of available road-network data
* Availability of suitable geospatial and mapping services
* Limited development time and computing resources
* Safety scores depend on the quality and coverage of available data

## Assumptions

* The pilot implementation will focus on Kurnool Urban Area.
* Relevant road-network and safety datasets can be obtained from
legitimate sources.
* The available data can be transformed into road-level features using
geospatial processing.
* Users have access to a device capable of displaying an interactive map.
* Safety scores represent relative risk for decision support and are not
guarantees of actual safety.

## Phase 1 Outcome

The requirements for the SheRoute system have been identified,
classified, and scoped for implementation.

The finalized requirements will serve as the baseline for the
System Design phase of the Waterfall Software Development Life Cycle.


---

## Implementation Status

The following table records the implementation status of each functional
requirement as of the current project milestone.

| Requirement | Description | Status |
|---|---|---|
| FR-01 | Location input (source + destination) | ✅ Implemented |
| FR-02 | Road network integration | ✅ Implemented — 15,374 real Kurnool OSM segments |
| FR-03 | Safety data integration | ⚠️ Partial — facilities acquired; accident data not yet available (DS-03) |
| FR-04 | ETL pipeline | ✅ Implemented — extract, transform, validate, load all operational |
| FR-05 | Road-level safety features | ✅ Implemented — facility proximity active; accident/lighting pending data |
| FR-06 | Safety score generation | ✅ Implemented — baseline_v1 explainable weighted sum |
| FR-07 | Route recommendation (3 modes) | ✅ Implemented — fastest, safest, balanced |
| FR-08 | Route explanation | ✅ Implemented — dominant factor and segment details in every response |
| FR-09 | Community reporting | ✅ Implemented — POST/GET /api/reports |
| FR-10 | Emergency assistance | ✅ Implemented — GET /api/emergency (numbers + 155 facility locations) |
| FR-11 | City safety analytics | ✅ Implemented — hotspots, risk histogram via GET /api/analytics/summary |

All non-functional requirements (NFR-01 through NFR-07) are addressed in the
current implementation. Known gaps:

- **NFR-04 (Security):** No authentication in the current prototype. Suitable
  for academic demonstration; production use would require auth middleware.
- **NFR-01 (Performance):** Backend startup is ~43 s due to spatial feature
  computation. Route requests complete in under 1 s after startup.
