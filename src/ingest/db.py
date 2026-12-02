"""PostgreSQL / PostGIS schema DDL and idempotent UPSERT helpers for the `raw` layer."""

from __future__ import annotations

import logging
from collections.abc import Iterable

import psycopg

from ingest.models import Eco2MixRecord, RegionGeoFeature

logger = logging.getLogger(__name__)

RAW_DDL_STATEMENTS: tuple[str, ...] = (
    "CREATE EXTENSION IF NOT EXISTS postgis;",
    "CREATE SCHEMA IF NOT EXISTS raw;",
    "CREATE SCHEMA IF NOT EXISTS staging;",
    "CREATE SCHEMA IF NOT EXISTS marts;",
    """
    CREATE TABLE IF NOT EXISTS raw.eco2mix_regional (
        code_insee_region   TEXT NOT NULL,
        libelle_region      TEXT NOT NULL,
        nature              TEXT,
        date_mesure         DATE NOT NULL,
        heure_mesure        TEXT NOT NULL,
        date_heure          TIMESTAMPTZ NOT NULL,
        consommation        DOUBLE PRECISION,
        thermique           DOUBLE PRECISION,
        nucleaire           DOUBLE PRECISION,
        eolien              DOUBLE PRECISION,
        solaire             DOUBLE PRECISION,
        hydraulique         DOUBLE PRECISION,
        pompage             DOUBLE PRECISION,
        bioenergies         DOUBLE PRECISION,
        ech_physiques       DOUBLE PRECISION,
        stockage_batterie   DOUBLE PRECISION,
        destockage_batterie DOUBLE PRECISION,
        tco_eolien          DOUBLE PRECISION,
        tco_solaire         DOUBLE PRECISION,
        tch_eolien          DOUBLE PRECISION,
        tch_solaire         DOUBLE PRECISION,
        ingested_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (code_insee_region, date_heure)
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_raw_eco2mix_date_heure
        ON raw.eco2mix_regional (date_heure DESC);
    """,
    """
    CREATE TABLE IF NOT EXISTS raw.fr_regions_geo (
        code_insee_region   TEXT PRIMARY KEY,
        nom_region          TEXT NOT NULL,
        geom                geometry(MultiPolygon, 4326) NOT NULL,
        ingested_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_raw_fr_regions_geo_geom
        ON raw.fr_regions_geo USING GIST (geom);
    """,
)

UPSERT_ECO2MIX_SQL = """
INSERT INTO raw.eco2mix_regional (
    code_insee_region,
    libelle_region,
    nature,
    date_mesure,
    heure_mesure,
    date_heure,
    consommation,
    thermique,
    nucleaire,
    eolien,
    solaire,
    hydraulique,
    pompage,
    bioenergies,
    ech_physiques,
    stockage_batterie,
    destockage_batterie,
    tco_eolien,
    tco_solaire,
    tch_eolien,
    tch_solaire,
    ingested_at
)
VALUES (
    %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s,
    NOW()
)
ON CONFLICT (code_insee_region, date_heure) DO UPDATE SET
    libelle_region      = EXCLUDED.libelle_region,
    nature              = EXCLUDED.nature,
    date_mesure         = EXCLUDED.date_mesure,
    heure_mesure        = EXCLUDED.heure_mesure,
    consommation        = EXCLUDED.consommation,
    thermique           = EXCLUDED.thermique,
    nucleaire           = EXCLUDED.nucleaire,
    eolien              = EXCLUDED.eolien,
    solaire             = EXCLUDED.solaire,
    hydraulique         = EXCLUDED.hydraulique,
    pompage             = EXCLUDED.pompage,
    bioenergies         = EXCLUDED.bioenergies,
    ech_physiques       = EXCLUDED.ech_physiques,
    stockage_batterie   = EXCLUDED.stockage_batterie,
    destockage_batterie = EXCLUDED.destockage_batterie,
    tco_eolien          = EXCLUDED.tco_eolien,
    tco_solaire         = EXCLUDED.tco_solaire,
    tch_eolien          = EXCLUDED.tch_eolien,
    tch_solaire         = EXCLUDED.tch_solaire,
    ingested_at         = NOW();
"""

