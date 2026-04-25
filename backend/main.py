"""FastAPI app that aggregates all natural-event sources and serves them
as a unified feed, plus an on-demand satellite analysis endpoint.

Run locally with:

    uvicorn backend.main:app --reload
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .models import (
    AnalysisRequest,
    AnalysisResponse,
    Event,
    EventsResponse,
    Health,
)
from .sources import eonet, firms, sentinel, usgs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("iberia-geo-alert")

app = FastAPI(
    title="Iberia Geo-Alert API",
    description=(
        "Real-time aggregator of natural events (USGS earthquakes + NASA EONET + "
        "NASA FIRMS) with on-demand Sentinel-2 NBR analysis over the Iberian "
        "Peninsula."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/api/events", response_model=EventsResponse, tags=["events"])
def list_events() -> EventsResponse:
    """Aggregate every source into a single, sorted-by-date event stream."""

    sources_output = {
        "usgs": usgs.fetch_earthquakes(),
        "eonet": eonet.fetch_eonet_events(),
        "firms": firms.fetch_iberia_fires(),
    }

    all_events: list[Event] = []
    for events in sources_output.values():
        all_events.extend(events)

    # Most recent first — makes the sidebar show fresh events at the top.
    all_events.sort(key=lambda e: e.fecha, reverse=True)

    return EventsResponse(
        status="success",
        count=len(all_events),
        data=all_events,
        sources={name: len(events) for name, events in sources_output.items()},
    )


@app.post("/api/analyze", response_model=AnalysisResponse, tags=["analysis"])
def analyze_point(req: AnalysisRequest) -> AnalysisResponse:
    """Run NBR analysis at a single lat/lon using Sentinel-2 imagery."""

    cfg = config.get_config()
    if not cfg.sentinel_enabled:
        raise HTTPException(
            status_code=503,
            detail=(
                "Sentinel Hub is not configured on this server. "
                "Set SH_CLIENT_ID and SH_CLIENT_SECRET to enable on-demand analysis."
            ),
        )

    logger.info("Satellite analysis requested at lat=%s lon=%s", req.latitud, req.longitud)
    return sentinel.analyze_nbr(req.latitud, req.longitud)


@app.get("/health", response_model=Health, tags=["infra"])
def health() -> Health:
    """Liveness probe reporting which optional sources are configured."""

    cfg = config.get_config()
    return Health(
        status="ok",
        firms_enabled=cfg.firms_enabled,
        sentinel_enabled=cfg.sentinel_enabled,
    )
