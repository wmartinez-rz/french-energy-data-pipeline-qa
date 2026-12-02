{{
    config(
        materialized='table',
        post_hook=[
            "CREATE INDEX IF NOT EXISTS idx_mart_dq_audit_date ON {{ this }} (date_paris DESC)",
            "CREATE INDEX IF NOT EXISTS idx_mart_dq_audit_status ON {{ this }} (quality_status)"
        ]
    )
}}

WITH base AS (
    SELECT
        s.code_insee_region,
        r.region_name,
        s.date_paris,
        s.measured_at_utc,
        s.ingested_at,
        s.consumption_mw,
        s.wind_mw,
        s.solar_mw
    FROM {{ ref('stg_eco2mix_regional') }} AS s
    INNER JOIN {{ ref('stg_fr_regions') }} AS r
        ON s.code_insee_region = r.code_insee_region
),

daily_metrics AS (
    SELECT
        date_paris,
        code_insee_region,
        region_name,
        96 AS expected_intervals,
        COUNT(*) AS observed_intervals,
        COUNT(*) FILTER (
            WHERE consumption_mw IS NOT NULL
              AND wind_mw IS NOT NULL
              AND solar_mw IS NOT NULL
        ) AS valid_intervals,
        COUNT(*) FILTER (WHERE consumption_mw IS NULL) AS null_consumption_count,
        COUNT(*) FILTER (WHERE wind_mw IS NULL) AS null_wind_count,
        COUNT(*) FILTER (WHERE solar_mw IS NULL) AS null_solar_count,
        COUNT(*) FILTER (
            WHERE consumption_mw IS NULL OR wind_mw IS NULL OR solar_mw IS NULL
        ) AS null_any_core_metric_count,
        COUNT(*) FILTER (WHERE wind_mw < 0) AS negative_wind_count,
        COUNT(*) FILTER (WHERE solar_mw < 0) AS negative_solar_count,
        COUNT(*) FILTER (WHERE consumption_mw < 0) AS negative_consumption_count,
        COUNT(*) FILTER (
            WHERE wind_mw < 0
               OR solar_mw < 0
               OR consumption_mw <= 0
        ) AS anomaly_rows_count,
        (date_paris = (NOW() AT TIME ZONE 'Europe/Paris')::date) AS is_partial_current_day,
        MAX(measured_at_utc) AS last_measured_at_utc,
        MAX(ingested_at) AS last_ingested_at
    FROM base
    GROUP BY date_paris, code_insee_region, region_name
),

scored AS (
    SELECT
        code_insee_region || '_' || TO_CHAR(date_paris, 'YYYY-MM-DD') AS quality_audit_id,
        date_paris,
        code_insee_region,
        region_name,
        expected_intervals,
        observed_intervals,
        valid_intervals,
        ROUND((valid_intervals::numeric / expected_intervals::numeric) * 100.0, 2)
            AS completeness_pct,
        null_consumption_count,
        null_wind_count,
        null_solar_count,
        null_any_core_metric_count,
        negative_wind_count,
        negative_solar_count,
        negative_consumption_count,
        anomaly_rows_count,
        is_partial_current_day,
        last_measured_at_utc,
        last_ingested_at,
        ROUND(
            (EXTRACT(EPOCH FROM (last_ingested_at - last_measured_at_utc)) / 60.0)::numeric,
            1
        ) AS ingestion_latency_minutes,
        ROUND(
            (EXTRACT(EPOCH FROM (NOW() - last_measured_at_utc)) / 3600.0)::numeric,
            2
        ) AS hours_since_last_measurement,
        CASE
            WHEN anomaly_rows_count > 0 THEN 'CRITICAL'
            WHEN NOT is_partial_current_day
                 AND (valid_intervals::numeric / expected_intervals::numeric) < 0.90 THEN 'CRITICAL'
            WHEN null_any_core_metric_count > 0 THEN 'WARNING'
            WHEN NOT is_partial_current_day
                 AND valid_intervals < expected_intervals THEN 'WARNING'
            ELSE 'OK'
        END AS quality_status,
        NOW() AS audited_at
    FROM daily_metrics
)

SELECT *
FROM scored
