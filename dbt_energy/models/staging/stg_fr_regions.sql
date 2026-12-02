{{ config(materialized='view') }}

SELECT
    TRIM(code_insee_region) AS code_insee_region,
    TRIM(nom_region) AS region_name,
    -- Corse (INSEE 94) is a Zone Non Interconnectée (EDF SEI), outside continental RTE éCO2mix.
    (TRIM(code_insee_region) <> '94') AS is_continental_rte_grid,
    -- Compute metric surface area in official French projected CRS: RGF93 / Lambert-93 (EPSG:2154).
    ROUND((ST_Area(ST_Transform(geom, 2154)) / 1000000.0)::numeric, 2) AS area_km2,
    -- ST_PointOnSurface guarantees the label anchor lies strictly inside coastal/concave polygons.
    ROUND(ST_X(ST_PointOnSurface(geom))::numeric, 6) AS centroid_lon,
    ROUND(ST_Y(ST_PointOnSurface(geom))::numeric, 6) AS centroid_lat,
    geom,
    ingested_at::timestamptz AS ingested_at
FROM {{ source('raw_energy', 'fr_regions_geo') }}
