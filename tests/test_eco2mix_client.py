"""Unit tests for ODRE API client pagination, future-slot filtering, and retries."""

from __future__ import annotations

import datetime as dt

import httpx
import pytest

from ingest.eco2mix_client import Eco2MixClient


def _sample_record(region_code: str, date_heure_iso: str, eolien: int | None = 100) -> dict:
    return {
        "code_insee_region": region_code,
        "libelle_region": f"Region {region_code}",
        "nature": "Données temps réel",
        "date": "2026-12-01",
        "heure": "12:00",
        "date_heure": date_heure_iso,
        "consommation": 4500 if eolien is not None else None,
        "eolien": eolien,
        "solaire": 250 if eolien is not None else None,
    }


def test_fetch_day_paginates_and_filters_future_records() -> None:
    """Verify client walks multiple pages and filters out pre-populated future slots."""
    pages = {
        0: {
            "total_count": 3,
            "results": [
                _sample_record("11", "2026-12-01T11:00:00+00:00", eolien=120),
                _sample_record("44", "2026-12-01T11:00:00+00:00", eolien=510),
            ],
        },
        2: {
            "total_count": 3,
            "results": [
                # Future slot (> max_utc) should be skipped
                _sample_record("93", "2026-12-01T22:45:00+00:00", eolien=None),
            ],
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert (
            request.url.params["where"]
            == "date_heure >= date'2026-12-01' AND date_heure < date'2026-12-02'"
        )
        offset = int(request.url.params["offset"])
        return httpx.Response(200, json=pages[offset])

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = Eco2MixClient(
        api_url="https://example.test/records",
        page_size=2,
        backoff_base_seconds=0.0,
        http_client=http_client,
    )

    records = client.fetch_day(
        target_date=dt.date(2026, 12, 1),
        max_utc=dt.datetime(2026, 12, 1, 12, 0, tzinfo=dt.UTC),
    )

    assert len(records) == 2
    assert {r.code_insee_region for r in records} == {"11", "44"}


def test_fetch_day_retries_on_transient_503() -> None:
    """Verify exponential backoff retries succeed when a transient 503 clears."""
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(503, json={"message": "Service temporarily unavailable"})
        return httpx.Response(
            200,
            json={
                "total_count": 1,
                "results": [_sample_record("76", "2026-12-01T10:00:00+00:00", eolien=340)],
            },
        )

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = Eco2MixClient(
        api_url="https://example.test/records",
        max_retries=3,
        backoff_base_seconds=0.0,
        http_client=http_client,
    )

    records = client.fetch_day(target_date=dt.date(2026, 12, 1))

    assert attempts == 3
    assert len(records) == 1
    assert records[0].eolien == 340.0


def test_fetch_day_does_not_retry_on_400_bad_request() -> None:
    """Client errors (400) should fail fast without wasting retries."""
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(400, json={"message": "Bad query"})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = Eco2MixClient(
        api_url="https://example.test/records",
        max_retries=3,
        backoff_base_seconds=0.0,
        http_client=http_client,
    )

    with pytest.raises(httpx.HTTPStatusError):
        client.fetch_day(target_date=dt.date(2026, 12, 1))

    assert attempts == 1
