-- ============================================================================
-- Power BI Desktop Integration Views (PostgreSQL -> Power BI)
-- ============================================================================
-- Why dedicated views?
-- Power BI's native PostgreSQL connector cannot serialize raw PostGIS binary
-- `geometry` columns directly in tables. These views expose clean star-schema
-- facts & dimensions with numeric centroids (lat/lon), Lambert-93 area (km²),
-- and optional simplified GeoJSON text for Shape Map / Icon Map visuals.
--
-- Usage:
--   .\run.ps1 powerbi-views
--   (or: docker compose exec -T postgis psql -U energy_user -d energy_fr -f /dev/stdin < sql/powerbi_views.sql)
--
-- Connect in Power BI Desktop:
--   Get Data -> PostgreSQL database
--   Server:   localhost:5433
--   Database: energy_fr
--   Select:   marts.v_powerbi_renewable_daily,
--             marts.v_powerbi_data_quality_audit,
--             marts.v_powerbi_regions_dim
-- ============================================================================

CREATE OR REPLACE VIEW marts.v_powerbi_regions_dim AS
SELECT
    code_insee_region,
    region_name,
    is_continental_rte_grid,
    area_km2::double precision AS area_km2,
    centroid_lat::double precision AS centroid_lat,
    centroid_lon::double precision AS centroid_lon,
    'France' AS country
FROM staging.stg_fr_regions;

CREATE OR REPLACE VIEW marts.v_powerbi_renewable_daily AS
SELECT
    regional_daily_id,
    date_paris,
    code_insee_region,
    region_name,
    is_full_day,
    total_intervals,
    valid_consumption_intervals,
    wind_mwh::double precision AS wind_mwh,
    solar_mwh::double precision AS solar_mwh,
    wind_solar_mwh::double precision AS wind_solar_mwh,
    hydro_mwh::double precision AS hydro_mwh,
    bioenergy_mwh::double precision AS bioenergy_mwh,
    total_renewable_mwh::double precision AS total_renewable_mwh,
    nuclear_mwh::double precision AS nuclear_mwh,
    thermal_mwh::double precision AS thermal_mwh,
    consumption_mwh::double precision AS consumption_mwh,
    avg_wind_mw::double precision AS avg_wind_mw,
    avg_solar_mw::double precision AS avg_solar_mw,
    peak_wind_mw::double precision AS peak_wind_mw,
    peak_solar_mw::double precision AS peak_solar_mw,
    wind_solar_coverage_pct::double precision AS wind_solar_coverage_pct,
    total_renewable_coverage_pct::double precision AS total_renewable_coverage_pct,
    area_km2::double precision AS area_km2,
    wind_solar_density_mwh_per_1000km2::double precision AS wind_solar_density_mwh_per_1000km2,
    centroid_lat::double precision AS centroid_lat,
    centroid_lon::double precision AS centroid_lon,
    last_measured_at_utc,
    last_ingested_at
FROM marts.mart_regional_renewable_daily;

CREATE OR REPLACE VIEW marts.v_powerbi_data_quality_audit AS
SELECT
    quality_audit_id,
    date_paris,
    code_insee_region,
    region_name,
    quality_status,
    is_partial_current_day,
    expected_intervals,
    observed_intervals,
    valid_intervals,
    completeness_pct::double precision AS completeness_pct,
    null_consumption_count,
    null_wind_count,
    null_solar_count,
    null_any_core_metric_count,
    negative_wind_count,
    negative_solar_count,
    negative_consumption_count,
    anomaly_rows_count,
    ingestion_latency_minutes::double precision AS ingestion_latency_minutes,
    hours_since_last_measurement::double precision AS hours_since_last_measurement,
    last_measured_at_utc,
    last_ingested_at,
    audited_at
FROM marts.mart_data_quality_audit;
