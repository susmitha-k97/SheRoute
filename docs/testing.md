# Testing

## Framework

SheRoute uses **pytest**. `pythonpath = .` is set in `pytest.ini`.

## How to run

```text
pytest
pytest -m "not integration"
```

## What is covered

| Layer | Location | Notes |
|---|---|---|
| Config | `tests/test_config.py` | Weight sums |
| ETL validation | `tests/test_etl_validation.py` | Missing coords, duplicates, empty files |
| Features | `tests/test_features.py` | Unmatched points, null lighting |
| Scoring | `tests/test_scoring.py` | Weights, clamp, explanations |
| Routing | `tests/test_routing.py` | Disconnected graph, three objectives |
| API | `tests/test_api.py` | Validation errors, no-route, disclaimer |
| Analytics | `tests/test_analytics.py` | Aggregates from in-memory data |

## Synthetic fixtures

Test and demo GeoJSON/CSV under `data/fixtures/synthetic/` have
`source=synthetic_test`. Do not mix them into `data/raw` as if they were
official records.

## PostGIS

Tests marked `@pytest.mark.integration` require `DATABASE_URL`. They are
skipped otherwise.
