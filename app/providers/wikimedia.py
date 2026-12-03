"""Wikimedia Commons adapter — geosearch + imageinfo.

API docs: https://commons.wikimedia.org/wiki/Commons:API/MediaWiki
Robot policy: https://foundation.wikimedia.org/wiki/Policy:User-Agent_policy

Two-step flow:
 1. list=geosearch (gscoord/gsradius) -> nearby file pages,
 2. titles -> prop=imageinfo for URLs, license, author, dates.
"""

import asyncio
from datetime import datetime
from typing import Any, Optional

from ..models.image import (
    ImageResult,
    ImageType,
    MetadataAccuracy,
)
from .base import GeoProvider

API_URL = "https://commons.wikimedia.org/w/api.php"
COMMONS_PAGE = "https://commons.wikimedia.org/wiki/"


class WikimediaProvider(GeoProvider):
    """Geosearch on Wikimedia Commons (namespace 6 = File:)."""

    name = "wikimedia"
    label = "Wikimedia Commons"

    # gsradius limits: 10..10000 meters. Clamp anything else.
    MIN_RADIUS = 10
    MAX_RADIUS = 10000
    PAGE_LIMIT = 500  # gslimit max for standard users is 500

    async def search(
        self,
        lat: float,
        lon: float,
        radius_m: float,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> list[ImageResult]:
        radius = min(max(self.MIN_RADIUS, int(radius_m)), self.MAX_RADIUS)

        nearby = await self._get_json(
            API_URL,
            params={
                "action": "query",
                "list": "geosearch",
                "gscoord": f"{lat}|{lon}",
                "gsradius": radius,
                "gsnamespace": 6,
                "gsprimary": "all",
                "gslimit": self.PAGE_LIMIT,
                "format": "json",
            },
        )
        pages = nearby.get("query", {}).get("geosearch", []) or []
        if not pages:
            return []

        # Keep the geosearch coordinates: coordinates of the file page,
        # which may be either the camera position or the depicted
        # object — we cannot tell, hence 'approximate' accuracy.
        coords: dict[str, tuple[float, float]] = {
            p["title"]: (float(p["lat"]), float(p["lon"])) for p in pages
        }
        titles = list(coords.keys())

        results: list[ImageResult] = []

        # imageinfo accepts up to 50 titles per request; fetch all
        # chunks CONCURRENTLY (Wikimedia allows parallel connections
        # from a well-identified client; 10 requests is modest).
        chunks = [
            titles[i : i + 50] for i in range(0, len(titles), 50)
        ]
        tasks = [
            self._get_json(
                API_URL,
                params={
                    "action": "query",
                    "titles": "|".join(chunk),
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata|timestamp",
                    "iiurlwidth": 800,
                    "format": "json",
                },
            )
            for chunk in chunks
        ]
        all_details = await asyncio.gather(*tasks)
        for details in all_details:
            results.extend(self._parse_details(details, coords))

        # Optional date project: filter on upload timestamp (the only
        # reliable date Commons exposes via imageinfo). captured_at
        # stays None unless the file itself states it.
        if date_from or date_to:
            results = self._apply_date_filter(results, date_from, date_to)

        # Deduplicate by page id.
        unique: dict[str, ImageResult] = {r.id: r for r in results}
        return list(unique.values())

    # ------------------------------------------------------------------ parse

    def _parse_details(
        self,
        details: dict[str, Any],
        coords: dict[str, tuple[float, float]],
    ) -> list[ImageResult]:
        out: list[ImageResult] = []
        for page in details.get("query", {}).get("pages", {}).values():
            title = page.get("title", "")
            info_list = page.get("imageinfo") or []
            if not info_list or title not in coords:
                continue
            info = info_list[0]
            lat, lon = coords[title]

            ext = info.get("extmetadata", {}) or {}

            def ext_txt(key: str) -> Optional[str]:
                v = ext.get(key, {})
                return v.get("value") if isinstance(v, dict) else None

            uploaded = self._iso(info.get("timestamp"))
            license_name = ext_txt("LicenseShortName")
            author = self._strip_html(ext_txt("Artist"))

            out.append(
                ImageResult(
                    id=str(page.get("pageid", title)),
                    source=self.label,
                    image_type=ImageType.PHOTO,
                    title=title.replace("File:", ""),
                    latitude=lat,
                    longitude=lon,
                    uploaded_at=uploaded,
                    image_url=info.get("url"),
                    thumbnail_url=info.get("thumburl") or info.get("url"),
                    source_url=(
                        COMMONS_PAGE
                        + title.replace(" ", "_")
                        if title
                        else None
                    ),
                    license=license_name,
                    attribution=author,
                    metadata_accuracy=MetadataAccuracy.APPROXIMATE,
                )
            )
        return out

    @staticmethod
    def _iso(ts: Any) -> Optional[datetime]:
        if not ts:
            return None
        try:
            return datetime.fromisoformat(str(ts))
        except ValueError:
            return None

    @staticmethod
    def _strip_html(html: Optional[str]) -> Optional[str]:
        if not html:
            return None
        import re

        text = re.sub(r"<[^>]+>", "", html)
        return text.strip() or None

    def _apply_date_filter(
        self, results: list[ImageResult], date_from: Any, date_to: Any
    ) -> list[ImageResult]:
        res = []
        for r in results:
            ts = r.uploaded_at or r.captured_at
            if not ts:
                continue
            if date_from and str(ts)[:10] < str(date_from)[:10]:
                continue
            if date_to and str(ts)[:10] > str(date_to)[:10]:
                continue
            res.append(r)
        return res
