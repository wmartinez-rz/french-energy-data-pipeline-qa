{{
    config(
        materialized='table',
        post_hook=[
            "CREATE INDEX IF NOT EXISTS idx_mart_reg_ren_daily_geom ON {{ this }} USING GIST (geom)",
            "CREATE INDEX IF NOT EXISTS idx_mart_reg_ren_daily_date ON {{ this }} (date_paris DESC)"
        ]
    )
}}

WITH daily_energy AS (
    SELECT
        code_insee_region,
        date_paris,
        COUNT(*) AS total_intervals,
        COUNT(consumption_mw) AS valid_consumption_intervals,
        -- Each éCO2mix measurement represents average power (MW) over a 15-minute slot (0.25 h).
        -- Summing (MW * 0.25) yields daily energy in MWh.
        ROUND(SUM(COALESCE(wind_mw, 0.0) * 0.25)::numeric, 2) AS wind_mwh,
        ROUND(SUM(COALESCE(solar_mw, 0.0) * 0.25)::numeric, 2) AS solar_mwh,
        ROUND(SUM(COALESCE(hydro_mw, 0.0) * 0.25)::numeric, 2) AS hydro_mwh,
        ROUND(SUM(COALESCE(bioenergy_mw, 0.0) * 0.25)::numeric, 2) AS bioenergy_mwh,
        ROUND(SUM(COALESCE(nuclear_mw, 0.0) * 0.25)::numeric, 2) AS nuclear_mwh,
        ROUND(SUM(COALESCE(thermal_mw, 0.0) * 0.25)::numeric, 2) AS thermal_mwh,
        ROUND(SUM(COALESCE(consumption_mw, 0.0) * 0.25)::numeric, 2) AS consumption_mwh,
        ROUND(AVG(wind_mw)::numeric, 2) AS avg_wind_mw,
        ROUND(AVG(solar_mw)::numeric, 2) AS avg_solar_mw,
        ROUND(MAX(wind_mw)::numeric, 2) AS peak_wind_mw,
        ROUND(MAX(solar_mw)::numeric, 2) AS peak_solar_mw,
        ROUND(AVG(consumption_mw)::numeric, 2) AS avg_consumption_mw,
        MAX(measured_at_utc) AS last_measured_at_utc,
        MAX(ingested_at) AS last_ingested_at
    FROM {{ ref('stg_eco2mix_regional') }}
    GROUP BY code_insee_region, date_paris
),

enriched AS (
    SELECT
        d.code_insee_region || '_' || TO_CHAR(d.date_paris, 'YYYY-MM-DD') AS regional_daily_id,
        d.date_paris,
        d.code_insee_region,
        r.region_name,
        d.total_intervals,
        d.valid_consumption_intervals,
        (d.valid_consumption_intervals = 96) AS is_full_day,
        d.wind_mwh,
        d.solar_mwh,
        (d.wind_mwh + d.solar_mwh) AS wind_solar_mwh,
        d.hydro_mwh,
        d.bioenergy_mwh,
        (d.wind_mwh + d.solar_mwh + d.hydro_mwh + d.bioenergy_mwh) AS total_renewable_mwh,
        d.nuclear_mwh,
        d.thermal_mwh,
        d.consumption_mwh,
        d.avg_wind_mw,
        d.avg_solar_mw,
        d.peak_wind_mw,
        d.peak_solar_mw,
        d.avg_consumption_mw,
        ROUND(
            ((d.wind_mwh + d.solar_mwh) / NULLIF(d.consumption_mwh, 0) * 100.0)::numeric,
            2
        ) AS wind_solar_coverage_pct,
        ROUND(
            (
                (d.wind_mwh + d.solar_mwh + d.hydro_mwh + d.bioenergy_mwh)
                / NULLIF(d.consumption_mwh, 0)
                * 100.0
            )::numeric,
            2
        ) AS total_renewable_coverage_pct,
        r.area_km2,
        ROUND(
            ((d.wind_mwh + d.solar_mwh) / NULLIF(r.area_km2, 0) * 1000.0)::numeric,
            2
        ) AS wind_solar_density_mwh_per_1000km2,
        r.centroid_lon,
        r.centroid_lat,
        r.geom,
        d.last_measured_at_utc,
        d.last_ingested_at
    FROM daily_energy AS d
    INNER JOIN {{ ref('stg_fr_regions') }} AS r
        ON d.code_insee_region = r.code_insee_region
)

SELECT *
FROM enriched
