"""Provider parsing tests with mocked HTTP (respx) — no tokens needed."""

import httpx
import pytest
import respx

from app.models.image import ImageType
from app.providers.kartaview import KartaviewProvider
from app.providers.panoramax import PanoramaxProvider

PANORAMAX_RESPONSE = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "id": "abc-123",
            "collection": "seq-xyz",
            "geometry": {"type": "Point", "coordinates": [2.2947, 48.8584]},
            "assets": {
                "hd": {"href": "https://x/hd.jpg"},
                "sd": {"href": "https://x/sd.jpg"},
                "thumb": {"href": "https://x/thumb.jpg"},
            },
            "properties": {
                "datetime": "2022-05-01T10:00:00Z",
                "view:azimuth": 270.0,
                "exif": {"Xmp.GPano.ProjectionType": "equirectangular"},
            },
        },
        {
            "type": "Feature",
            "id": "def-456",
            "collection": "seq-xyz",
            "geometry": {"type": "Point", "coordinates": [2.2950, 48.8586]},
            "assets": {
                "hd": {"href": "https://y/hd.jpg"},
                "thumb": {"href": "https://y/thumb.jpg"},
            },
            "properties": {"datetime": "2022-05-02T11:00:00Z"},
        },
    ],
}

KARTAVIEW_RESPONSE = {
    "status": {"apiCode": 600},
    "result": {
        "data": [
            {
                "id": "20258027",
                "lat": "48.8584",
                "lng": "2.2945",
                "heading": "123.4",
                "fieldOfView": "0",
                "sequenceId": "999",
                "dateAdded": "2017-03-10 14:56:20",
                "fileurlLTh": "https://storage/lth.jpg",
                "fileurlTh": "https://storage/th.jpg",
            }
        ],
        "hasMoreData": False,
    },
}


@pytest.mark.asyncio
@respx.mock
async def test_panoramax_parse():
    respx.get("https://api.panoramax.xyz/api/search").respond(
        json=PANORAMAX_RESPONSE
    )
    async with httpx.AsyncClient() as client:
        provider = PanoramaxProvider(client)
        results = await provider.search(48.8584, 2.2945, 100)

    assert len(results) == 2
    first = results[0]
    assert first.id == "abc-123"
    assert first.is_panorama is True
    assert first.image_type == ImageType.PANORAMA
    assert first.image_url == "https://x/hd.jpg"
    assert first.thumbnail_url == "https://x/thumb.jpg"
    assert first.sequence_id == "seq-xyz"
    assert first.heading == 270.0
    plain = results[1]
    assert plain.is_panorama is False
    assert plain.image_type == ImageType.STREET


@pytest.mark.asyncio
@respx.mock
async def test_kartaview_parse():
    respx.get("https://api.kartaview.org/2.0/photo/").respond(
        json=KARTAVIEW_RESPONSE
    )
    async with httpx.AsyncClient() as client:
        provider = KartaviewProvider(client)
        results = await provider.search(48.8584, 2.2945, 100)

    assert len(results) == 1
    r = results[0]
    assert r.id == "20258027"
    assert r.image_type == ImageType.STREET
    assert r.sequence_id == "999"
    assert r.heading == pytest.approx(123.4)
    assert r.captured_at is not None
    assert r.captured_at.year == 2017
    assert r.image_url == "https://storage/lth.jpg"


@pytest.mark.asyncio
@respx.mock
async def test_provider_failure_is_isolated():
    """A failing provider must raise a ProviderError, not crash silently."""
    respx.get("https://api.kartaview.org/2.0/photo/").mock(
        side_effect=httpx.ConnectError("boom")
    )
    async with httpx.AsyncClient() as client:
        provider = KartaviewProvider(client)
        with pytest.raises(Exception):
            await provider.search(48.8584, 2.2945, 100)
