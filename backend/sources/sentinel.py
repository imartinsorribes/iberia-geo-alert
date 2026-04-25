"""On-demand Sentinel-2 NBR analysis around a single point.

Workflow
--------

1. Build a small bounding box centred on ``(lat, lon)``.
2. Ask Sentinel Hub for the last 30 days worth of Sentinel-2 L2A imagery
   on bands B12 (SWIR), B08 (NIR) and B04 (Red) — a burn-signature combo.
3. Compute the Normalised Burn Ratio:

       NBR = (NIR − SWIR) / (NIR + SWIR)

   Averaged across the scene, NBR approximates how "burned" the area is.
4. Normalise the raw float image to 8-bit, encode as PNG base64 and
   return it alongside the score so the frontend can display both.

References
----------
* Key & Benson (2006) *Landscape Assessment: Ground measure of severity,
  the Composite Burn Index (CBI)*.
* Sentinel Hub evalscript docs:
  https://docs.sentinel-hub.com/api/latest/evalscript/v3/
"""

from __future__ import annotations

import base64
import logging
from datetime import datetime, timedelta
from io import BytesIO

import numpy as np
from PIL import Image
from sentinelhub import (
    BBox,
    CRS,
    DataCollection,
    MimeType,
    SentinelHubRequest,
    SHConfig,
)

from .. import config
from ..models import AnalysisResponse, BurnSeverity

logger = logging.getLogger(__name__)


# Approximate half-side in degrees for the analysis bounding box.
# 0.015° ≈ 1.5 km, enough to see a medium-sized burn scar without losing
# per-pixel detail on 10 m imagery.
_AOI_HALF_DEG: float = 0.015

# Sentinel-2 evalscript that returns the three bands we need as FLOAT32.
_EVALSCRIPT: str = """
function setup() {
    return {
        input: ["B12", "B08", "B04"],
        output: { bands: 3, sampleType: "FLOAT32" }
    };
}
function evaluatePixel(samples) {
    return [2.5 * samples.B12, 2.5 * samples.B08, 2.5 * samples.B04];
}
"""


def analyze_nbr(lat: float, lon: float, lookback_days: int = 30) -> AnalysisResponse:
    """Compute an NBR score for a point, returning the score + preview image."""

    sh_config = _build_sh_config()
    if sh_config is None:
        return AnalysisResponse(
            status="error",
            mensaje="Sentinel Hub credentials not configured.",
        )

    bbox = BBox(
        bbox=[
            lon - _AOI_HALF_DEG,
            lat - _AOI_HALF_DEG,
            lon + _AOI_HALF_DEG,
            lat + _AOI_HALF_DEG,
        ],
        crs=CRS.WGS84,
    )

    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - timedelta(days=lookback_days)).strftime("%Y-%m-%d")

    request = SentinelHubRequest(
        evalscript=_EVALSCRIPT,
        input_data=[
            SentinelHubRequest.input_data(
                data_collection=DataCollection.SENTINEL2_L2A,
                time_interval=(start_date, end_date),
            )
        ],
        responses=[SentinelHubRequest.output_response("default", MimeType.TIFF)],
        bbox=bbox,
        config=sh_config,
    )

    try:
        response_data = request.get_data()
    except Exception as exc:  # SentinelHub raises its own hierarchy
        logger.warning("Sentinel Hub request failed: %s", exc)
        return AnalysisResponse(
            status="error",
            mensaje=f"Upstream error: {exc}",
        )

    if not response_data:
        return AnalysisResponse(
            status="error",
            mensaje="No imagery available (cloud cover or out of range).",
        )

    image_matrix = response_data[0]  # shape (H, W, 3)
    nbr_score, severity = _compute_nbr(image_matrix)
    preview = _encode_preview_png(image_matrix)

    return AnalysisResponse(
        status="success",
        nbr_score=round(nbr_score, 3),
        severidad=severity,
        foto=preview,
    )


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------


def _build_sh_config() -> SHConfig | None:
    """Initialise `SHConfig` only if both credentials are present."""

    if not (config.SH_CLIENT_ID and config.SH_CLIENT_SECRET):
        return None
    sh_config = SHConfig()
    sh_config.sh_client_id = config.SH_CLIENT_ID
    sh_config.sh_client_secret = config.SH_CLIENT_SECRET
    return sh_config


def _compute_nbr(image_matrix: np.ndarray) -> tuple[float, BurnSeverity]:
    """Compute the scene-averaged NBR and classify burn severity.

    The evalscript returns bands in the order SWIR, NIR, Red.
    """

    swir = image_matrix[:, :, 0]
    nir = image_matrix[:, :, 1]

    with np.errstate(divide="ignore", invalid="ignore"):
        nbr = (nir - swir) / (nir + swir)
        nbr[~np.isfinite(nbr)] = 0.0

    nbr_mean = float(np.mean(nbr))
    return nbr_mean, _classify(nbr_mean)


def _classify(nbr_score: float) -> BurnSeverity:
    """Map the continuous NBR score to a human-friendly severity bucket."""

    if nbr_score < -0.1:
        return BurnSeverity.SEVERE
    if nbr_score < 0.1:
        return BurnSeverity.MODERATE
    if nbr_score < 0.25:
        return BurnSeverity.LIGHT
    return BurnSeverity.HEALTHY


def _encode_preview_png(image_matrix: np.ndarray) -> str:
    """Clamp FLOAT32 imagery to 8-bit and return a base64 data URI."""

    img_8bit = np.clip(image_matrix * 255, 0, 255).astype("uint8")
    img_pil = Image.fromarray(img_8bit)

    buffered = BytesIO()
    img_pil.save(buffered, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffered.getvalue()).decode()
