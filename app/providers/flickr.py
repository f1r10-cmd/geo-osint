"""Flickr adapter — public photos by lat/lon/radius.

Docs: https://www.flickr.com/services/api/flickr.photos.search.html
API key: https://www.flickr.com/services/api/misc.api_keys.html

Register a free key at the URL above (non-commercial), then set
FLICKR_API_KEY in .env. Without a key the provider is skipped.
"""

from datetime import datetime
from typing import Any, Optional

from ..config import settings
from ..models.image import ImageResult, ImageType, MetadataAccuracy
from .base import GeoProvider

API_URL = "https://api.flickr.com/services/rest/"


def _build_url(server, photo_id, secret, size_suffix, ext="jpg"):
    return (
        f"https://live.staticflickr.com/{server}/{photo_id}_{secret}"
        f"_{size_suffix}.{ext}"
    )


class FlickrProvider(GeoProvider):
    name = "flickr"
    label = "Flickr"
    PAGE_SIZE = 100

    @property
    def enabled(self) -> bool:
        return bool(settings.flickr_api_key)

    async def search(self, lat, lon, radius_m, date_from=None, date_to=None):
        params: dict[str, Any] = {
            "method": "flickr.photos.search",
            "api_key": settings.flickr_api_key,
            "lat": lat,
            "lon": lon,
            "radius": round(radius_m / 1000, 4),  # km per docs
            "radius_units": "km",
            "per_page": self.PAGE_SIZE,
            "page": 1,
            "format": "json",
            "nojsoncallback": 1,
            "extras": "date_taken,date_upload,geo,license,url_t,url_m,url_l",
        }
        if date_from or date_to:
            params["min_taken_date"] = date_from or "1900-01-01"
            params["max_taken_date"] = date_to or "2100-12-31"

        data = await self._get_json(API_URL, params=params)

        page = data.get("photos", {})
        items = page.get("photo", []) or []

        results = []
        for it in items:
            r = self._parse_item(it)
            if r is not None:
                results.append(r)
        return results

    def _parse_item(self, it: dict[str, Any]) -> Optional[ImageResult]:
        if not it.get("id"):
            return None
        lat_s, lon_s = it.get("latitude"), it.get("longitude")
        if lat_s is None or lon_s is None:
            return None
        try:
            lat, lon = float(lat_s), float(lon_s)
        except ValueError:
            return None

        # License mapping: only 0..12 well-known codes, map to names.
        LICENSES = {
            0: "All Rights Reserved", 1: "CC BY-NC-SA 2.0",
            2: "CC BY-NC 2.0", 3: "CC BY-NC-ND 2.2", 4: "CC BY 2.0",
            5: "CC BY-SA 2.0", 6: "CC BY-ND 2.0", 7: "No known restrictions",
            8: "US Gov Work", 9: "CC0 1.0", 10: "Public Domain",
            11: "CC BY-NC-SA-ND", 12: "CC BY-ND 4.0",
        }
        license_id = it.get("license")
        license_name = LICENSES.get(int(license_id), None) if license_id is not None else None

        def parse_ts(s):
            if not s:
                return None
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                try:
                    return datetime.strptime(str(s), fmt)
                except ValueError:
                    pass
            return None

        return ImageResult(
            id=str(it["id"]),
            source=self.label,
            image_type=ImageType.PHOTO,
            title=it.get("title") or f"Flickr {it['id']}",
            latitude=lat,
            longitude=lon,
            captured_at=parse_ts(it.get("datetaken")),
            uploaded_at=parse_ts(it.get("dateupload")),
            image_url=it.get("url_l") or it.get("url_m"),
            thumbnail_url=it.get("url_t") or it.get("url_m"),
            source_url=f"https://www.flickr.com/photos/{it.get('owner', 'x')}/{it['id']}",
            license=license_name,
            attribution="Flickr user " + str(it.get("owner") or "?"),
            metadata_accuracy=MetadataAccuracy.APPROXIMATE,
        )
