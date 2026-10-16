# API Contracts

Base URL (local development): `http://localhost:8000`

All JSON responses that include safety or routing output include:

```json
"disclaimer": "These results are estimated relative indicators from available data. ..."
```

Coordinates are WGS84 (longitude, latitude).

---

## GET /api/health

No request body.

Response `200`:

```json
{
  "status": "ok",
  "data_mode": "osm_real",
  "road_count": 15374
}
```

`data_mode` values: `osm_real` (real Kurnool OSM data) · `synthetic_test` (fallback fixtures).

---

## POST /api/routes/fastest
## POST /api/routes/safest
## POST /api/routes/balanced

Request:

```json
{
  "origin_lon": 78.037,
  "origin_lat": 15.828,
  "dest_lon":   78.052,
  "dest_lat":   15.838
}
```

Success `200`:

```json
{
  "mode": "fastest",
  "path_nodes": ["..."],
  "road_ids": ["osm-22838751-0", "osm-22838751-1", "..."],
  "geometry": { "type": "LineString", "coordinates": [[78.037, 15.828], "..."] },
  "length_m": 2708,
  "travel_time_s": 268.4,
  "risk_score": 0.0025,
  "safety_score": 0.9975,
  "explanation": "Fastest route uses 47 segments. Highest estimated segment risk is on Park Road (0.01); ...",
  "disclaimer": "These results are estimated relative indicators from available data. They do not guarantee personal safety and must not be treated as an official emergency service."
}
```

`road_ids` format: `osm-{osm_way_id}-{segment_index}` — e.g. `osm-22838751-0`.
`safety_score` = 1 − `risk_score` (guaranteed by implementation).

Errors:
- `422` — invalid coordinates (e.g. `origin_lon: 999`)
- `404` — no connected route between the selected locations
- `503` — routing graph not yet loaded

---

## POST /api/routes/all

Same request body as above. Returns all three modes in one call.

Response `200`:

```json
{
  "routes": {
    "fastest":  { "...same fields as /api/routes/fastest..." },
    "safest":   { "..." },
    "balanced": { "..." }
  },
  "errors": {},
  "data_mode": "osm_real",
  "disclaimer": "Estimated relative indicators from available data. Not a guarantee of safety."
}
```

If a mode fails (e.g. disconnected graph) its key appears in `errors` instead of `routes`.

---

## GET /api/safety/roads

Optional query parameter: `road_id=osm-22838751-0`

Response `200`:

```json
{
  "model_version": "baseline_v1",
  "count": 15374,
  "scores": [
    {
      "score_id": "score-osm-22838751-0",
      "road_id":  "osm-22838751-0",
      "risk_score": 0.0086,
      "safety_score": 0.9914,
      "model_version": "baseline_v1",
      "factors": {
        "accident": 0.0,
        "severity": 0.0,
        "infrastructure": 0.057,
        "community": 0.0
      },
      "weights": { "accident": 0.4, "severity": 0.25, "infrastructure": 0.2, "community": 0.15 },
      "lighting_used": false,
      "explanation": "Estimated relative risk is driven mainly by infrastructure among available indicators. This is a decision-support score, not a guarantee of safety."
    }
  ],
  "data_mode": "osm_real",
  "disclaimer": "Safety scores are relative estimates derived from available data only. No verified accident dataset is currently loaded (DS-03); scores reflect facility proximity and community reports only. A score does not mean a road is free of risk."
}
```

Without `road_id` the response contains all 15,374 scores.

---

## GET /api/facilities

Optional query parameter: `facility_type=hospital`

Response `200`:

```json
{
  "count": 155,
  "facilities": [
    {
      "facility_id": "osm-2712517224",
      "name": "APSP- 2 Betallion",
      "facility_type": "police",
      "latitude": 15.8263072,
      "longitude": 78.0219723,
      "source": "openstreetmap"
    }
  ],
  "data_mode": "osm_real",
  "note": "When data_mode is synthetic_test, these facilities are labeled test records, not official Kurnool locations."
}
```

---

## POST /api/reports

Request:

```json
{
  "report_type": "poor_lighting",
  "description": "Street light out near the junction",
  "latitude": 15.828,
  "longitude": 78.037
}
```

`report_type` accepted values: `poor_lighting` · `harassment_concern` · `road_hazard` · `other`

Response `200`:

```json
{
  "report_id": "usr-c45bfed0b08d",
  "report_type": "poor_lighting",
  "status": "open",
  "source": "user_submitted"
}
```

Note: community reports are stored in memory. The safety-score graph is **not** rebuilt on
each submission — scores are updated on the next server restart. Community weight is 0.15.

---

## GET /api/reports

Response `200`:

```json
{
  "count": 1,
  "reports": [
    {
      "report_id": "usr-c45bfed0b08d",
      "report_type": "poor_lighting",
      "description": "Street light out near the junction",
      "latitude": 15.828,
      "longitude": 78.037,
      "status": "open",
      "source": "user_submitted"
    }
  ],
  "data_mode": "osm_real"
}
```

---

## GET /api/emergency

No request body.

Response `200`:

```json
{
  "numbers": [
    { "label": "National emergency (India)", "number": "112" },
    { "label": "Police",                     "number": "100" },
    { "label": "Fire",                       "number": "101" },
    { "label": "Ambulance",                  "number": "108" }
  ],
  "facilities": [
    {
      "facility_id": "osm-2712517224",
      "name": "APSP- 2 Betallion",
      "facility_type": "police",
      "latitude": 15.8263072,
      "longitude": 78.0219723,
      "source": "openstreetmap"
    }
  ],
  "disclaimer": "This screen lists publicly known emergency numbers and loaded facility locations. SheRoute does not dispatch police, fire, or ambulance services.",
  "data_mode": "osm_real"
}
```

`facilities` contains all 155 loaded OSM facility nodes (hospitals, clinics, pharmacies, police).

---

## GET /api/analytics/summary

No request body.

Response `200`:

```json
{
  "road_count": 15374,
  "accident_count": 0,
  "report_count": 0,
  "facility_count": 155,
  "hotspots": [
    {
      "road_id": "osm-22838751-0",
      "risk_score": 0.2,
      "safety_score": 0.8,
      "factors": { "accident": 0.0, "severity": 0.0, "infrastructure": 1.0, "community": 0.0 }
    }
  ],
  "risk_histogram": [
    { "bucket": "0-0.25",    "count": 15374 },
    { "bucket": "0.25-0.50", "count": 0 },
    { "bucket": "0.50-0.75", "count": 0 },
    { "bucket": "0.75-1.00", "count": 0 }
  ],
  "data_mode": "osm_real",
  "disclaimer": "Analytics are computed from loaded processed records only. Road network and facility data are from OpenStreetMap (ODbL). No accident dataset has been acquired for Kurnool (DS-03); accident and severity risk factors are therefore 0 for all segments — risk scores reflect facility proximity only. Scores are relative estimates and not official city safety statistics."
}
```

`hotspots` lists the top 10 road segments by `risk_score` (descending).
`risk_histogram` counts are guaranteed to sum to `road_count`.

Note: with no accident data loaded, all roads fall in the `0-0.25` bucket.
This is correct and documented in `docs/dataset_inventory.md`.
