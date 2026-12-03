"""HTTP API routes."""

import logging
from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException, Query

from ..config import settings
from ..services.cache import _connect
from ..services.search import SearchService

logger = logging.getLogger("geoimage.api")
router = APIRouter()

KNOWN_SOURCES = [
    "panoramax", "wikimedia", "kartaview", "mapillary", "flickr",
    "openaerialmap", "earthsearch",
]


@router.get("/api/search")
async def search(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius: int = Query(20, ge=1, le=10000),
    date_from: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    date_to: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    sources: Optional[str] = Query(None, description="comma-separated provider names"),
    refresh: bool = Query(False, description="bypass cache"),
):
    src_list = None
    if sources:
        src_list = [s.strip() for s in sources.split(",") if s.strip()]
        unknown = set(src_list) - set(KNOWN_SOURCES)
        if unknown:
            raise HTTPException(400, f"unknown sources: {sorted(unknown)}")

    async with httpx.AsyncClient(follow_redirects=True) as client:
        service = SearchService(client)
        return await service.search(
            lat, lon, radius, date_from, date_to, src_list,
            use_cache=not refresh,
        )


@router.get("/api/sources")
async def list_sources():
    return {
        "sources": [
            {"name": "panoramax", "label": "Panoramax", "needs_key": False},
            {"name": "wikimedia", "label": "Wikimedia Commons", "needs_key": False},
            {"name": "kartaview", "label": "KartaView", "needs_key": False},
            {"name": "mapillary", "label": "Mapillary",
             "needs_key": True, "key_env": "MAPILLARY_TOKEN"},
            {"name": "flickr", "label": "Flickr",
             "needs_key": True, "key_env": "FLICKR_API_KEY"},
            {"name": "openaerialmap", "label": "OpenAerialMap", "needs_key": False},
            {"name": "earthsearch", "label": "Earth Search (Sentinel-2)", "needs_key": False},
        ]
    }


@router.get("/api/history")
async def history(limit: int = Query(50, ge=1, le=500)):
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT lat, lon, radius_m, created_at FROM search_history"
            " ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return {"history": [
            {"lat": r[0], "lon": r[1], "radius_m": r[2], "at": r[3]}
            for r in rows
        ]}
    finally:
        conn.close()


@router.get("/health")
async def health():
    return {"status": "ok", "service": "GeoImage Finder 2.0"}


# ---------------------------------------------------------------- settings

import os
import re
from pathlib import Path

from ..config import settings

ENV_PATH = Path(".env")


def _update_env_file(mapping: dict[str, str]) -> None:
    """Persist key=value pairs into .env, preserving other lines."""
    text = ENV_PATH.read_text() if ENV_PATH.exists() else ""
    for key, value in mapping.items():
        pattern = rf"(?m)^{re.escape(key)}=.*$"
        line = f"{key}={value}"
        if re.search(pattern, text):
            text = re.sub(pattern, line, text)
        else:
            text = text.rstrip("\n") + ("\n" if text else "") + line + "\n"
    ENV_PATH.write_text(text)


@router.get("/api/settings")
async def get_settings():
    """Report which credentials are configured (values never sent back)."""
    return {
        "mapillary_token_set": bool(settings.mapillary_token),
        "flickr_api_key_set": bool(settings.flickr_api_key),
        "contact_url": settings.contact_url,
    }


@router.post("/api/settings")
async def update_settings(body: dict):
    """Save credentials to .env AND apply them live (no restart needed).

    Empty string removes a credential. Only whitelisted keys accepted.
    """
    allowed = {"mapillary_token", "flickr_api_key", "contact_url"}
    updates = {
        k: str(v).strip()
        for k, v in body.items()
        if k in allowed and v is not None
    }
    if not updates:
        raise HTTPException(400, "no valid settings in request")

    # 1. live update on the singleton settings object
    if "mapillary_token" in updates:
        settings.mapillary_token = updates["mapillary_token"]
        os.environ["MAPILLARY_TOKEN"] = updates["mapillary_token"]
    if "flickr_api_key" in updates:
        settings.flickr_api_key = updates["flickr_api_key"]
        os.environ["FLICKR_API_KEY"] = updates["flickr_api_key"]
    if "contact_url" in updates:
        settings.contact_url = updates["contact_url"]
        os.environ["CONTACT_URL"] = updates["contact_url"]

    # 2. persist to .env for future restarts
    env_map = {
        "MAPILLARY_TOKEN": updates.get("mapillary_token", ""),
        "FLICKR_API_KEY": updates.get("flickr_api_key", ""),
        "CONTACT_URL": updates.get("contact_url", ""),
    }
    _update_env_file({k: v for k, v in env_map.items() if k in
                      {"MAPILLARY_TOKEN", "FLICKR_API_KEY", "CONTACT_URL"}
                      and v or updates.get(
                          {"MAPILLARY_TOKEN": "mapillary_token",
                           "FLICKR_API_KEY": "flickr_api_key",
                           "CONTACT_URL": "contact_url"}[k], "") is not None})

    return {
        "ok": True,
        "saved": list(updates.keys()),
        "state": {
            "mapillary_token_set": bool(settings.mapillary_token),
            "flickr_api_key_set": bool(settings.flickr_api_key),
            "contact_url": settings.contact_url,
        },
    }
