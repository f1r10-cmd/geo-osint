"""Mapillary adapter (API v4).

Docs: https://www.mapillary.com/developer/api-documentation

Radius cap per docs: 100m for proximity search. Bbox mode is limited
to 0.01 square degrees; larger areas are subdivided by split_bbox().
"""

import asyncio
from datetime import datetime, timezone
from typing import Any, Optional

from ..config import settings
from ..models.image import ImageResult, ImageType, MetadataAccuracy
from ..services.geometry import bbox_around, split_bbox
from .base import GeoProvider

API_URL = "https://graph.mapillary.com/images"
MAX_BBOX_AREA_SQ_DEG = 0.01
FIELDS = (
    "id,geometry,computed_geometry,captured_at,thumb_1024_url,"
    "is_pano,compass_angle,sequence"
)


class MapillaryProvider(GeoProvider):
    name = "mapillary"
    label = "Mapillary"
    MAX_RADIUS = 100

    @property
    def enabled(self) -> bool:
        return bool(settings.mapillary_token)

    def provider_headers(self) -> dict[str, str]:
        # Token in the Authorization header, NOT in the query string.
        if settings.mapillary_token:
            return {"Authorization": f"OAuth {settings.mapillary_token}"}
        return {}

    async def search(self, lat, lon, radius_m, date_from=None, date_to=None):
        bbox = bbox_around(lat, lon, radius_m)
        cells = split_bbox(bbox, MAX_BBOX_AREA_SQ_DEG)

        tasks = [
            self._fetch_cell(cell, date_from, date_to) for cell in cells
        ]
        batches = await asyncio.gather(*tasks, return_exceptions=True)

        images: dict[str, ImageResult] = {}
        for batch in batches:
            if isinstance(batch, Exception):
                continue
            for item in batch:
                images.setdefault(item.id, item)
        return list(images.values())

    async def _fetch_cell(self, cell, date_from, date_to):
        west, south, east, north = cell
        params = {
            "fields": FIELDS,
            "bbox": f"{west},{south},{east},{north}",
            "limit": 2000,  # documented max per request
        }
        if date_from:
            params["start_captured_at"] = f"{date_from}T00:00:00Z"
        if date_to:
            params["end_captured_at"] = f"{date_to}T23:59:59Z"

        data = await self._get_json(API_URL, params=params)
        out = []
        for item in data.get("data", []):
            r = self._parse_item(item)
            if r is not None:
                out.append(r)
        return out

    def _parse_item(self, item: dict[str, Any]) -> Optional[ImageResult]:
        geom = item.get("computed_geometry") or item.get("geometry") or {}
        coords = geom.get("coordinates") or []
        if not item.get("id") or len(coords) < 2:
            return None
        x, y = coords[0], coords[1]

        captured = None
        if item.get("captured_at"):
            captured = datetime.fromtimestamp(
                item["captured_at"] / 1000, timezone.utc
            )

        seq = item.get("sequence")
        seq_id = seq.get("id") if isinstance(seq, dict) else None
        thumb = item.get("thumb_1024_url")

        return ImageResult(
            id=str(item["id"]),
            source=self.label,
            image_type=(
                ImageType.PANORAMA if item.get("is_pano")
                else ImageType.STREET
            ),
            title=f"Mapillary {item['id']}",
            latitude=y,
            longitude=x,
            captured_at=captured,
            heading=item.get("compass_angle"),
            image_url=thumb,  # highest public resolution via this field
            thumbnail_url=thumb,
            source_url=f"https://www.mapillary.com/app/?pKey={item['id']}",
            is_panorama=bool(item.get("is_pano")),
            sequence_id=seq_id,
            license="CC-BY-SA",
            attribution="Mapillary contributors",
            metadata_accuracy=MetadataAccuracy.EXACT,
        )
