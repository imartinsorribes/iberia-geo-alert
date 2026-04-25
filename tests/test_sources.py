"""Tests for the data sources with mocked HTTP responses.

These tests do not hit the real APIs — they feed canned responses so
parsing logic is covered in isolation.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from backend.models import EventType
from backend.sources import eonet, firms, usgs


# ---------------------------------------------------------------------------
# USGS
# ---------------------------------------------------------------------------


def _make_response(json_payload: dict, status_code: int = 200) -> MagicMock:
    """Build a fake `requests.Response`."""

    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_payload
    resp.raise_for_status = MagicMock()
    return resp


@pytest.fixture
def usgs_payload() -> dict:
    return {
        "features": [
            {
                "id": "quake_1",
                "properties": {
                    "place": "15 km SW of Coquimbo, Chile",
                    "mag": 4.7,
                    "time": 1_700_000_000_000,
                    "url": "https://example.com/quake_1",
                },
                "geometry": {"coordinates": [-71.34, -29.95, 10]},
            }
        ]
    }


def test_usgs_parses_earthquakes(usgs_payload: dict) -> None:
    with patch("backend.sources.usgs.requests.get", return_value=_make_response(usgs_payload)):
        events = usgs.fetch_earthquakes()

    assert len(events) == 1
    event = events[0]
    assert event.tipo == EventType.EARTHQUAKE
    assert event.magnitud == pytest.approx(4.7)
    assert event.latitud == pytest.approx(-29.95)
    assert event.longitud == pytest.approx(-71.34)


def test_usgs_handles_http_error() -> None:
    with patch("backend.sources.usgs.requests.get", side_effect=Exception("boom")):
        events = usgs.fetch_earthquakes()
    assert events == []


# ---------------------------------------------------------------------------
# EONET
# ---------------------------------------------------------------------------


@pytest.fixture
def eonet_point_payload() -> dict:
    return {
        "events": [
            {
                "id": "EONET_1",
                "title": "Stromboli Volcano",
                "categories": [{"id": "volcanoes", "title": "Volcanoes"}],
                "geometry": [
                    {
                        "type": "Point",
                        "coordinates": [15.213, 38.789],
                        "date": "2026-04-01T12:00:00Z",
                    }
                ],
                "sources": [{"url": "https://example.com/volcano"}],
            }
        ]
    }


def test_eonet_point_event_maps_to_volcano(eonet_point_payload: dict) -> None:
    with patch(
        "backend.sources.eonet.requests.get",
        return_value=_make_response(eonet_point_payload),
    ):
        events = eonet.fetch_eonet_events()

    assert len(events) == 1
    assert events[0].tipo == EventType.VOLCANO
    assert events[0].is_polygon is False
    assert events[0].latitud == pytest.approx(38.789)


def test_eonet_polygon_wildfire() -> None:
    payload = {
        "events": [
            {
                "id": "EONET_FIRE",
                "title": "Wildfire Alpha",
                "categories": [{"id": "wildfires"}],
                "geometry": [
                    {
                        "type": "Polygon",
                        "coordinates": [
                            [[0.0, 40.0], [0.5, 40.0], [0.5, 40.5], [0.0, 40.5], [0.0, 40.0]]
                        ],
                        "date": "2026-04-01T00:00:00Z",
                    }
                ],
                "sources": [],
            }
        ]
    }
    with patch(
        "backend.sources.eonet.requests.get",
        return_value=_make_response(payload),
    ):
        events = eonet.fetch_eonet_events()

    assert len(events) == 1
    assert events[0].is_polygon is True
    assert events[0].poligono is not None
    # Leaflet expects [lat, lon]; our code swapped them.
    assert events[0].poligono[0] == pytest.approx([40.0, 0.0])


def test_eonet_filters_unknown_categories() -> None:
    payload = {
        "events": [
            {
                "id": "x",
                "title": "t",
                "categories": [{"id": "drought"}],
                "geometry": [
                    {"type": "Point", "coordinates": [0, 0], "date": "2026-01-01T00:00:00Z"}
                ],
            }
        ]
    }
    with patch(
        "backend.sources.eonet.requests.get",
        return_value=_make_response(payload),
    ):
        events = eonet.fetch_eonet_events()
    assert events == []


# ---------------------------------------------------------------------------
# FIRMS
# ---------------------------------------------------------------------------


def test_firms_disabled_without_api_key() -> None:
    with patch("backend.sources.firms.config.NASA_FIRMS_KEY", None):
        events = firms.fetch_iberia_fires()
    assert events == []


def test_firms_parses_csv_rows() -> None:
    csv_body = (
        "latitude,longitude,acq_date,acq_time,confidence,frp\n"
        "41.1,2.0,2026-04-20,1230,h,12.5\n"
        "40.5,-3.7,2026-04-20,1400,n,5.0\n"
        "39.0,-1.0,2026-04-20,1500,l,0.0\n"  # low confidence, must be filtered
    )
    resp = MagicMock()
    resp.status_code = 200
    resp.text = csv_body
    resp.raise_for_status = MagicMock()

    with patch("backend.sources.firms.config.NASA_FIRMS_KEY", "fake-key"), patch(
        "backend.sources.firms.requests.get", return_value=resp
    ):
        events = firms.fetch_iberia_fires()

    assert len(events) == 2
    assert all(e.tipo == EventType.WILDFIRE_FIRMS for e in events)
    assert events[0].magnitud == pytest.approx(12.5)
