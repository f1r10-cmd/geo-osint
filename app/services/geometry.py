"""Geographic helpers: Haversine distance and bounding-box math."""

import math

EARTH_RADIUS_M = 6371000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in meters between two WGS84 points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def degrees_for_meters(lat: float, radius_m: float) -> tuple[float, float]:
    """Return (lat_delta, lon_delta) in degrees covering `radius_m`.

    Simple equirectangular approximation, sufficient for bbox generation
    around a point. lat_delta is constant; lon_delta shrinks toward poles.
    """
    lat_delta = radius_m / 111320.0
    cos_lat = max(0.01, math.cos(math.radians(lat)))
    lon_delta = radius_m / (111320.0 * cos_lat)
    return lat_delta, lon_delta


def bbox_around(lat: float, lon: float, radius_m: float) -> tuple[float, float, float, float]:
    """(west, south, east, north) bbox covering a circle of radius_m."""
    lat_d, lon_d = degrees_for_meters(lat, radius_m)
    return (
        lon - lon_d,
        lat - lat_d,
        lon + lon_d,
        lat + lat_d,
    )


def split_bbox(
    bbox: tuple[float, float, float, float],
    max_area_sq_deg: float,
) -> list[tuple[float, float, float, float]]:
    """Subdivide a bbox so each cell stays under `max_area_sq_deg`.

    Returns an NxN grid (same order: west, south, east, north) covering
    the original bbox exactly, without overlaps or gaps.
    """
    west, south, east, north = bbox
    area = (east - west) * (north - south)
    if area <= max_area_sq_deg or max_area_sq_deg <= 0:
        return [bbox]

    grid = math.ceil(math.sqrt(area / max_area_sq_deg))
    grid = max(grid, 2)  # at least a 2x2 split forces subdivision
    cells = []
    width = (east - west) / grid
    height = (north - south) / grid
    for ix in range(grid):
        for iy in range(grid):
            cells.append((
                west + width * ix,
                south + height * iy,
                west + width * (ix + 1),
                south + height * (iy + 1),
            ))
    return cells
