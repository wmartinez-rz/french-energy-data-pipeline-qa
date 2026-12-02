"""Strict Pydantic v2 data contracts for ODRE/RTE éCO2mix records and French region GeoJSON."""

from __future__ import annotations

import datetime as dt
import json
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

_NULL_LIKE_STRINGS = {"", "nd", "n/a", "na", "null", "none", "-"}


def _parse_optional_float(value: Any) -> float | None:
    """Parse numeric API fields that ODRE occasionally returns as strings or 'ND'."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned.lower() in _NULL_LIKE_STRINGS:
            return None
        try:
            return float(cleaned.replace(",", "."))
        except ValueError as exc:
            raise ValueError(f"Cannot coerce '{value}' to float") from exc
    raise ValueError(f"Unsupported numeric type: {type(value).__name__}")


OptionalFloat = Annotated[float | None, BeforeValidator(_parse_optional_float)]


class Eco2MixRecord(BaseModel):
    """Validated 15-minute regional electricity record from ODRE/RTE éCO2mix."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    code_insee_region: str = Field(min_length=2, max_length=3)
    libelle_region: str = Field(min_length=1)
    nature: str | None = None
    date: dt.date
    heure: str = Field(pattern=r"^\d{2}:\d{2}$")
    date_heure: dt.datetime

    # Power measurements (MW)
    consommation: OptionalFloat = None
    thermique: OptionalFloat = None
    nucleaire: OptionalFloat = None
    eolien: OptionalFloat = None
    solaire: OptionalFloat = None
    hydraulique: OptionalFloat = None
    pompage: OptionalFloat = None
    bioenergies: OptionalFloat = None
    ech_physiques: OptionalFloat = None
    stockage_batterie: OptionalFloat = None
    destockage_batterie: OptionalFloat = None

    # Coverage (TCO) & load factor (TCH) percentages for wind/solar
    tco_eolien: OptionalFloat = None
    tco_solaire: OptionalFloat = None
    tch_eolien: OptionalFloat = None
    tch_solaire: OptionalFloat = None

    @field_validator("date_heure")
    @classmethod
    def ensure_utc_timezone(cls, value: dt.datetime) -> dt.datetime:
        """Normalize timestamps to timezone-aware UTC."""
        if value.tzinfo is None:
            return value.replace(tzinfo=dt.UTC)
        return value.astimezone(dt.UTC)


class RegionGeoFeature(BaseModel):
    """Validated GeoJSON feature representing a metropolitan French region (EPSG:4326)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    code_insee_region: str = Field(min_length=2, max_length=3)
    nom_region: str = Field(min_length=1)
    geometry: dict[str, Any]

    @field_validator("geometry")
    @classmethod
    def validate_polygon_geometry(cls, value: dict[str, Any]) -> dict[str, Any]:
        """Ensure the GeoJSON geometry is a Polygon or MultiPolygon with coordinates."""
        geom_type = value.get("type")
        if geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError(f"Expected Polygon or MultiPolygon, got '{geom_type}'")
        coords = value.get("coordinates")
        if not isinstance(coords, list) or len(coords) == 0:
            raise ValueError("GeoJSON geometry must contain non-empty 'coordinates'")
        return value

    def geometry_json(self) -> str:
        """Serialize geometry dictionary to a compact GeoJSON string for PostGIS."""
        return json.dumps(self.geometry, separators=(",", ":"))
