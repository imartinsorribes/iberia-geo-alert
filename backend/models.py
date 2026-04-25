"""Pydantic schemas shared by every source and by the HTTP layer."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, NonNegativeFloat


class EventType(str, Enum):
    """Kinds of natural events the dashboard understands."""

    EARTHQUAKE = "terremoto"
    WILDFIRE_EONET = "incendio"          # from NASA EONET (global, aggregated)
    WILDFIRE_FIRMS = "incendio_firms"    # from NASA FIRMS (Iberia, near-real-time)
    STORM = "tormenta"
    ICEBERG = "iceberg"
    VOLCANO = "volcan"
    OTHER = "otro"


class Event(BaseModel):
    """A single natural event rendered on the map."""

    id: str
    titulo: str = Field(..., description="Human-readable name / location.")
    tipo: EventType
    magnitud: float = Field(..., description="Magnitude when applicable; 0 otherwise.")
    fecha: int = Field(..., description="Unix milliseconds timestamp.")
    latitud: float
    longitud: float
    is_polygon: bool = False
    poligono: list[list[float]] | None = Field(
        default=None,
        description="Closed ring as a list of [lat, lon] pairs, if is_polygon.",
    )
    url: str | None = None


class EventsResponse(BaseModel):
    status: Literal["success", "degraded"] = "success"
    count: int
    data: list[Event]
    sources: dict[str, int] = Field(
        default_factory=dict,
        description="How many events contributed by each upstream source.",
    )


class AnalysisRequest(BaseModel):
    """Input for the on-demand Sentinel-2 NBR analysis."""

    latitud: float = Field(..., ge=-90, le=90)
    longitud: float = Field(..., ge=-180, le=180)


class BurnSeverity(str, Enum):
    HEALTHY = "Vegetación sana"
    LIGHT = "Quemado leve"
    MODERATE = "Quemado moderado"
    SEVERE = "Quemado severo"


class AnalysisResponse(BaseModel):
    """Output of the NBR computation + base64 PNG preview."""

    status: Literal["success", "error"]
    nbr_score: float | None = None
    severidad: BurnSeverity | None = None
    foto: str | None = Field(
        default=None,
        description="Base64-encoded PNG preview (`data:image/png;base64,...`).",
    )
    mensaje: str | None = None


class Health(BaseModel):
    status: Literal["ok", "degraded"] = "ok"
    firms_enabled: bool
    sentinel_enabled: bool
