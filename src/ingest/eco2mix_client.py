"""HTTP client for the ODRE / RTE éCO2mix regional real-time OpenDatasoft v2.1 API."""

from __future__ import annotations

import datetime as dt
import logging
import time
from typing import Any

import httpx
from pydantic import ValidationError

from ingest.models import Eco2MixRecord

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
DEFAULT_PAGE_SIZE = 100


class Eco2MixClient:
    """Resilient paginated client for ODRE / RTE `eco2mix-regional-tr`."""

    def __init__(
        self,
        api_url: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 3,
        backoff_base_seconds: float = 1.0,
        page_size: int = DEFAULT_PAGE_SIZE,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_url = api_url
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self.page_size = page_size
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            timeout=timeout_seconds,
            headers={"User-Agent": "french-energy-data-pipeline-qa/0.1"},
        )

    def __enter__(self) -> Eco2MixClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying httpx.Client if owned by this instance."""
        if self._owns_client:
            self._client.close()

    def _get_json_with_retry(self, params: dict[str, Any]) -> dict[str, Any]:
        """Perform a GET request with exponential backoff on transient failures."""
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self._client.get(self.api_url, params=params)
                if response.status_code in RETRYABLE_STATUS_CODES:
                    raise httpx.HTTPStatusError(
                        f"Transient HTTP {response.status_code} from ODRE API",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                return response.json()
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
                is_retryable_status = (
                    isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code in RETRYABLE_STATUS_CODES
                )
                is_network_issue = isinstance(exc, (httpx.TimeoutException, httpx.NetworkError))
                if not (is_retryable_status or is_network_issue) or attempt == self.max_retries:
                    raise
                last_error = exc
                sleep_seconds = self.backoff_base_seconds * (2 ** (attempt - 1))
                logger.warning(
                    "Transient API error; retrying",
                    extra={
                        "attempt": attempt,
                        "max_retries": self.max_retries,
                        "sleep_seconds": sleep_seconds,
                        "error": str(exc),
                    },
                )
                time.sleep(sleep_seconds)
        raise RuntimeError(f"Unreachable retry loop failure: {last_error}")

    def fetch_day(
        self,
        target_date: dt.date,
        max_utc: dt.datetime | None = None,
    ) -> list[Eco2MixRecord]:
        """Fetch all paginated records for a single calendar date (avoids ODS 10k offset cap)."""
        records: list[Eco2MixRecord] = []
        offset = 0
        skipped_invalid = 0
        skipped_future = 0

        next_date = target_date + dt.timedelta(days=1)
        where_clause = (
            f"date_heure >= date'{target_date.isoformat()}' "
            f"AND date_heure < date'{next_date.isoformat()}'"
        )

        while True:
            params = {
                "where": where_clause,
                "order_by": "date_heure ASC, code_insee_region ASC",
                "limit": self.page_size,
                "offset": offset,
            }
            payload = self._get_json_with_retry(params)
            batch = payload.get("results", [])
            if not batch:
                break

            for raw_item in batch:
                try:
                    record = Eco2MixRecord.model_validate(raw_item)
                except ValidationError as exc:
                    skipped_invalid += 1
                    logger.warning(
                        "Skipping invalid éCO2mix record",
                        extra={"date": target_date.isoformat(), "error": str(exc)},
                    )
                    continue

                if max_utc is not None and record.date_heure > max_utc:
                    skipped_future += 1
                    continue
                records.append(record)

            total_count = payload.get("total_count", 0)
            offset += len(batch)
            if offset >= total_count or len(batch) < self.page_size:
                break

        logger.info(
            "Fetched daily éCO2mix batch",
            extra={
                "date": target_date.isoformat(),
                "records_kept": len(records),
                "skipped_future": skipped_future,
                "skipped_invalid": skipped_invalid,
            },
        )
        return records

    def fetch_last_n_days(
        self,
        days: int,
        reference_utc: dt.datetime | None = None,
    ) -> list[Eco2MixRecord]:
        """Fetch records for the trailing N days up to `reference_utc` (inclusive)."""
        if days < 1:
            raise ValueError("days must be >= 1")

        now_utc = reference_utc or dt.datetime.now(dt.UTC)
        if now_utc.tzinfo is None:
            now_utc = now_utc.replace(tzinfo=dt.UTC)

        start_date = now_utc.date() - dt.timedelta(days=days - 1)
        end_date = now_utc.date()

        all_records: list[Eco2MixRecord] = []
        current = start_date
        while current <= end_date:
            all_records.extend(self.fetch_day(current, max_utc=now_utc))
            current += dt.timedelta(days=1)

        return all_records
