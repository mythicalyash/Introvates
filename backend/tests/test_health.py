"""Smoke tests for the backend project skeleton."""

import sys

import pandas as pd
import pm4py
from fastapi.testclient import TestClient

from app.main import app


def test_python_version_is_3_12() -> None:
    """Confirm the backend runs on Python 3.12."""
    assert sys.version_info[:2] == (3, 12)


def test_core_libraries_import() -> None:
    """Confirm pandas and pm4py are installed and importable."""
    assert pd.__version__
    assert pm4py.__version__


def test_health_endpoint() -> None:
    """Confirm FastAPI serves the trivial health route."""
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
