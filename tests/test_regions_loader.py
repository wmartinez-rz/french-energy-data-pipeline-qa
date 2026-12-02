"""Unit tests for `RegionsGeoLoader` GeoJSON parsing and validation."""

from __future__ import annotations

import httpx
import pytest

from ingest.regions_loader import RegionsGeoLoader


def test_fetch_regions_parses_feature_collection() -> None:
    """Verify valid FeatureCollection returns validated RegionGeoFeature list."""
    geojson_payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"code": "76", "nom": "Occitanie"},
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [[[[1.0, 43.0], [2.0, 43.0], [2.0, 44.0], [1.0, 43.0]]]],
                },
            },
            {
                "type": "Feature",
                "properties": {"code": "11", "nom": "Île-de-France"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[2.0, 48.5], [2.8, 48.5], [2.8, 49.0], [2.0, 48.5]]],
                },
            },
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=geojson_payload)

    loader = RegionsGeoLoader(
        geojson_url="https://example.test/regions.geojson",
        backoff_base_seconds=0.0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    regions = loader.fetch_regions()

    assert len(regions) == 2
    assert {r.code_insee_region for r in regions} == {"76", "11"}


def test_fetch_regions_rejects_non_feature_collection() -> None:
    """Reject unexpected JSON payloads that are not a GeoJSON FeatureCollection."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"type": "GeometryCollection", "geometries": []})

    loader = RegionsGeoLoader(
        geojson_url="https://example.test/regions.geojson",
        backoff_base_seconds=0.0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    with pytest.raises(ValueError, match="FeatureCollection"):
        loader.fetch_regions()
