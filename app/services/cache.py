"""SQLite response cache: repeated identical queries hit the local DB."""

import json
import sqlite3
import time
from pathlib import Path

from ..config import settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS search_cache (
    cache_key TEXT PRIMARY KEY,
    created_at REAL NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS search_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lat REAL NOT NULL, lon REAL NOT NULL, radius_m INTEGER NOT NULL,
    created_at REAL NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.cache_db_path)
    conn.executescript(_SCHEMA)
    return conn


def get_cached(key: str) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT created_at, payload FROM search_cache WHERE cache_key=?",
            (key,),
        ).fetchone()
        if not row:
            return None
        created, payload = row
        if time.time() - created > settings.cache_ttl_seconds:
            return None
        return json.loads(payload)
    finally:
        conn.close()


def put_cached(key: str, payload: dict) -> None:
    conn = _connect()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO search_cache VALUES (?, ?, ?)",
            (key, time.time(), json.dumps(payload, default=str)),
        )
        conn.commit()
    finally:
        conn.close()


def record_search_history(lat: float, lon: float, radius_m: int) -> None:
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO search_history (lat, lon, radius_m, created_at)"
            " VALUES (?, ?, ?, ?)",
            (lat, lon, radius_m, time.time()),
        )
        conn.commit()
    finally:
        conn.close()
