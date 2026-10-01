from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.services.store import DataStore, store
from etl.extract import extract_geojson
from etl.transform import standardize_accidents, standardize_facilities, standardize_roads

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "synthetic"


@pytest.fixture(scope="session")
def api_client():
    """FastAPI TestClient that fires the lifespan in synthetic mode.

    Patches store.load_real → store.load_synthetic so API tests always
    run against the 4-road synthetic fixtures, regardless of whether
    real OSM cache files exist on the machine.
    """
    with patch.object(store, "load_real", store.load_synthetic):
        with TestClient(app, raise_server_exceptions=True) as client:
            yield client


@pytest.fixture
def synthetic_roads():
    return standardize_roads(extract_geojson(FIXTURES / "roads.geojson"))


@pytest.fixture
def synthetic_accidents():
    return standardize_accidents(extract_geojson(FIXTURES / "accidents.geojson"))


@pytest.fixture
def synthetic_facilities():
    return standardize_facilities(extract_geojson(FIXTURES / "facilities.geojson"))


@pytest.fixture
def loaded_store():
    data = DataStore()
    data.load_synthetic()
    return data


@pytest.fixture
def synthetic_roads():
    return standardize_roads(extract_geojson(FIXTURES / "roads.geojson"))


@pytest.fixture
def synthetic_accidents():
    return standardize_accidents(extract_geojson(FIXTURES / "accidents.geojson"))


@pytest.fixture
def synthetic_facilities():
    return standardize_facilities(extract_geojson(FIXTURES / "facilities.geojson"))


@pytest.fixture
def loaded_store():
    data = DataStore()
    data.load_synthetic()
    return data
