# Testing

## Framework

SheRoute uses **pytest** for Python. `pythonpath = .` is set in `pytest.ini`.
Frontend build verification uses `npm run build` (Vite).

## How to run

```text
# Fast unit tests — completes in under 5 seconds
pytest tests/ -m "not integration" --ignore=tests/test_store.py -q

# Full unit suite including real-data store test (~43s for spatial matching)
pytest tests/ -m "not integration" -q

# Integration tests — require DATABASE_URL pointing at a live PostGIS instance
pytest tests/ -m integration

# Frontend build verification
cd frontend && npm run build
```

## Current results (as of commit e2519b6 + Phase 5 optimization)

| Result | Count |
|---|---|
| Unit tests — passed | **115** |
| Unit tests — failed | 0 |
| Integration tests — skipped (no PostGIS) | 5 |
| Frontend build | Pass (9s · 75 modules) |

## Test files and what they cover

| File | Layer | Key scenarios |
|---|---|---|
| `test_config.py` | Configuration | Weight sum validation; invalid weight rejection |
| `test_etl_validation.py` | ETL | Missing file; empty CSV; wrong geometry type; duplicate IDs; out-of-range coordinates; synthetic fixture load |
| `test_etl_runner.py` | ETL CLI | Dry-run pipeline; missing files; no-source error; synthetic guard warning |
| `test_osm_extract.py` | OSM extractor | GeoJSON parsing; speed fallback; oneway flag; missing-node skip; mph conversion; mocked HTTP errors; facility type mapping; **intersection-splitting regression tests** |
| `test_features.py` | Safety features | Unmatched accident dropped; lighting stays None; nearby accident matched |
| `test_scoring.py` | Safety scoring | minmax; safety = 1 − risk; higher accidents → higher risk; explanation language |
| `test_routing.py` | Routing | Fastest prefers higher-speed corridor; safest avoids high-risk edges; balanced respects α+β=1; disconnected graph error; same-node rejection |
| `test_api.py` | API contracts | Health; 422 invalid coordinates; 404 no-route; three route modes; disclaimer present; report creation |
| `test_analytics.py` | Analytics + emergency | Road/accident counts; histogram; emergency no-dispatch disclaimer; **facilities non-empty regression** |
| `test_postgis_loaders.py` | PostGIS loaders | Unit tests (mocked psycopg): load_reports, load_features, load_scores; NULL lighting; upsert dedup |
| `test_postgis_integration.py` | PostGIS availability | PostGIS version check — skipped when DATABASE_URL unset |
| `test_store.py` | DataStore | Synthetic load; real data load (road count 10k–25k; road_id format; SCC >80%); fallback; add_report does not trigger rebuild |
| `test_health_placeholder.py` | Package | Python package import check |

## Synthetic fixtures

Test and demo GeoJSON/CSV under `data/fixtures/synthetic/` carry
`source = synthetic_test`.

- 4 road segments (2 primary, 1 secondary, 1 tertiary — connected box shape)
- 2 accident records with severity 1–3
- 2 facility records (hospital + police station)
- 1 community report

Do not copy these files into `data/raw/` as real data.
All API tests run against synthetic fixtures via `conftest.py`'s `api_client`
fixture, which patches `store.load_real` → `store.load_synthetic`.

## Integration tests (PostGIS)

Tests marked `@pytest.mark.integration` require `DATABASE_URL` to point at a
running PostGIS instance. They are skipped automatically when `DATABASE_URL` is
unset. To enable them:

```text
docker compose up -d
export DATABASE_URL=postgresql://sheroute:sheroute@localhost:5432/sheroute
pytest tests/ -m integration -v
```

The integration test suite covers:
- PostGIS version availability
- `load_reports` round-trip (insert + read-back)
- `load_features` round-trip including NULL proximity
- `load_scores` round-trip
- Upsert does not create duplicate rows

## Notable regression tests

**Intersection-splitting connectivity** (`test_osm_extract.py::TestWaySplittingAtIntersections`):
Verifies that `_ways_to_rows` splits OSM ways at intersection nodes.
Before the fix the graph had 4,184 strongly connected components with the
largest covering 0.4% of nodes. After the fix: 85 SCCs, largest covers 97.6%.

**Emergency facilities non-empty** (`test_analytics.py::test_emergency_does_not_claim_dispatch`):
Guards against the FastAPI `Query` object bug where calling `list_facilities()`
directly filtered out all 155 facilities from the emergency endpoint.

**add_report does not trigger rebuild** (`test_store.py::TestAddReport::test_add_report_does_not_trigger_rebuild`):
Verifies that submitting a community report does not re-run the full
spatial-matching pipeline (~43s). The `features` and `scores` list objects
must be the same Python objects before and after `add_report`.
