"""USGS real-time earthquakes (≥ magnitude 2.5, last 24 h).

Feed documentation:
https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php
"""

from __future__ import annotations

import logging

import requests

from .. import config
from ..models import Event, EventType

logger = logging.getLogger(__name__)


def fetch_earthquakes() -> list[Event]:
    """Return every earthquake reported in the last 24 h (global, ≥ 2.5)."""

    try:
        response = requests.get(
            config.USGS_FEED_URL,
            timeout=config.REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except Exception as exc:  # broad on purpose: never let upstream kill the feed
        logger.warning("USGS feed fetch failed: %s", exc)
        return []

    events: list[Event] = []
    for feature in response.json().get("features", []):
        props = feature.get("properties", {})
        coords = feature.get("geometry", {}).get("coordinates", [0, 0])

        events.append(
            Event(
                id=feature.get("id", ""),
                titulo=props.get("place", "Unknown epicenter"),
                tipo=EventType.EARTHQUAKE,
                magnitud=float(props.get("mag") or 0.0),
                fecha=int(props.get("time", 0)),
                latitud=float(coords[1]),
                longitud=float(coords[0]),
                url=props.get("url"),
            )
        )

    return events
