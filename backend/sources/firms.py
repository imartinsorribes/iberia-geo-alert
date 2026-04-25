"""NASA FIRMS — near-real-time active fire detection over the Iberian Peninsula.

Uses the VIIRS SNPP sensor at a 5-day lookback window. Only retains
detections with *nominal* (``n``) or *high* (``h``) confidence to keep
the signal-to-noise ratio acceptable.

Docs: https://firms.modaps.eosdis.nasa.gov/api/area/
"""

from __future__ import annotations

import csv
import logging
from datetime import datetime
from io import StringIO

import requests

from .. import config
from ..models import Event, EventType

logger = logging.getLogger(__name__)


def fetch_iberia_fires() -> list[Event]:
    """Fetch active-fire detections over the Iberian bounding box.

    Returns an empty list when no API key is configured so the caller can
    degrade gracefully instead of failing.
    """

    if not config.NASA_FIRMS_KEY:
        logger.info("FIRMS disabled: NASA_FIRMS_KEY not set")
        return []

    bbox = ",".join(str(x) for x in config.IBERIA_BBOX)
    url = (
        f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
        f"{config.NASA_FIRMS_KEY}/{config.FIRMS_SENSOR}/{bbox}/"
        f"{config.FIRMS_DAYS_BACK}"
    )

    try:
        response = requests.get(url, timeout=config.REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
    except Exception as exc:  # broad on purpose: never let upstream kill the feed
        logger.warning("FIRMS fetch failed: %s", exc)
        return []

    events: list[Event] = []
    reader = csv.DictReader(StringIO(response.text))

    for i, row in enumerate(reader, start=1):
        if row.get("confidence") not in {"n", "h"}:
            continue
        try:
            fecha_obj = datetime.strptime(
                f"{row['acq_date']} {row['acq_time']}", "%Y-%m-%d %H%M"
            )
            frp = float(row.get("frp") or 0.0)
            lat = float(row["latitude"])
            lon = float(row["longitude"])
        except (KeyError, ValueError):
            continue

        events.append(
            Event(
                id=f"iberia_fire_{i}",
                titulo="Foco térmico activo",
                tipo=EventType.WILDFIRE_FIRMS,
                magnitud=frp,  # Fire Radiative Power (MW)
                fecha=int(fecha_obj.timestamp() * 1000),
                latitud=lat,
                longitud=lon,
                url="https://firms.modaps.eosdis.nasa.gov/map/",
            )
        )

    return events
