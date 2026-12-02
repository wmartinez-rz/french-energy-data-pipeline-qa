"""Unit tests for Pydantic v2 contracts (`Eco2MixRecord` and `RegionGeoFeature`)."""

from __future__ import annotations

import datetime as dt

import pytest
from pydantic import ValidationError

from ingest.models import Eco2MixRecord, RegionGeoFeature


def test_eco2mix_record_parses_real_odre_quirks() -> None:
    """Verify stringified numbers, 'ND' sentinels, timezone normalization, and extra fields."""
    raw_payload = {
        "code_insee_region": "84",
        "libelle_region": "Auvergne-Rhône-Alpes",
        "nature": "Données temps réel",
        "date": "2026-12-01",
        "heure": "18:00",
        "date_heure": "2026-12-01T18:00:00+01:00",
        "consommation": 8956,
        "eolien": 28,
        "solaire": 0,
        "pompage": "-1",
        "stockage_batterie": "ND",
        "destockage_batterie": "",
        "tco_eolien": "0.31",
        "column_68": None,  # Stray field observed in live ODRE API responses
    }

    record = Eco2MixRecord.model_validate(raw_payload)

    assert record.code_insee_region == "84"
    assert record.date == dt.date(2026, 12, 1)
    assert record.date_heure == dt.datetime(2026, 12, 1, 17, 0, tzinfo=dt.UTC)
    assert record.consommation == 8956.0
    assert record.pompage == -1.0
    assert record.stockage_batterie is None
    assert record.destockage_batterie is None
    assert record.tco_eolien == 0.31


def test_eco2mix_record_rejects_invalid_hour_format() -> None:
    """Ensure malformed `heure` fails validation early."""
    with pytest.raises(ValidationError):
        Eco2MixRecord.model_validate(
            {
                "code_insee_region": "11",
                "libelle_region": "Île-de-France",
                "date": "2026-12-01",
                "heure": "invalid",
                "date_heure": "2026-12-01T17:00:00+00:00",
            }
        )


def test_region_geo_feature_validates_polygon_and_serializes() -> None:
    """Verify valid GeoJSON Polygon passes and serializes cleanly."""
    feature = RegionGeoFeature(
        code_insee_region="76",
        nom_region="Occitanie",
        geometry={
            "type": "Polygon",
            "coordinates": [[[1.0, 43.0], [2.0, 43.0], [2.0, 44.0], [1.0, 43.0]]],
        },
    )

    assert feature.code_insee_region == "76"
    assert '"type":"Polygon"' in feature.geometry_json()


def test_region_geo_feature_rejects_point_geometry() -> None:
    """Regions must be Polygon or MultiPolygon, not Point."""
    with pytest.raises(ValidationError):
        RegionGeoFeature(
            code_insee_region="76",
            nom_region="Occitanie",
            geometry={"type": "Point", "coordinates": [1.44, 43.6]},
        )
