"""API-level tests with httpx TestClient against the FastAPI app."""

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


class TestValidation:
    def test_lat_out_of_range(self):
        r = client.get("/api/search", params={"lat": 95, "lon": 0, "radius": 20})
        assert r.status_code == 422

    def test_lon_out_of_range(self):
        r = client.get("/api/search", params={"lat": 0, "lon": 200, "radius": 20})
        assert r.status_code == 422

    def test_radius_out_of_range(self):
        r = client.get("/api/search", params={"lat": 0, "lon": 0, "radius": 0})
        assert r.status_code == 422

    def test_bad_date_format(self):
        r = client.get("/api/search", params={
            "lat": 0, "lon": 0, "radius": 20, "date_from": "01-2024-05",
        })
        assert r.status_code == 422

    def test_unknown_source(self):
        r = client.get("/api/search", params={
            "lat": 0, "lon": 0, "radius": 20, "sources": "nope",
        })
        assert r.status_code == 400

    def test_health(self):
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"
