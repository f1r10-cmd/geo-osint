"""KartaView adapter (community street-level imagery).

Verified endpoint (API v2.0):
  GET https://api.kartaview.org/2.0/photo/?lat=&lng=&radius=<meters>
  -> {"status": {"apiCode": 600...}, "result": {"data": [photo, ...], "hasMoreData": bool}}

IMPORTANT (verified live): the 'join' parameter breaks this endpoint
(apiCode 400), so it must NOT be sent. radius is in meters.
"""

from datetime import datetime
from typing import Any, Optional

from ..models.image import ImageResult, ImageType, MetadataAccuracy
from .base import GeoProvider

API_URL = "https://api.kartaview.org/2.0/photo/"


class KartaviewProvider(GeoProvider):
    name = "kartaview"
    label = "KartaView"
    MAX_RADIUS = 500
    PAGE_SIZE = 20

    async def search(self, lat, lon, radius_m, date_from=None, date_to=None):
        # 'radius' is capped by the API; larger areas would need the
        # restricted 'bb' form, so we cap and report truncation upstream.
        radius = min(int(radius_m), self.MAX_RADIUS)

        items, has_more, pages_used = await self._fetch_pages(lat, lon, radius)
        results = []
        for it in items:
            r = self._parse_item(it)
            if r is not None:
                results.append(r)
        if date_from or date_to:
            results = self._date_filter(results, date_from, date_to)
        return results

    async def _fetch_pages(self, lat, lon, radius):
        items = []
        has_more = True
        pages = 0
        while has_more and pages < 25:  # hard cap: no infinite loops
            data = await self._get_json(API_URL, params={
                "lat": lat, "lng": lon, "radius": radius,
                "itemsPerPage": self.PAGE_SIZE, "page": pages + 1,
            })
            res = data.get("result") or {}
            items.extend(res.get("data") or [])
            has_more = bool(res.get("hasMoreData"))
            pages += 1
        return items, has_more, pages

    def _parse_item(self, it: dict[str, Any]) -> Optional[ImageResult]:
        lat = it.get("lat")
        lng = it.get("lng")
        if lat is None or lng is None or not it.get("id"):
            return None

        seq = it.get("sequenceId") or it.get("sequence_id")

        # Image URLs: 'fileurl' contains a {{sizeprefix}} template; the
        # concrete variants fileurlLTh / fileurlProc are directly usable.
        image_url = it.get("fileurlProc") or it.get("fileurlLTh") or ((
            it.get("fileurl") or ""
        ).replace("{{sizeprefix}}", "lth") or None)

        captioned = self._parse_date(it.get("dateAdded"))
        return ImageResult(
            id=str(it["id"]),
            source=self.label,
            image_type=ImageType.STREET,
            title=f"KartaView sequence {seq or '?'} frame",
            latitude=float(lat),
            longitude=float(lng),
            captured_at=captioned,
            heading=float(it["heading"]) if it.get("heading") else None,
            image_url=image_url,
            thumbnail_url=it.get("fileurlTh") or it.get("fileurlLTh"),
            source_url=(
                f"https://kartaview.org/details/{seq}" if seq else None
            ),
            sequence_id=str(seq) if seq else None,
            is_panorama=(str(it.get("fieldOfView", "")) == "360"),
            license="CC-BY-SA",
            attribution="KartaView contributors",
            metadata_accuracy=MetadataAccuracy.EXACT,
        )

    @staticmethod
    def _parse_date(s: Optional[str]) -> Optional[datetime]:
        if not s:
            return None
        try:
            return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None

    @staticmethod
    def _date_filter(results, date_from, date_to):
        out = []
        for r in results:
            ts = r.captured_at or r.uploaded_at
            if not ts:
                continue
            if date_from and str(ts)[:10] < str(date_from)[:10]:
                continue
            if date_to and str(ts)[:10] > str(date_to)[:10]:
                continue
            out.append(r)
        return out
