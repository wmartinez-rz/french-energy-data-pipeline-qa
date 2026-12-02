-- Singular test: ensure éCO2mix real-time data is present and fresher than 24 hours.
-- Returns 1 failing row if the table is empty or the most recent observation is older than 24 hours.

WITH freshness AS (
    SELECT
        MAX(measured_at_utc) AS latest_measured_at_utc,
        NOW() AS checked_at_utc
    FROM {{ ref('stg_eco2mix_regional') }}
)

SELECT
    latest_measured_at_utc,
    checked_at_utc,
    ROUND((EXTRACT(EPOCH FROM (checked_at_utc - latest_measured_at_utc)) / 3600.0)::numeric, 2)
        AS lag_hours
FROM freshness
WHERE latest_measured_at_utc IS NULL
   OR latest_measured_at_utc < (checked_at_utc - INTERVAL '24 hours')
