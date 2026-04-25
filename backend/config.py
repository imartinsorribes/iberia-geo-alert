"""Runtime configuration.

All environment variables and static constants live here so the rest of
the code never reads `os.environ` directly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


# ---------------------------------------------------------------------------
# Credentials (optional — sources that require them self-disable if missing)
# ---------------------------------------------------------------------------

NASA_FIRMS_KEY: str | None = os.getenv("NASA_FIRMS_KEY")
SH_CLIENT_ID: str | None = os.getenv("SH_CLIENT_ID")
SH_CLIENT_SECRET: str | None = os.getenv("SH_CLIENT_SECRET")


# ---------------------------------------------------------------------------
# Server
# ---------------------------------------------------------------------------

HOST: str = os.getenv("HOST", "0.0.0.0")
PORT: int = int(os.getenv("PORT", "8000"))


# ---------------------------------------------------------------------------
# External endpoints
# ---------------------------------------------------------------------------

USGS_FEED_URL: str = (
    "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson"
)

EONET_EVENTS_URL: str = "https://eonet.gsfc.nasa.gov/api/v3/events?status=open"

# NASA FIRMS NRT (Near-Real-Time) API — VIIRS SNPP sensor, last 5 days
FIRMS_SENSOR: str = "VIIRS_SNPP_NRT"
FIRMS_DAYS_BACK: int = 5


# ---------------------------------------------------------------------------
# Geography
# ---------------------------------------------------------------------------

# Iberian Peninsula bounding box, used by NASA FIRMS and Sentinel Hub calls.
# Format: (west, south, east, north) in WGS84 degrees.
IBERIA_BBOX: tuple[float, float, float, float] = (-9.6, 35.9, 3.4, 43.8)


# ---------------------------------------------------------------------------
# HTTP settings
# ---------------------------------------------------------------------------

REQUEST_TIMEOUT_SECONDS: int = 15


# ---------------------------------------------------------------------------
# Convenience container
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Config:
    """Immutable snapshot of the current configuration."""

    nasa_firms_key: str | None = NASA_FIRMS_KEY
    sh_client_id: str | None = SH_CLIENT_ID
    sh_client_secret: str | None = SH_CLIENT_SECRET
    host: str = HOST
    port: int = PORT

    @property
    def firms_enabled(self) -> bool:
        return bool(self.nasa_firms_key)

    @property
    def sentinel_enabled(self) -> bool:
        return bool(self.sh_client_id and self.sh_client_secret)


def get_config() -> Config:
    """Return a fresh immutable config snapshot."""

    return Config()
