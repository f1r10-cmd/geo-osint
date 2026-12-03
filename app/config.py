"""Application configuration loaded from environment / .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # reads .env from the working directory


def _opt(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _int_opt(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


class Settings:
    """Central configuration. Values marked None mean: provider disabled."""

    def __init__(self) -> None:
        # Contact information. Wikimedia's User-Agent policy requires a way
        # to reach the operator of an automated client.
        self.contact_url: str = _opt("CONTACT_URL")
        if not self.contact_url:
            # Sensible fallback so the app still runs without .env,
            # but the user is expected to set a real value for production.
            self.contact_url = "https://github.com/yourname/geoimage-finder"

        # Provider credentials (empty string => provider disabled).
        self.mapillary_token: str = _opt("MAPILLARY_TOKEN")
        self.flickr_api_key: str = _opt("FLICKR_API_KEY")

        # Server settings.
        self.host: str = _opt("HOST", "127.0.0.1")
        self.port: int = _int_opt("PORT", 8000)

        # Search behaviour.
        self.max_results_per_provider: int = _int_opt(
            "MAX_RESULTS_PER_PROVIDER", 500
        )
        self.request_timeout: float = float(
            _opt("REQUEST_TIMEOUT", "20.0")
        )
        self.cache_ttl_seconds: int = _int_opt("CACHE_TTL_SECONDS", 3600)

        # Wikimedia-compliant User-Agent built from contact info.
        # Policy: https://foundation.wikimedia.org/wiki/Policy:User-Agent_policy
        self.user_agent: str = (
            f"GeoImageFinder/2.0 ({self.contact_url}) httpx"
        )

        # SQLite cache / history database path (relative to project root).
        self.cache_db_path: Path = Path(
            _opt("CACHE_DB_PATH", "cache.db")
        )


settings = Settings()
