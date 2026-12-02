-- Singular test: ensure wind, solar, and regional consumption stay within physically coherent bounds.
-- Fails if any non-null observation reports negative wind/solar generation, non-positive consumption,
-- or an implausible regional spike above 50,000 MW.

SELECT
    eco2mix_record_id,
    code_insee_region,
    measured_at_utc,
    consumption_mw,
    wind_mw,
    solar_mw
FROM {{ ref('stg_eco2mix_regional') }}
WHERE (wind_mw IS NOT NULL AND (wind_mw < 0 OR wind_mw > 50000))
   OR (solar_mw IS NOT NULL AND (solar_mw < 0 OR solar_mw > 50000))
   OR (consumption_mw IS NOT NULL AND (consumption_mw <= 0 OR consumption_mw > 50000))
