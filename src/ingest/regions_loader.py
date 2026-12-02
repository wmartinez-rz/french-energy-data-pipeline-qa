"""Loader for metropolitan French regions GeoJSON (EPSG:4326)."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from ingest.models import RegionGeoFeature

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class RegionsGeoLoader:
    """Download and validate French regional boundaries as GeoJSON features."""

    def __init__(
        self,
        geojson_url: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 3,
        backoff_base_seconds: float = 1.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.geojson_url = geojson_url
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            timeout=timeout_seconds,
            headers={"User-Agent": "french-energy-data-pipeline-qa/0.1"},
        )

    def __enter__(self) -> RegionsGeoLoader:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying httpx.Client if owned by this instance."""
        if self._owns_client:
            self._client.close()

    def _fetch_geojson_payload(self) -> dict[str, Any]:
        """Download GeoJSON payload with exponential backoff on transient failures."""
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self._client.get(self.geojson_url)
                if response.status_code in RETRYABLE_STATUS_CODES:
                    raise httpx.HTTPStatusError(
                        f"Transient HTTP {response.status_code} fetching regions GeoJSON",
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
                sleep_seconds = self.backoff_base_seconds * (2 ** (attempt - 1))
                logger.warning(
                    "Transient error fetching regions GeoJSON; retrying",
                    extra={"attempt": attempt, "sleep_seconds": sleep_seconds, "error": str(exc)},
                )
                time.sleep(sleep_seconds)
        raise RuntimeError("Unreachable retry loop failure while fetching regions GeoJSON")

    def fetch_regions(self) -> list[RegionGeoFeature]:
        """Fetch and validate all GeoJSON features for metropolitan French regions."""
        payload = self._fetch_geojson_payload()
        if payload.get("type") != "FeatureCollection":
            raise ValueError(f"Expected GeoJSON FeatureCollection, got {payload.get('type')!r}")

        regions: list[RegionGeoFeature] = []
        for feature in payload.get("features", []):
            props = feature.get("properties") or {}
            regions.append(
                RegionGeoFeature(
                    code_insee_region=str(props.get("code", "")).strip(),
                    nom_region=str(props.get("nom", "")).strip(),
                    geometry=feature.get("geometry") or {},
                )
            )

        logger.info("Loaded French region GeoJSON features", extra={"regions_count": len(regions)})
        return regions
