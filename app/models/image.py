"""Unified result schema shared by all image providers (adapters).

Every adapter MUST return instances of ImageResult. Metadata that a
provider does not supply must be None — never fabricated.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class ImageType(str, Enum):
    """Category of the discovered image. Used for frontend filters."""

    PHOTO = "photo"              # ordinary geotagged photograph
    STREET = "street"            # street-level photograph / sequence frame
    PANORAMA = "panorama"        # 360-degree panorama
    AERIAL = "aerial"            # aerial / drone imagery
    SATELLITE = "satellite"      # satellite imagery (never mixed with photos)


class MetadataAccuracy(str, Enum):
    """How precise the geographic location of the image is."""

    EXACT = "exact"              # camera GPS coordinates
    APPROXIMATE = "approximate"  # location of depicted subject, not camera
    UNKNOWN = "unknown"


class ImageResult(BaseModel):
    """One normalized image discovered near the search point."""

    # Identity.
    id: str
    source: str                                  # provider name
    image_type: ImageType = ImageType.PHOTO
    title: Optional[str] = None

    # Geography.
    latitude: float
    longitude: float
    distance_m: Optional[float] = None           # computed by Haversine
    heading: Optional[float] = None              # camera heading, degrees
    metadata_accuracy: MetadataAccuracy = MetadataAccuracy.EXACT

    # Dates (None if unknown — never fabricated).
    captured_at: Optional[datetime] = None
    uploaded_at: Optional[datetime] = None

    # URLs.
    image_url: Optional[str] = None               # best available resolution
    thumbnail_url: Optional[str] = None
    source_url: Optional[str] = None              # human-facing source page

    # Panorama / sequence metadata.
    is_panorama: bool = False
    sequence_id: Optional[str] = None

    # Attribution (required for open licenses).
    license: Optional[str] = None
    attribution: Optional[str] = None

    # Provider-specific extra data (e.g. page cursors, camera type).
    provider_metadata: dict[str, Any] = Field(default_factory=dict)


class ProviderStatus(BaseModel):
    """Execution status of one provider during a search."""

    status: str                                   # ok | error | skipped
    count: int = 0
    message: Optional[str] = None
    truncated: bool = False                       # API limit may hide results
    truncation_reason: Optional[str] = None
    duration_ms: Optional[int] = None
