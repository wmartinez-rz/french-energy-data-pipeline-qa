{{ config(materialized='view') }}

WITH ranked AS (
    SELECT
        TRIM(code_insee_region) AS code_insee_region,
        TRIM(libelle_region) AS libelle_region,
        NULLIF(TRIM(nature), '') AS nature,
        date_heure::timestamptz AS measured_at_utc,
        (date_heure AT TIME ZONE 'Europe/Paris')::timestamp AS measured_at_paris,
        (date_heure AT TIME ZONE 'Europe/Paris')::date AS date_paris,
        TO_CHAR(date_heure AT TIME ZONE 'Europe/Paris', 'HH24:MI') AS time_slot_paris,
        consommation::double precision AS consumption_mw,
        thermique::double precision AS thermal_mw,
        nucleaire::double precision AS nuclear_mw,
        eolien::double precision AS wind_mw,
        solaire::double precision AS solar_mw,
        hydraulique::double precision AS hydro_mw,
        pompage::double precision AS pumping_mw,
        bioenergies::double precision AS bioenergy_mw,
        ech_physiques::double precision AS physical_exchanges_mw,
        stockage_batterie::double precision AS battery_charge_mw,
        destockage_batterie::double precision AS battery_discharge_mw,
        tco_eolien::double precision AS wind_coverage_api_pct,
        tco_solaire::double precision AS solar_coverage_api_pct,
        tch_eolien::double precision AS wind_load_factor_pct,
        tch_solaire::double precision AS solar_load_factor_pct,
        ingested_at::timestamptz AS ingested_at,
        ROW_NUMBER() OVER (
            PARTITION BY TRIM(code_insee_region), date_heure
            ORDER BY ingested_at DESC
        ) AS row_num
    FROM {{ source('raw_energy', 'eco2mix_regional') }}
)

SELECT
    code_insee_region || '_' || TO_CHAR(measured_at_utc AT TIME ZONE 'UTC', 'YYYYMMDDHH24MI')
        AS eco2mix_record_id,
    code_insee_region,
    libelle_region,
    nature,
    measured_at_utc,
    measured_at_paris,
    date_paris,
    time_slot_paris,
    consumption_mw,
    thermal_mw,
    nuclear_mw,
    wind_mw,
    solar_mw,
    hydro_mw,
    pumping_mw,
    bioenergy_mw,
    physical_exchanges_mw,
    battery_charge_mw,
    battery_discharge_mw,
    wind_coverage_api_pct,
    solar_coverage_api_pct,
    wind_load_factor_pct,
    solar_load_factor_pct,
    ingested_at
FROM ranked
WHERE row_num = 1
