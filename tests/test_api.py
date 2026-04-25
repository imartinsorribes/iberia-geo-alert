"""Smoke tests for the FastAPI layer."""

from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app


client = TestClient(app)


def test_health_endpoint_always_returns_200() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "firms_enabled", "sentinel_enabled"}


def test_events_endpoint_aggregates_sources() -> None:
    with patch("backend.main.usgs.fetch_earthquakes", return_value=[]), patch(
        "backend.main.eonet.fetch_eonet_events", return_value=[]
    ), patch("backend.main.firms.fetch_iberia_fires", return_value=[]):
        response = client.get("/api/events")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["count"] == 0
    assert set(body["sources"].keys()) == {"usgs", "eonet", "firms"}


def test_analyze_rejects_out_of_range_coordinates() -> None:
    response = client.post("/api/analyze", json={"latitud": 200.0, "longitud": 0.0})
    assert response.status_code == 422


def test_analyze_returns_503_when_sentinel_disabled() -> None:
    class _FakeCfg:
        sentinel_enabled = False
        firms_enabled = False

    with patch("backend.main.config.get_config", return_value=_FakeCfg()):
        response = client.post(
            "/api/analyze", json={"latitud": 40.0, "longitud": -3.0}
        )
    assert response.status_code == 503
