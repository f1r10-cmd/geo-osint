"""Cross-provider deduplication by (source, id) and URL."""

from ..models.image import ImageResult


def deduplicate(items: list[ImageResult]) -> list[ImageResult]:
    by_id: dict[tuple[str, str], ImageResult] = {}
    by_url: dict[str, ImageResult] = {}
    duplicates = 0
    for item in items:
        key = (item.source, item.id)
        if key in by_id:
            duplicates += 1
            continue
        url = item.image_url or item.thumbnail_url
        if url and url in by_url:
            # Same URL from different sources: keep the first, count it.
            duplicates += 1
            continue
        by_id[key] = item
        if url:
            by_url[url] = item
    if duplicates:
        import logging
        logging.getLogger("geoimage.dedup").debug(
            "removed %d duplicates", duplicates
        )
    return list(by_id.values())
