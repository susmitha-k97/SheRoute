# SheRoute Safety and Routing Design

## 1. Purpose

This document defines the approach used by SheRoute to calculate road-level
safety/risk scores and generate safety-aware route recommendations.

The design prioritises explainability. Scores are relative estimates from
available data and do not guarantee personal safety.

---

## 2. Safety Intelligence Approach

SheRoute uses an explainable weighted baseline scoring model (`baseline_v1`).
Features are normalised using min-max scaling and combined into a weighted sum.

This approach was chosen because:
- It is transparent and explainable to end users
- It does not require labeled training data
- Each factor's contribution can be stated directly

Machine learning is deferred until labeled road-safety data for Kurnool exists
and an evaluation procedure can be documented. No ML accuracy figures are claimed.

---

## 3. Implemented Safety Features

The following features are computed per road segment in
`safety_engine/features/__init__.py`:

| Feature | Source | Current status |
|---|---|---|
| `accident_count` | Official accident records (DS-03) | 0 — no data acquired |
| `severity_score` | Mean accident severity for the segment | 0 — no data acquired |
| `facility_proximity` | Distance (metres, UTM 44N) to nearest facility | **Active** — 155 OSM facilities |
| `lighting_indicator` | Lighting infrastructure dataset | NULL — no dataset available |
| `community_report_count` | User-submitted reports via POST /api/reports | Active — accumulates at runtime |

Points (accident locations, facility locations, community reports) are matched to
road segments by finding the nearest road within `snap_radius_m` (default 50 m,
configurable in `.env`).

**Implementation note — startup optimisation:**
Facility locations are projected from WGS84 to UTM 44N **once** before the road
loop, reducing pyproj calls from O(roads × facilities) to O(facilities). This
reduced the spatial-feature-build time from ~73 s to ~43 s.

---

## 4. Feature Normalisation

All features are normalised to [0, 1] using min-max scaling:

```
Normalised(x) = (x - min) / (max - min)
```

If all values in a feature are identical (e.g. all accident counts are 0),
the normalised value is 0.0 for every road — no fabricated variation is
introduced.

---

## 5. Implemented Risk Score Formula

`safety_engine/scoring/__init__.py` implements `score_roads()`:

```
Risk Score =
    0.40 × normalised(accident_count)
  + 0.25 × normalised(severity_score)
  + 0.20 × normalised(facility_proximity)   ← distance: farther = more risk
  + 0.15 × normalised(community_report_count)
```

Risk Score is clamped to [0, 1].

Weights are **project assumptions for the baseline prototype** and are
not scientifically validated. They are configurable via `.env`:

```
WEIGHT_ACCIDENT=0.40
WEIGHT_SEVERITY=0.25
WEIGHT_INFRASTRUCTURE=0.20
WEIGHT_COMMUNITY=0.15
```

The validator in `sheroute/config.py` enforces that all four weights sum to 1.0.

**Current real-data behaviour:**
With no accident data (DS-03) and no community reports loaded at startup:
- `accident` and `severity` factors are 0.0 for all roads
- `community` factor is 0.0 for all roads
- Risk is driven entirely by `facility_proximity` (weight 0.20)
- Observed risk range on real Kurnool data: **0.00 – 0.20**

This is correct and expected. The model will incorporate accident and community
data automatically when those datasets are loaded.

---

## 6. Safety Score

```
Safety Score = 1 − Risk Score
```

This relationship is guaranteed by implementation and verified by tests.
`safety_score` and `risk_score` are both returned on every route response
and safety/roads endpoint.

---

## 7. Route Explanation

Every route response includes an `explanation` field. Example:

```
"Fastest route uses 47 segments. Highest estimated segment risk is on
Park Road (0.01); lowest is Park Road (0.00). These results are estimated
relative indicators from available data. They do not guarantee personal
safety and must not be treated as an official emergency service."
```

The dominant factor driving each road's risk score is identified by finding
`max(factors, key=factors.get)` and named in the per-road explanation.

---

## 8. Routing Objectives

Implemented in `routing/engine.py`. All three modes use NetworkX
`nx.shortest_path(graph, source, target, weight=weight_fn)`.

Road-network graph: **10,931 nodes · 29,379 directed edges** (real Kurnool data).
OSM ways are split at intersection nodes to ensure graph connectivity
(97.6% of nodes in the largest strongly connected component).

### 8.1 Fastest Route (`routing/fastest.py`)

Weight function: `edge["travel_time"]` (seconds)

```
travel_time_s = length_m / (speed_kmh / 3.6)
```

Speed defaults by road type when OSM `maxspeed` tag is absent
(see `DEFAULT_SPEED_KMH_BY_TYPE` in `sheroute/config.py`).

### 8.2 Safest Route (`routing/safest.py`)

Weight function: `edge["risk"] × edge["length_m"]`

This is an exposure-style cost: a long road with low risk may cost less
than a short road with high risk.

### 8.3 Balanced Route (`routing/balanced.py`)

Weight function:

```
cost = α × (travel_time / max_travel_time_in_graph) + β × risk_score
```

Defaults: `α = 0.50`, `β = 0.50` (configurable via `.env`).
`α + β = 1.0` is enforced by the settings validator.

---

## 9. Route-Level Risk Aggregation

When a route uses multiple segments, the reported `risk_score` is the
**length-weighted mean** of individual segment risk scores:

```
route_risk = Σ(segment_risk × segment_length_m) / Σ(segment_length_m)
```

This means longer high-risk segments contribute more than short high-risk
segments to the overall route risk.

`safety_score = 1 − route_risk` is guaranteed by implementation.

---

## 10. Nearest-Node Mapping

When a user provides coordinates, the routing engine finds the nearest graph
node using a `scipy.spatial.KDTree` built over all node coordinates.
Query complexity: O(log N) per lookup. This replaced a previous O(N) linear
scan that would have been too slow for 10,931 nodes.

---

## 11. Route Comparison

For the two real Kurnool test points (bus stand area → railway station area):

| Route | Segments | Length | Time | Risk |
|---|---|---|---|---|
| Fastest | 47 | 2,708 m | 268 s | 0.0025 |
| Safest | 60 | 3,578 m | 441 s | 0.0012 |
| Balanced | 47 | 2,708 m | 268 s | 0.0025 |

The safest route takes a longer path but achieves genuinely lower estimated risk.
The balanced route matches fastest here because α/β are equal and the risk
variance between routes is small.

These are actual values from the deployed system — not invented. The low risk
values (0.00–0.20 range) reflect the absence of accident data (DS-03).

---

## 12. Important Limitation

SheRoute does not guarantee that a route is completely safe.

The system provides decision support based on available, processed, and
validated data. A low risk score does not imply zero risk.

---

## 13. Design Philosophy

```
Transparent Baseline (baseline_v1)
        ↓
Real Data Validation (OSM roads + facilities)
        ↓
Feature Engineering (facility proximity only, pending accident data)
        ↓
Risk Scoring (weighted sum, configurable weights)
        ↓
Route Optimisation (NetworkX Dijkstra, 3 weight functions)
        ↓
ML Evaluation (deferred — requires labeled data + evaluation procedure)
```
