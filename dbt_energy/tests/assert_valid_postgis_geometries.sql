-- Singular geospatial test: ensure every row in `mart_regional_renewable_daily` has a valid,
-- non-empty PostGIS geometry strictly in EPSG:4326 (WGS84).

SELECT
    regional_daily_id,
    code_insee_region,
    region_name,
    ST_SRID(geom) AS actual_srid,
    ST_IsValidReason(geom) AS validity_reason
FROM {{ ref('mart_regional_renewable_daily') }}
WHERE geom IS NULL
   OR ST_IsEmpty(geom)
   OR NOT ST_IsValid(geom)
   OR ST_SRID(geom) <> 4326
