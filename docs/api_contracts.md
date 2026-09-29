# API Contracts

Base URL (local): `http://localhost:8000`

All JSON responses that include safety or routing output include:

```text
disclaimer: estimated relative indicators; not a guarantee of safety
```

Coordinates are WGS84: `longitude`, `latitude`.

## POST /api/routes/fastest
## POST /api/routes/safest
## POST /api/routes/balanced

Request:

```json
{
  "origin_lon": 78.03,
  "origin_lat": 15.83,
  "dest_lon": 78.04,
  "dest_lat": 15.82
}
```

Success `200`: mode, geometry (GeoJSON), travel_time_s, length_m,
risk_score, safety_score, road_ids, explanation, disclaimer.

Errors:

- `422` invalid coordinates
- `404` no connected route

## GET /api/safety/roads

Optional query: `road_id`

Returns road-level relative scores and factor breakdowns.

## GET /api/facilities

Optional query: `facility_type`

## POST /api/reports
## GET /api/reports

Community observations. Stored in memory unless PostGIS is configured.

## GET /api/emergency

Static public emergency numbers plus facilities from loaded data.
This is information only — it does not dispatch services.

## GET /api/analytics/summary

Aggregates from loaded processed data (hotspots, risk distribution).
No fabricated statistics.
