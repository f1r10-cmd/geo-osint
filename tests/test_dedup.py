"""Unit tests for deduplication (no network needed)."""

from app.models.image import ImageResult, ImageType
from app.services.deduplication import deduplicate


def _item(source, id, url=None):
    return ImageResult(
        id=id, source=source, image_type=ImageType.PHOTO,
        latitude=1.0, longitude=1.0,
        image_url=url or f"https://x/{source}/{id}.jpg",
    )


class TestDeduplicate:
    def test_unique_kept(self):
        items = [_item("a", "1"), _item("b", "2")]
        assert len(deduplicate(items)) == 2

    def test_same_source_and_id_removed(self):
        items = [_item("a", "1"), _item("a", "1"), _item("a", "1")]
        assert len(deduplicate(items)) == 1

    def test_same_id_different_source_kept(self):
        items = [_item("a", "1"), _item("b", "1")]
        assert len(deduplicate(items)) == 2

    def test_same_url_removed(self):
        items = [_item("a", "1", "dup.jpg"), _item("b", "2", "dup.jpg")]
        assert len(deduplicate(items)) == 1

    def test_empty(self):
        assert deduplicate([]) == []
