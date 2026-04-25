"""NASA EONET — Earth Observatory Natural Event Tracker.

Aggregates open events from categories we care about (wildfires, severe
storms, sea ice, volcanoes) and normalises both point and polygon geometries
to the unified :class:`Event` shape the frontend expects.

Docs: https://eonet.gsfc.nasa.gov/docs/v3
"""

from __future__ import annotations

import logging
import time
from typing import Any

import requests

from .. import config
from ..models import Event, EventType

logger = logging.getLogger(__name__)


# NASA EONET category IDs → our internal event type
_CATEGORY_MAP: dict[str, EventType] = {
    "wildfires": EventType.WILDFIRE_EONET,
    "severeStorms": EventType.STORM,
    "seaIce": EventType.ICEBERG,
    "volcanoes": EventType.VOLCANO,
}


def fetch_eonet_events() -> list[Event]:
    """Fetch open NASA EONET events filtered to relevant categories."""

    try:
        response = requests.get(
            config.EONET_EVENTS_URL,
            timeout=config.REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except Exception as exc:  # broad on purpose: never let upstream kill the feed
        logger.warning("EONET fetch failed: %s", exc)
        return []

    events: list[Event] = []
    for raw in response.json().get("events", []):
        event = _parse_single(raw)
        if event is not None:
            events.append(event)

    return events


def _parse_single(raw: dict[str, Any]) -> Event | None:
    """Convert one EONET raw event into our Event model, or skip it."""

    categories = raw.get("categories", [])
    if not categories:
        return None

    category_id = categories[0].get("id", "")
    event_type = _CATEGORY_MAP.get(category_id)
    if event_type is None:
        return None

    geometries = raw.get("geometry", [])
    if not geometries:
        return None

    # EONET sends an ordered list; the last geometry is the most recent observation.
    latest = geometries[-1]
    geom_type = latest.get("type")
    coords = latest.get("coordinates")

    lat: float
    lon: float
    is_polygon = False
    polygon: list[list[float]] | None = None

    if geom_type == "Point":
        lon, lat = float(coords[0]), float(coords[1])
    elif geom_type == "Polygon":
        try:
            outer_ring = coords[0]
            lon, lat = float(outer_ring[0][0]), float(outer_ring[0][1])
            polygon = [[float(pt[1]), float(pt[0])] for pt in outer_ring]
            is_polygon = True
        except (IndexError, TypeError, ValueError):
            return None
    else:
        return None

    fecha_ms = _parse_timestamp_ms(latest.get("date"))

    # ``sources`` may be absent OR an empty list; both must collapse to None.
    sources_list = raw.get("sources") or []
    first_source = sources_list[0] if sources_list else {}
    url = (first_source or {}).get("url") if isinstance(first_source, dict) else None

    return Event(
        id=raw.get("id", ""),
        titulo=raw.get("title", "NASA EONET event"),
        tipo=event_type,
        magnitud=0.0,
        fecha=fecha_ms,
        latitud=lat,
        longitud=lon,
        is_polygon=is_polygon,
        poligono=polygon,
        url=url,
    )


def _parse_timestamp_ms(raw_date: str | None) -> int:
    """ISO-8601 → unix milliseconds; fall back to `now` on malformed input."""

    if not raw_date:
        return int(time.time() * 1000)
    try:
        struct_time = time.strptime(raw_date[:19], "%Y-%m-%dT%H:%M:%S")
        return int(time.mktime(struct_time) * 1000)
    except ValueError:
        return int(time.time() * 1000)
