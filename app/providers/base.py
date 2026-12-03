"""Abstract base class for all image provider adapters.

Concrete adapters implement only `search()` plus metadata properties.
Transport concerns (timeouts, retries with exponential backoff,
error normalisation, graceful degradation) live here once for everyone.
"""

import asyncio
import logging
import math
import time
from abc import ABC, abstractmethod
from typing import Any, Optional

import httpx

from ..config import settings
from ..models.image import ImageResult
from ..services.geometry import haversine_m

logger = logging.getLogger("geoimage.providers")

# Errors worth retrying: network hiccups and server overload.
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class ProviderError(Exception):
    """Permanent failure of a provider; surfaced without retry."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class GeoProvider(ABC):
    """Common lifecycle adapter for geospatial image sources."""

    #: Short slug used in logs and API filters, e.g. "mapillary".
    name: str = "base"

    #: Display name for the frontend, e.g. "Mapillary".
    label: str = "Base Provider"

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    # ---------------------------------------------------------------- helpers

    @property
    def enabled(self) -> bool:
        """False => provider skipped (e.g. missing API key)."""
        return True

    def provider_headers(self) -> dict[str, str]:
        """Extra HTTP headers for this provider only."""
        return {}

    def base_headers(self) -> dict[str, str]:
        headers = {"User-Agent": settings.user_agent}
        headers.update(self.provider_headers())
        return headers

    async def _get_json(
        self,
        url: str,
        params: Optional[dict[str, Any]] = None,
        max_retries: int = 3,
    ) -> Any:
        """GET with bounded exponential backoff on transient failures.

        403 and 401 are treated as permanent (permission / UA policy),
        never retried — per the project rules for Wikimedia.
        """
        last_error: Exception | None = None
        for attempt in range(max_retries):
            try:
                response = await self.client.get(
                    url,
                    params=params,
                    headers=self.base_headers(),
                    timeout=settings.request_timeout,
                )
                if response.status_code in RETRYABLE_STATUS_CODES:
                    last_error = ProviderError(
                        f"HTTP {response.status_code}",
                        status_code=response.status_code,
                    )
                elif response.status_code in (401, 403):
                    # Permission problem: never retry a 403.
                    raise ProviderError(
                        f"HTTP {response.status_code} (check auth/UA policy)",
                        status_code=response.status_code,
                    )
                elif response.status_code >= 400:
                    raise ProviderError(
                        f"HTTP {response.status_code}",
                        status_code=response.status_code,
                    )
                else:
                    return response.json()
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc

            # Exponential backoff, capped, no infinite loops.
            if attempt < max_retries - 1:
                delay = min(2 ** attempt, 8) + (time.monotonic() % 0.5)
                logger.debug(
                    "%s: retrying in %.1fs (%s)", self.name, delay, last_error
                )
                await asyncio.sleep(delay)

        raise ProviderError(
            f"transient failures exhausted: {last_error}"
        )

    async def _post_json(
        self,
        url: str,
        json_body: dict[str, Any],
        max_retries: int = 3,
    ) -> Any:
        """POST JSON with the same retry/backoff policy as _get_json."""
        last_error: Exception | None = None
        for attempt in range(max_retries):
            try:
                response = await self.client.post(
                    url,
                    json=json_body,
                    headers=self.base_headers(),
                    timeout=settings.request_timeout,
                )
                if response.status_code in RETRYABLE_STATUS_CODES:
                    last_error = ProviderError(
                        f"HTTP {response.status_code}",
                        status_code=response.status_code,
                    )
                elif response.status_code in (401, 403):
                    raise ProviderError(
                        f"HTTP {response.status_code} (check auth/UA policy)",
                        status_code=response.status_code,
                    )
                elif response.status_code >= 400:
                    raise ProviderError(
                        f"HTTP {response.status_code}: {response.text[:200]}",
                        status_code=response.status_code,
                    )
                else:
                    return response.json()
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
            if attempt < max_retries - 1:
                delay = min(2 ** attempt, 8)
                await asyncio.sleep(delay)
        raise ProviderError(f"transient failures exhausted: {last_error}")

    @staticmethod
    def filter_by_distance(
        items: list[ImageResult],
        lat: float,
        lon: float,
        radius_m: float,
    ) -> list[ImageResult]:
        """Compute Haversine distance and drop results outside the radius.

        Applied even when the provider already filters geographically,
        so box-shaped (bbox) provider results cannot leak outside the
        requested circle.
        """
        kept: list[ImageResult] = []
        for item in items:
            d = haversine_m(lat, lon, item.latitude, item.longitude)
            item.distance_m = round(d, 2)
            if d <= radius_m:
                kept.append(item)
        return kept

    # ---------------------------------------------------------------- abstract

    @abstractmethod
    async def search(
        self,
        lat: float,
        lon: float,
        radius_m: float,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> list[ImageResult]:
        """Return images near (lat, lon) within radius_m meters.

        Adapters MUST:
        - return ImageResult instances (missing metadata = None),
        - deduplicate by provider id,
        - let self.filter_by_distance run (the orchestrator calls it,
          but adapters may also call it themselves for early pruning).
        """
        raise NotImplementedError
