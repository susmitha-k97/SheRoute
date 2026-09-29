# SheRoute Technology and Module Design

## 1. Technology Stack

### Programming Languages

- Python
- JavaScript
- SQL

### Frontend

- React.js
- Interactive map visualization

### Backend

- FastAPI
- REST APIs

### Database

- PostgreSQL
- PostGIS

### Data Processing

- Python
- Pandas
- GeoPandas

### Geospatial Processing

- GeoPandas
- Shapely
- PostGIS

### Routing

- Graph-based routing algorithms
- Road-network graph representation

### Machine Learning

Python-based machine-learning libraries may be used if sufficient
labeled data supports ML-based safety-risk estimation.

### Development Tools

- Visual Studio Code
- Git
- GitHub

---

## 2. Module Design

SheRoute consists of the following major modules.

### Module 1: Data Collection

Responsibilities:

- Collect road-network data
- Collect accident-related data
- Collect emergency facility data
- Collect other available safety-related datasets
- Maintain source information

Input:

Raw external datasets

Output:

Raw project datasets

---

### Module 2: ETL and Geospatial Processing

Responsibilities:

- Extract data
- Clean data
- Standardize attributes
- Validate records
- Handle missing values
- Remove duplicates
- Standardize geographic coordinates
- Perform spatial operations
- Load processed data into the database

Input:

Raw datasets

Output:

Validated geospatial datasets

---

### Module 3: Geospatial Database

Responsibilities:

- Store road-network data
- Store accident records
- Store facility locations
- Store community reports
- Store derived safety features
- Store road-level safety scores
- Perform spatial queries

Technology:

PostgreSQL + PostGIS

---

### Module 4: Safety Intelligence

Responsibilities:

- Generate road-level safety features
- Normalize safety indicators
- Calculate relative risk scores
- Generate safety scores
- Maintain scoring/model versions
- Provide explanations for risk scores

Input:

Processed safety features

Output:

Road-level risk/safety information

---

### Module 5: Routing Engine

Responsibilities:

- Build/use a road-network graph
- Calculate fastest routes
- Calculate safety-prioritized routes
- Calculate balanced routes
- Combine travel-time and safety costs
- Compare route alternatives

Input:

Road network + travel information + safety scores

Output:

Route alternatives

---

### Module 6: Backend API

Responsibilities:

- Receive user requests
- Communicate with database
- Invoke routing services
- Invoke safety services
- Return route results
- Handle community reports
- Provide emergency information
- Provide analytics data

Technology:

FastAPI + REST API

---

### Module 7: Frontend / Map Interface

Responsibilities:

- Accept source and destination
- Display interactive map
- Display route alternatives
- Show route information
- Display safety explanations
- Provide community reporting interface
- Display emergency information

Technology:

React.js

---

### Module 8: User Safety Services

Responsibilities:

- Accept safety-related community reports
- Store report locations
- Display emergency facilities
- Provide emergency assistance information

---

### Module 9: City Safety Analytics

Responsibilities:

- Analyze safety-related records
- Identify accident-prone areas
- Visualize spatial safety patterns
- Display community-report patterns
- Provide analytical information to authorized users

---

## 3. Module Interaction

The overall interaction is:

Data Collection
        ↓
ETL & Geospatial Processing
        ↓
Geospatial Database
        ↓
Safety Intelligence
        ↓
Routing Engine
        ↓
Backend API
        ↓
Frontend / Map Interface

User Safety Services and City Safety Analytics interact with the
Backend API and Geospatial Database.

---

## 4. Core MVP Flow

The first working version will prioritize the following flow:

User enters source and destination
        ↓
Backend receives request
        ↓
Road network is queried
        ↓
Safety features are obtained
        ↓
Road-level risk scores are applied
        ↓
Routing engine generates route alternatives
        ↓
Fastest / Safest / Balanced routes returned
        ↓
Frontend displays routes and explanations

---

## 5. Technology Selection Rationale

### Python

Python is selected for data processing, geospatial analysis,
machine learning, and backend development.

### React.js

React.js is selected for building a modular interactive frontend.

### FastAPI

FastAPI is selected for implementing lightweight REST APIs and
connecting the frontend with backend services.

### PostgreSQL + PostGIS

PostgreSQL provides relational database capabilities while PostGIS
provides spatial data storage and spatial querying.

### Git and GitHub

Git will be used for version control and GitHub will be used for
repository management and project collaboration.

---

## 6. Design Principle

The project will use modular components so that each major component
can be developed, tested, and maintained independently.

The initial implementation will prioritize the core safety-aware
routing workflow before adding advanced features.