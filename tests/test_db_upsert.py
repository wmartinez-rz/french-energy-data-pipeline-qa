"""Unit tests for idempotent UPSERT preparation and SQL execution helpers."""

from __future__ import annotations

from typing import Any

from ingest.db import (
    UPSERT_ECO2MIX_SQL,
    UPSERT_REGIONS_GEO_SQL,
    deduplicate_eco2mix_records,
    upsert_eco2mix_records,
    upsert_regions_geo,
)
from ingest.models import Eco2MixRecord, RegionGeoFeature


class FakeCursor:
    """Minimal psycopg cursor double recording `executemany` invocations."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[Any]]] = []

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def executemany(self, sql: str, params_seq: list[Any]) -> None:
        self.calls.append((sql, list(params_seq)))


class FakeConnection:
    """Minimal psycopg connection double tracking commits."""

    def __init__(self) -> None:
        self.cursor_obj = FakeCursor()
        self.committed = False

    def cursor(self) -> FakeCursor:
        return self.cursor_obj

    def commit(self) -> None:
        self.committed = True


def _make_record(region: str, eolien: float) -> Eco2MixRecord:
    return Eco2MixRecord.model_validate(
        {
            "code_insee_region": region,
            "libelle_region": "Occitanie",
            "nature": "Données temps réel",
            "date": "2026-12-01",
            "heure": "12:00",
            "date_heure": "2026-12-01T11:00:00+00:00",
            "consommation": 5000,
            "eolien": eolien,
            "solaire": 400,
        }
    )


def test_deduplicate_eco2mix_records_keeps_latest_value() -> None:
    """Duplicate natural keys within a single batch keep the last value to prevent PG errors."""
    first = _make_record("76", eolien=100.0)
    updated = _make_record("76", eolien=150.0)

    deduped = deduplicate_eco2mix_records([first, updated])

    assert len(deduped) == 1
    assert deduped[0].eolien == 150.0


def test_upsert_eco2mix_records_batches_and_commits() -> None:
    """Verify UPSERT uses ON CONFLICT DO UPDATE, splits batches, and commits."""
    conn = FakeConnection()
    records = [_make_record("76", 100.0), _make_record("44", 200.0), _make_record("11", 50.0)]

    count = upsert_eco2mix_records(conn, records, batch_size=2)  # type: ignore[arg-type]

    assert count == 3
    assert conn.committed is True
    assert len(conn.cursor_obj.calls) == 2
    assert conn.cursor_obj.calls[0][0] == UPSERT_ECO2MIX_SQL
    assert "ON CONFLICT (code_insee_region, date_heure) DO UPDATE" in UPSERT_ECO2MIX_SQL
    assert len(conn.cursor_obj.calls[0][1]) == 2
    assert len(conn.cursor_obj.calls[1][1]) == 1


def test_upsert_regions_geo_uses_postgis_srid_4326() -> None:
    """Verify region UPSERT converts GeoJSON into MultiPolygon EPSG:4326."""
    conn = FakeConnection()
    region = RegionGeoFeature(
        code_insee_region="76",
        nom_region="Occitanie",
        geometry={
            "type": "Polygon",
            "coordinates": [[[1.0, 43.0], [2.0, 43.0], [2.0, 44.0], [1.0, 43.0]]],
        },
    )

    count = upsert_regions_geo(conn, [region])  # type: ignore[arg-type]

    assert count == 1
    assert conn.committed is True
    assert "ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)" in UPSERT_REGIONS_GEO_SQL
    assert "ON CONFLICT (code_insee_region) DO UPDATE" in UPSERT_REGIONS_GEO_SQL
