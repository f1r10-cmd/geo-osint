"""Search orchestrator: runs all enabled providers concurrently."""

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Optional

import httpx

from ..config import settings
from ..models.image import ImageResult, ProviderStatus
from ..services.deduplication import deduplicate
from .cache import get_cached, put_cached, record_search_history
from ..providers.base import GeoProvider, ProviderError
from ..providers.kartaview import KartaviewProvider
from ..providers.mapillary import MapillaryProvider
from ..providers.panoramax import PanoramaxProvider
from ..providers.wikimedia import WikimediaProvider
from ..providers.flickr import FlickrProvider
from ..providers.openaerialmap import OamProvider
from ..providers.earth_search import EarthSearchProvider

logger = logging.getLogger("geoimage.search")


def build_providers(client: httpx.AsyncClient) -> list[GeoProvider]:
    """Instantiate all providers; disabled ones are filtered in SearchService."""
    return [
        PanoramaxProvider(client),
        WikimediaProvider(client),
        KartaviewProvider(client),
        MapillaryProvider(client),
        FlickrProvider(client),
        OamProvider(client),
        EarthSearchProvider(client),
    ]


class SearchService:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def search(
        self,
        lat: float,
        lon: float,
        radius_m: int,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        sources: Optional[list[str]] = None,
        use_cache: bool = True,
    ) -> dict:
        cache_key = f"v2:{lat}:{lon}:{radius_m}:{date_from}:{date_to}:{sorted(sources or [])}"
        if use_cache:
            cached = get_cached(cache_key)
            if cached is not None:
                cached["cached"] = True
                return cached

        started = time.monotonic()
        providers = build_providers(self.client)
        if sources:
            providers = [p for p in providers if p.name in sources]

        tasks = []
        for p in providers:
            tasks.append(self._run_provider(p, lat, lon, radius_m, date_from, date_to))
        outcomes = await asyncio.gather(*tasks)

        statuses: dict[str, ProviderStatus] = {}
        all_results: list[ImageResult] = []
        for provider, (status, results) in zip(providers, outcomes):
            statuses[provider.name] = status
            all_results.extend(
                GeoProvider.filter_by_distance(results, lat, lon, radius_m)
            )

        results = deduplicate(all_results)
        results.sort(key=lambda r: (r.distance_m is None, r.distance_m or 0))

        payload = {
            "query": {
                "latitude": lat, "longitude": lon, "radius_m": radius_m,
                "date_from": date_from, "date_to": date_to,
            },
            "total": len(results),
            "duration_ms": int((time.monotonic() - started) * 1000),
            "searched_at": datetime.now(timezone.utc).isoformat(),
            "sources": {k: v.model_dump() for k, v in statuses.items()},
            "results": [r.model_dump(mode="json") for r in results],
        }
        if use_cache:
            put_cached(cache_key, payload)
            record_search_history(lat, lon, radius_m)
        return payload

    async def _run_provider(self, provider, lat, lon, radius_m, date_from, date_to):
        """Run one provider; NEVER let its failure break the others."""
        started = time.monotonic()
        if not provider.enabled:
            status = ProviderStatus(
                status="skipped",
                message="missing API key / disabled",
                duration_ms=0,
            )
            return status, []

        try:
            provider_timeout = (
                5.0 if provider.name == "wikimedia"
                else settings.request_timeout * 2
            )
            results = await asyncio.wait_for(
                provider.search(lat, lon, radius_m, date_from, date_to),
                timeout=provider_timeout,
            )
            status = ProviderStatus(
                status="ok",
                count=len(results),
                duration_ms=int((time.monotonic() - started) * 1000),
                truncated=(provider.name == "kartaview" and radius_m > 500),
                truncation_reason=(
                    f"KartaView radius capped at 500 m (requested {radius_m} m)"
                    if provider.name == "kartaview" and radius_m > 500
                    else None
                ),
            )
            return status, results
        except ProviderError as exc:
            logger.warning("provider %s failed: %s", provider.name, exc)
            status = ProviderStatus(
                status="error",
                message=str(exc)[:300],
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            return status, []
        except asyncio.TimeoutError:
            status = ProviderStatus(
                status="error",
                message="provider timeout",
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            return status, []
        except Exception as exc:  # graceful degradation
            logger.exception("provider %s crashed", provider.name)
            status = ProviderStatus(
                status="error",
                message=f"{type(exc).__name__}: {exc}"[:300],
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            return status, []
