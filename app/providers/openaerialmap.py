"""OpenAerialMap adapter — open aerial/drone imagery (CC-BY 4.0).

Docs:   https://docs.imagery.hotosm.org/
GitHub: https://github.com/hotosm/OpenAerialMap

Imagery is served as GeoJSON FeatureCollections; we intersect a point
+ radius with each image's bbox geometrically (no API-side radius
support) using lat/lon deltas.
"""

from datetime import datetime
from typing import Any, Optional

from ..models.image import ImageResult, ImageType, MetadataAccuracy
from .base import GeoProvider

API_URL = "https://api.openaerialmap.org/meta"

class OamProvider(GeoProvider):
    name = "openaerialmap"
    label = "OpenAerialMap"

    async def search(self, lat, lon, radius_m, date_from=None, date_to=None):
        # Fetch up to 500 recent images around a loose bbox; then filter.
        from ..services.geometry import bbox_around
        # pad the query bbox by ~35% so the radius circle fits
        w, s, e, n = bbox_around(lat, lon, radius_m * 1.4)
        if e - w < 0.02:  # avoid zero-area bbox for tiny radii
            d = (0.02 - (e - w)) / 2
            w, e = w - d, e + d
        if n - s < 0.02:
            d = (0.02 - (n - s)) / 2
            s, n = s - d, n + d

        params: dict[str, Any] = {
            "bbox": f"{w},{s},{e},{n}",
            "limit": 500,
        }
        if date_from:
            params["from"] = date_from
        if date_to:
            params["to"] = date_to

        data = await self._get_json(API_URL, params=params)
        items = data.get("results") or data.get("features") or []
        results = []
        seen: set[str] = set()
        for feat in items:
            if isinstance(feat.get("properties"), dict):
                merged = {**feat, **feat["properties"]}
            else:
                merged = feat  # /meta returns flat objects
            r = self._parse_feature(merged, lat, lon, radius_m)
            if r and r.id not in seen:
                seen.add(r.id)
                results.append(r)
        return results

    def _parse_feature(self, props, lat, lon, radius_m) -> Optional[ImageResult]:
        fid = props.get("_id") or props.get("uuid") or props.get("id")
        if not fid:
            return None

        # Point-in-bbox check: does the search point fall in the image bbox?
        bbox = props.get("bbox")
        if not bbox or len(bbox) < 4:
            geom = props.get("geometry") or {}
            coords = geom.get("coordinates") or []
            if not coords or not coords[0]:
                return None
            ring = coords[0]
            xs = [c[0] for c in ring if len(c) >= 2]
            ys = [c[1] for c in ring if len(c) >= 2]
            if not xs:
                return None
            bbox = [min(xs), min(ys), max(xs), max(ys)]
        w, s, e, n = bbox

        # accept if search point (with small tolerance) is inside bbox
        tol = 0.001
        if not (w - tol <= lon <= e + tol and s - tol <= lat <= n + tol):
            return None

        from ..services.geometry import haversine_m
        center_lat = (s + n) / 2
        center_lon = (w + e) / 2
        # distance-to-center checked against a generous bound: the scene
        # diagonal/2; the orchestrator's exact circle filter finishes the job.
        dist = haversine_m(lat, lon, center_lat, center_lon)
        diag_half = haversine_m(s, w, n, e) / 2
        if dist > radius_m + diag_half:
            return None

        tms = props.get("tms") or ""
        image_url = tms if tms else None
        captured = self._parse_date(props.get("acquisition_start") or props.get("created"))

        return ImageResult(
            id=str(fid),
            source=self.label,
            image_type=ImageType.AERIAL,
            title=props.get("title") or f"OAM scene {fid}",
            latitude=center_lat,
            longitude=center_lon,
            captured_at=captured,
            image_url=image_url,
            thumbnail_url=None,
            source_url=f"https://map.openaerialmap.org/#/{center_lon}/{center_lat}/zoom",
            license="CC-BY 4.0",
            attribution=str(props.get("provider") or "OpenAerialMap contributor"),
            metadata_accuracy=MetadataAccuracy.APPROXIMATE,
            provider_metadata={
                "bbox": bbox,
                "acquisition_end": props.get("acquisition_end"),
                "gsd": props.get("gsd"),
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
