"""Earth Search (AWS Open Data) adapter — satellite imagery via STAC.

Website: https://element84.com/earth-search
GitHub:  https://github.com/Element84/earth-search

Free public STAC API; some underlying assets live in
requester-pays buckets, so we only expose metadata + browse images
(thumbnails) which are directly accessible.
"""

from datetime import datetime
from typing import Any, Optional

from ..models.image import ImageResult, ImageType, MetadataAccuracy
from .base import GeoProvider

API_URL = "https://earth-search.aws.element84.com/v1/search"

# Sentinel-2 L2A collection: global, ~10m, free.
COLLECTION = "sentinel-2-l2a"


class EarthSearchProvider(GeoProvider):
    name = "earthsearch"
    label = "Earth Search (Sentinel-2)"

    async def search(self, lat, lon, radius_m, date_from=None, date_to=None):
        params: dict[str, Any] = {
            "collections": [COLLECTION],
            "intersects": {
                "type": "Point",
                "coordinates": [lon, lat],
            },
            "limit": 20,  # keep requests tiny — least cloudy scenes
            "query": {"eo:cloud_cover": {"lt": 30}},
            "sortby": [
                {"field": "properties.eo:cloud_cover", "direction": "asc"},
                {"field": "properties.datetime", "direction": "desc"},
            ],
        }
        if date_from or date_to:
            params["datetime"] = (
                f"{date_from or '2015-06-23'}T00:00:00Z/"
                f"{date_to or '2100-01-01'}T00:00:00Z"
            )

        data = await self._post_json(API_URL, json_body=params)
        results = []
        for feat in data.get("features", []):
            r = self._parse_feature(feat, lat, lon)
            if r:
                results.append(r)
        return results

    def _parse_feature(self, feat, lat, lon) -> Optional[ImageResult]:
        fid = feat.get("id")
        props = feat.get("properties") or {}
        if not fid:
            return None

        # Center of the scene footprint.
        geom = feat.get("geometry") or {}
        ring = (geom.get("coordinates") or [[[]]])[0]
        if not ring:
            return None
        xs = [c[0] for c in ring if len(c) >= 2]
        ys = [c[1] for c in ring if len(c) >= 2]
        if not xs:
            return None
        center_lat = sum(ys) / len(ys)
        center_lon = sum(xs) / len(xs)

        assets = feat.get("assets") or {}
        thumb = (assets.get("thumbnail") or {}).get("href")

        return ImageResult(
            id=str(fid),
            source=self.label,
            image_type=ImageType.SATELLITE,
            title=f"Sentinel-2 scene {fid}",
            latitude=center_lat,
            longitude=center_lon,
            captured_at=self._parse_date(props.get("datetime")),
            image_url=thumb,
            thumbnail_url=thumb,
            source_url=(feat.get("links") or [{}])[0].get("href"),
            license="Proprietary (ESA/Terms of use) — metadata CC-BY",
            attribution="Copernicus Sentinel-2, ESA",
            metadata_accuracy=MetadataAccuracy.APPROXIMATE,
            provider_metadata={
                "cloud_cover": props.get("eo:cloud_cover"),
                "grid:code": props.get("grid:code"),
            },
        )

    @staticmethod
    def _parse_date(s):
        if not s:
            return None
        try:
            return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        except ValueError:
            return None