UPSERT_REGIONS_GEO_SQL = """
INSERT INTO raw.fr_regions_geo (
    code_insee_region,
    nom_region,
    geom,
    ingested_at
)
VALUES (
    %s,
    %s,
    ST_Multi(ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))),
    NOW()
)
ON CONFLICT (code_insee_region) DO UPDATE SET
    nom_region  = EXCLUDED.nom_region,
    geom        = EXCLUDED.geom,
    ingested_at = NOW();
"""


def deduplicate_eco2mix_records(records: Iterable[Eco2MixRecord]) -> list[Eco2MixRecord]:
    """Deduplicate records in-memory on the natural key `(code_insee_region, date_heure)`.

    Keeping the last occurrence protects PostgreSQL `ON CONFLICT DO UPDATE` batches from
    duplicate keys caused by pagination drift on live APIs.
    """
    deduped: dict[tuple[str, object], Eco2MixRecord] = {}
    for record in records:
        deduped[(record.code_insee_region, record.date_heure)] = record
    return list(deduped.values())


def eco2mix_record_to_tuple(record: Eco2MixRecord) -> tuple[object, ...]:
    """Convert an `Eco2MixRecord` into the parameter tuple expected by `UPSERT_ECO2MIX_SQL`."""
    return (
        record.code_insee_region,
        record.libelle_region,
        record.nature,
        record.date,
        record.heure,
        record.date_heure,
        record.consommation,
        record.thermique,
        record.nucleaire,
        record.eolien,
        record.solaire,
        record.hydraulique,
        record.pompage,
        record.bioenergies,
        record.ech_physiques,
        record.stockage_batterie,
        record.destockage_batterie,
        record.tco_eolien,
        record.tco_solaire,
        record.tch_eolien,
        record.tch_solaire,
    )


def ensure_raw_tables(conn: psycopg.Connection) -> None:
    """Create PostGIS extension, ELT schemas, and `raw` tables if they do not exist."""
    with conn.cursor() as cur:
        for statement in RAW_DDL_STATEMENTS:
            cur.execute(statement)
    conn.commit()
    logger.info("Verified PostGIS extension and raw schemas/tables")


def upsert_eco2mix_records(
    conn: psycopg.Connection,
    records: Iterable[Eco2MixRecord],
    batch_size: int = 500,
) -> int:
    """Idempotently upsert éCO2mix records into `raw.eco2mix_regional`."""
    unique_records = deduplicate_eco2mix_records(records)
    if not unique_records:
        logger.info("No éCO2mix records to upsert")
        return 0

    rows = [eco2mix_record_to_tuple(rec) for rec in unique_records]
    with conn.cursor() as cur:
        for start in range(0, len(rows), batch_size):
            cur.executemany(UPSERT_ECO2MIX_SQL, rows[start : start + batch_size])
    conn.commit()

    logger.info("Upserted éCO2mix records into raw.eco2mix_regional", extra={"rows": len(rows)})
    return len(rows)


def upsert_regions_geo(
    conn: psycopg.Connection,
    regions: Iterable[RegionGeoFeature],
) -> int:
    """Idempotently upsert metropolitan French region geometries into `raw.fr_regions_geo`."""
    deduped = {region.code_insee_region: region for region in regions}
    if not deduped:
        logger.info("No region geometries to upsert")
        return 0

    rows = [
        (region.code_insee_region, region.nom_region, region.geometry_json())
        for region in deduped.values()
    ]
    with conn.cursor() as cur:
        cur.executemany(UPSERT_REGIONS_GEO_SQL, rows)
    conn.commit()

    logger.info("Upserted French regions into raw.fr_regions_geo", extra={"rows": len(rows)})
    return len(rows)
