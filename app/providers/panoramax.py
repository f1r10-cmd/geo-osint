"""Panoramax adapter — open, federated street-level imagery (STAC API).

Docs:   https://docs.panoramax.fr/backend/api/api/
GitLab: https://gitlab.com/panoramax/server/api

The meta-catalog api.panoramax.xyz aggregates federated public instances.
STAC feature structure (verified live):
  feature.assets.{hd,sd,thumb}.href   — image URLs
  feature.collection                   — sequence (STAC collection) id
  properties.datetime                  — capture timestamp
  properties.view:azimuth              — camera heading in degrees
  properties.pers:interior_orientation  — FOV info (panorama hint)
  properties.exif                      — GPano metadata (panorama hint)
"""

from datetime import datetime
from typing import Any, Optional

from ..models.image import (
    ImageResult,
    ImageType,
    MetadataAccuracy,
)
from .base import GeoProvider

API_URL = "https://api.panoramax.xyz/api/search"


class PanoramaxProvider(GeoProvider):
    """Search the Panoramax meta-catalog (all public instances)."""

    name = "panoramax"
    label = "Panoramax"
    MAX_LIMIT = 100

    async def search(
        self,
        lat: float,
        lon: float,
        radius_m: float,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> list[ImageResult]:
        params: dict[str, Any] = {
            # place_position is "lon,lat" (GeoJSON axis order).
            "place_position": f"{lon},{lat}",
            "place_distance": f"0-{int(radius_m)}",
            "place_fov_tolerance": 180,
            "limit": self.MAX_LIMIT,
        }

        date_filter = self._date_range(date_from, date_to)
        if date_filter:
            params["date"] = date_filter

        data = await self._get_json(API_URL, params=params)

        results: dict[str, ImageResult] = {}
        for feature in data.get("features", []):
            item = self._parse_feature(feature)
            if item is not None:
                results.setdefault(item.id, item)

        return list(results.values())

    # ------------------------------------------------------------------ parse

    def _parse_feature(self, feature: dict[str, Any]) -> Optional[ImageResult]:
        fid = feature.get("id")
        coords = feature.get("geometry", {}).get("coordinates") or []
        if not fid or len(coords) < 2:
            return None
        x, y = coords[0], coords[1]

        props = feature.get("properties", {}) or {}
        assets = feature.get("assets", {}) or {}

        def asset_href(key: str) -> Optional[str]:
            a = assets.get(key)
            if isinstance(a, dict):
                return a.get("href")
            return None

        hd = asset_href("hd")
        sd = asset_href("sd")
        thumb = asset_href("thumb")

        is_pano = self._is_panoramic(props)

        captured = self._parse_ts(props.get("datetime"))
        heading = props.get("view:azimuth")

        return ImageResult(
            id=str(fid),
            source=self.label,
            image_type=(
                ImageType.PANORAMA if is_pano else ImageType.STREET
            ),
            title=f"Panoramax {fid}",
            latitude=y,
            longitude=x,
            captured_at=captured,
            heading=float(heading) if heading is not None else None,
            image_url=hd or sd or thumb,
            thumbnail_url=thumb or sd or hd,
            source_url=f"https://api.panoramax.xyz/api/items/{fid}/",
            is_panorama=is_pano,
            license=props.get("license"),
            sequence_id=str(feature.get("collection"))
            if feature.get("collection")
            else None,
            attribution=props.get("geovisio:producer"),
            metadata_accuracy=MetadataAccuracy.EXACT,
        )

    @staticmethod
    def _is_panoramic(props: dict[str, Any]) -> bool:
        """Panorama detection from verified property names.

        Checks (in order):
        1. exif.Xmp.GPano.ProjectionType spherical/equirectangular,
        2. explicit spherical camera flag,
        3. field_of_view >= 180 degrees.
        """
        exif = props.get("exif") or {}
        if isinstance(exif, dict):
            projection = str(
                exif.get("Xmp.GPano.ProjectionType", "")
            ).lower()
            if projection in ("equirectangular", "spherical"):
                return True

        if props.get("is_spherical") is True:
            return True

        interior = props.get("pers:interior_orientation") or {}
        try:
            if float(interior.get("field_of_view", 0)) >= 180:
                return True
        except (TypeError, ValueError):
            pass
        return False

    @staticmethod
    def _parse_ts(ts: Any) -> Optional[datetime]:
        if not ts:
            return None
        try:
            return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        except ValueError:
            return None

    @staticmethod
    def _date_range(
        date_from: Optional[str], date_to: Optional[str]
    ) -> Optional[str]:
        if not date_from and not date_to:
            return None
        lo = date_from or "1900-01-01"
        hi = date_to or "2100-12-31"
        return f"{lo}/{hi}"
