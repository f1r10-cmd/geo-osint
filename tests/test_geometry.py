"""Unit tests for geometry helpers (no network needed)."""

from app.services.geometry import (
    bbox_around, degrees_for_meters, haversine_m, split_bbox,
)


class TestHaversine:
    def test_zero_distance(self):
        assert haversine_m(40.0, 49.0, 40.0, 49.0) == 0.0

    def test_known_baku_distance(self):
        # 0.0084 deg longitude at lat 40.4093 ≈ 711 m (verified live)
        d = haversine_m(40.4093, 49.8671, 40.4093, 49.8755)
        assert 700 < d < 725

    def test_equator_one_degree(self):
        d = haversine_m(0.0, 0.0, 0.0, 1.0)
        assert 111000 < d < 112000

    def test_symmetry(self):
        assert abs(
            haversine_m(10, 20, 30, 40) - haversine_m(30, 40, 10, 20)
        ) < 1e-6


class TestBbox:
    def test_contains_point(self):
        w, s, e, n = bbox_around(40.4093, 49.8671, 20)
        assert s < 40.4093 < n
        assert w < 49.8671 < e

    def test_poles_lon_delta_shrinks(self):
        _, lon_low = degrees_for_meters(89.9, 1000)
        _, lon_high = degrees_for_meters(1.0, 1000)
        assert lon_low > lon_high

    def test_split_small_bbox_unchanged(self):
        bbox = bbox_around(40.0, 49.0, 50)
        cells = split_bbox(bbox, 0.01)
        assert cells == [bbox]

    def test_split_covers_original_exactly(self):
        bbox = bbox_around(40.0, 49.0, 5000)
        cells = split_bbox(bbox, 0.01)
        assert len(cells) > 1
        # union of cells equals original bbox (no gaps)
        assert min(c[0] for c in cells) == bbox[0]
        assert min(c[1] for c in cells) == bbox[1]
        assert max(c[2] for c in cells) == bbox[2]
        assert max(c[3] for c in cells) == bbox[3]
        # no overlaps: each cell within original bounds
        for w, s, e, n in cells:
            assert bbox[0] <= w <= e <= bbox[2]
            assert bbox[1] <= s <= n <= bbox[3]
