# GeoImage Finder

Free, open geolocation-based image search engine. Enter latitude, longitude
and a radius — the app queries multiple public geospatial image providers
concurrently and returns normalized, deduplicated results with real
Haversine distances.

## Providers

| Provider | Type | API key | Notes |
|---|---|---|---|
| Panoramax | street / 360° | no | meta-catalog covers all federated instances |
| Wikimedia Commons | photos | no | User-Agent policy compliant |
| KartaView | street | no | radius capped at 500 m by API |
| Mapillary | street / 360° | yes (free) | bbox subdivision for large radii |
| Flickr | photos | yes (free) | |
| OpenAerialMap | aerial | no | CC-BY 4.0 |
| Earth Search | satellite | no | Sentinel-2 via STAC |

## Setup (Fedora Linux)

    cd ~/geoimage-finder
    uv sync                     # install dependencies
    cp .env.example .env        # then edit .env

Set in `.env`:
- `CONTACT_URL` — your real project URL or email (required by Wikimedia
  User-Agent policy)
- `MAPILLARY_TOKEN` — free client token from
  https://www.mapillary.com/dashboard/developers (create app → copy
  Client Token, starts with `MLY|`)
- `FLICKR_API_KEY` — free key from
  https://www.flickr.com/services/api/misc.api_keys.html
  (Apply for a key → non-commercial)

## Run

    uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

Open: http://127.0.0.1:8000

## Tests

    uv run pytest tests/ -q          # unit + mocked providers (no keys)
    uv run pytest tests/ -q -m live  # optional live tests (add your own)

## API

    GET /api/search?lat=&lon=&radius=&date_from=&date_to=&sources=&refresh=
    GET /api/sources
    GET /api/history
    GET /health

## Troubleshooting

- **Wikimedia 403** → check `CONTACT_URL` in `.env` is a real URL/email.
- **Mapillary skipped** → `MAPILLARY_TOKEN` missing or invalid.
- **Slow first search** → TLS handshake per provider; later searches are
  cached in SQLite (`cache.db`, TTL 1 h).
- **KartaView zero results** → no imagery in that area (coverage is
  community-driven and uneven).

## Known limitations

- KartaView proximity search is capped at 500 m (`bb` form is restricted).
- Mapillary `bbox` requests are capped at 2000 images per sub-bbox.
- Wikimedia coordinates mark the *depicted subject* (approximate).
- Earth Search exposes browse thumbnails only (full scenes may be in
  requester-pays AWS buckets).
- Coverage is what the public APIs offer — not "every image on the internet".

## Licenses

- Mapillary/KartaView/Panoramax images: CC-BY-SA
- Wikimedia Commons: per-file (shown per result)
- OpenAerialMap: CC-BY 4.0
- Earth Search/Sentinel-2: ESA terms; metadata CC-BY
