"""CLI entrypoint for ingesting ODRE/RTE éCO2mix data and French regions into PostGIS."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sys
from collections.abc import Sequence

import psycopg

from ingest.config import Settings, get_settings
from ingest.db import ensure_raw_tables, upsert_eco2mix_records, upsert_regions_geo
from ingest.eco2mix_client import Eco2MixClient
from ingest.regions_loader import RegionsGeoLoader

_STANDARD_LOG_ATTRS = frozenset(logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys())


class JsonLogFormatter(logging.Formatter):
    """Emit structured JSON log lines for observability and log aggregation."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": dt.datetime.fromtimestamp(record.created, tz=dt.UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD_LOG_ATTRS and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level_name: str = "INFO") -> None:
    """Configure root logger with structured JSON output to stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level_name.upper(), logging.INFO))
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def build_arg_parser(default_days: int) -> argparse.ArgumentParser:
    """Build CLI argument parser for the ingestion job."""
    parser = argparse.ArgumentParser(
        prog="python -m ingest.main",
        description=(
            "Ingest ODRE/RTE éCO2mix regional data and French region geometries into PostGIS."
        ),
    )
    parser.add_argument(
        "--days",
        type=int,
        default=default_days,
        help=f"Number of trailing days to fetch from ODRE API (default: {default_days}).",
    )
    parser.add_argument(
        "--skip-regions",
        action="store_true",
        help="Skip fetching/upserting French metropolitan region geometries.",
    )
    parser.add_argument(
        "--only-regions",
        action="store_true",
        help="Only fetch/upsert French metropolitan region geometries.",
    )
    return parser


def run_ingestion(
    settings: Settings,
    days: int,
    skip_regions: bool = False,
    only_regions: bool = False,
) -> dict[str, int]:
    """Execute the end-to-end idempotent ingestion into PostgreSQL/PostGIS `raw` tables."""
    logger = logging.getLogger(__name__)
    stats = {"regions_upserted": 0, "eco2mix_upserted": 0}

    with psycopg.connect(settings.postgres_dsn) as conn:
        ensure_raw_tables(conn)

        if not skip_regions:
            with RegionsGeoLoader(
                geojson_url=settings.regions_geojson_url,
                timeout_seconds=settings.http_timeout_seconds,
                max_retries=settings.http_max_retries,
            ) as geo_loader:
                regions = geo_loader.fetch_regions()
            stats["regions_upserted"] = upsert_regions_geo(conn, regions)

        if not only_regions:
            with Eco2MixClient(
                api_url=settings.eco2mix_api_url,
                timeout_seconds=settings.http_timeout_seconds,
                max_retries=settings.http_max_retries,
            ) as api_client:
                records = api_client.fetch_last_n_days(days=days)
            stats["eco2mix_upserted"] = upsert_eco2mix_records(conn, records)

    logger.info("Ingestion run completed", extra=stats)
    return stats


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    settings = get_settings()
    configure_logging(settings.log_level)
    args = build_arg_parser(default_days=settings.ingest_default_days).parse_args(argv)

    if args.skip_regions and args.only_regions:
        logging.getLogger(__name__).error(
            "Invalid flags: --skip-regions and --only-regions cannot be combined."
        )
        return 2

    run_ingestion(
        settings=settings,
        days=args.days,
        skip_regions=args.skip_regions,
        only_regions=args.only_regions,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
