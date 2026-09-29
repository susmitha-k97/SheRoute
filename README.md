# SheRoute

SheRoute: AI-Powered Urban Safety Corridor Intelligence Platform

Pilot region: **Kurnool Urban Area**.

## Problem

Existing navigation systems primarily optimize travel time and distance,
while giving limited consideration to dynamic urban safety factors.

## Objective

To develop an urban safety decision-support platform that evaluates
road-segment **relative risk** from available geospatial and urban data
and recommends **fastest**, **safest** (lowest estimated risk), and
**balanced** routes.

SheRoute does **not** guarantee personal safety. Scores are estimated
relative indicators based on the data that is available.

## Core Features

- Explainable baseline road-level risk / safety scores
- Fastest / safest / balanced route recommendation
- Community incident reporting
- Emergency facility information
- Urban safety analytics from processed project data

## Project documentation

See `docs/` for the SRS, architecture, database design, safety/routing
design, technology modules, data acquisition, API contracts, and testing.

## Stack

- Python, FastAPI, Pandas, Shapely, NetworkX
- PostgreSQL + PostGIS (optional for unit tests)
- React + Leaflet

## Setup

```text
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Optional PostGIS (Docker):

```text
docker compose up -d
```

Apply schema:

```text
psql %DATABASE_URL% -f database/schema.sql
```

## Run tests

```text
pytest
```

Integration tests that need a database are marked `integration` and skip
when `DATABASE_URL` is unset.

## Run the API

```text
uvicorn backend.main:app --reload --port 8000
```

Without PostGIS the API loads **synthetic test fixtures** from
`data/fixtures/synthetic/` so the demo can run. Those records are labeled
`synthetic_test` and are **not** real Kurnool accident or facility data.

## Run the frontend

```text
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 — the Vite proxy forwards `/api` to port 8000.

## Configuration assumptions

Scoring weights and balanced-route α/β live in `.env` (see `.env.example`).
They are **project assumptions for the baseline prototype**, not validated
scientific weights.

Geometries are stored in EPSG:4326. Distances use EPSG:32644 (UTM 44N).

## Machine learning

The current implementation uses an explainable weighted baseline
(`baseline_v1`). Supervised ML is not included until labeled data and an
evaluation procedure exist. No accuracy figures are claimed.

## Limitations

- Official accident and facility datasets for Kurnool are not bundled.
- Lighting indicators are unused unless a real dataset is supplied.
- A low risk score does not mean a route is free of danger.
