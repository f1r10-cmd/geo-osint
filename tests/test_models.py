"""Schema tests: unified model behaviour."""

from datetime import datetime, timezone

from app.models.image import ImageResult, ImageType, MetadataAccuracy


class TestImageResult:
    def test_defaults_are_none_not_fabricated(self):
        r = ImageResult(id="1", source="s", latitude=1.0, longitude=2.0)
        assert r.captured_at is None
        assert r.uploaded_at is None
        assert r.license is None
        assert r.attribution is None
        assert r.heading is None
        assert r.sequence_id is None
        assert r.is_panorama is False
        assert r.image_type == ImageType.PHOTO
        assert r.metadata_accuracy == MetadataAccuracy.EXACT

    def test_serialization_roundtrip(self):
        r = ImageResult(
            id="1", source="s", latitude=1.0, longitude=2.0,
            captured_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
        )
        d = r.model_dump(mode="json")
        assert d["captured_at"].startswith("2020-01-01")
        r2 = ImageResult.model_validate(d)
        assert r2.id == r.id

    def test_provider_metadata_isolated(self):
        r1 = ImageResult(id="1", source="s", latitude=1, longitude=2)
        r2 = ImageResult(id="2", source="s", latitude=1, longitude=2)
        r1.provider_metadata["k"] = "v"
        assert "k" not in r2.provider_metadata
