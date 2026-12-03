# French Energy Data Pipeline & Quality Observatory

![CI](https://github.com/wmartinez-rz/french-energy-data-pipeline-qa/actions/workflows/ci.yml/badge.svg)
![Refresh Pipeline](https://github.com/wmartinez-rz/french-energy-data-pipeline-qa/actions/workflows/refresh_pipeline.yml/badge.svg)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-Streamlit%20Cloud-FF4B4B?logo=streamlit&logoColor=white)](https://french-energy-data-pipeline-app-py6pgtudb8uzc7nblk6klo.streamlit.app)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![PostGIS](https://img.shields.io/badge/PostGIS-16--3.4-336791?logo=postgresql&logoColor=white)
![dbt](https://img.shields.io/badge/dbt--core-1.9%2B-FF694B?logo=dbt&logoColor=white)

End-to-end, reproducible **ELT, PostGIS geospatial enrichment, and Data Quality Engineering** pipeline built on real French regional electricity data (**ODRE / RTE `éCO2mix`** — 15-minute resolution, no synthetic data).

> **🚀 Live Interactive Dashboard (updated daily via GitHub Actions → Neon PostGIS → dbt):**  
> **https://french-energy-data-pipeline-app-py6pgtudb8uzc7nblk6klo.streamlit.app**

---

## Résumé exécutif (FR)

Ce projet démontre, à travers un pipeline **exécutable et vérifiable sur données réelles**, trois compétences complémentaires recherchées dans le secteur de l'énergie en France :

1. **Data Engineering (`Python` + `PostgreSQL/PostGIS` + `Docker` + `dbt Core`) :** ingestion paginée, résiliente (retries exponentiels, contrats Pydantic v2) et **idempotente** (`INSERT ... ON CONFLICT DO UPDATE`) depuis l'API publique ODRE/RTE jusqu'à une architecture en couches (`raw` → `staging` → `marts`).
2. **Data Quality Engineering / Data Stewardship :** 44 tests automatisés `dbt` (`not_null`, `unique`, `relationships`, `accepted_values`, fraîcheur de source et 3 tests SQL singuliers dont un test topologique PostGIS) + une table d'audit analytique (`mart_data_quality_audit`) mesurant chaque jour la complétude sur 96 pas de 15 min, les valeurs nulles, les anomalies physiques (`MW < 0`) et la latence d'ingestion.
3. **Énergie France & Géomatique (`PostGIS` + `Streamlit` + `Power BI` / `QGIS`) :** agrégation journalière de la production éolienne et solaire (`MW × 0,25 = MWh`), taux de couverture renouvelable, surfaces calculées en **Lambert-93 (`EPSG:2154`)**, géométries `MultiPolygon` indexées `GiST` en `EPSG:4326`, tableau de bord interactif Streamlit et vues SQL prêtes pour Power BI Desktop.

---

## Business Problem Solved

Public grid telemetry (ODRE / RTE `éCO2mix` real-time) presents real-world engineering and quality challenges:
- **API quirks & pagination caps:** OpenDatasoft enforces an `offset + limit <= 10,000` ceiling, returns stringified numbers or `"ND"` sentinels, and pre-populates future 15-minute slots for the current day with `null` values.
- **Energy physics & timezones:** Raw measurements are instantaneous power (**MW**) at 15-minute intervals in UTC, whereas French operational energy days run in **`Europe/Paris`** (CET/CEST) and reporting requires energy (**MWh** = `MW × 0.25`).
- **Geospatial & grid perimeter nuances:** Metropolitan France has 13 administrative regions, while RTE's continental `éCO2mix` covers **12 regions** (Corse — INSEE `94` — is a *Zone Non Interconnectée* operated by EDF SEI). Metric area calculations require projecting from `EPSG:4326` to official French **RGF93 / Lambert-93 (`EPSG:2154`)**.
- **Silent data degradation:** Without automated assertions and an audit table, missing 15-minute intervals, stale feeds, or invalid geometries silently corrupt BI dashboards.

---

## Architecture

```mermaid
flowchart LR
    API["ODRE / RTE API<br/>(eco2mix-regional-tr, 15 min)"] --> ING["Python Ingestion<br/>(httpx + Pydantic v2 + psycopg)"]
    GEO["France Regions GeoJSON<br/>(13 regions, EPSG:4326)"] --> ING

    ING -->|"Idempotent UPSERT<br/>ON CONFLICT DO UPDATE"| RAW[("PostGIS raw schema<br/>eco2mix_regional<br/>fr_regions_geo (GiST)")]

    RAW -->|"dbt view"| STG["staging schema<br/>stg_eco2mix_regional (UTC & Europe/Paris)<br/>stg_fr_regions (EPSG:4326 + Lambert-93 area)"]

    STG -->|"dbt table + GiST"| MART_E["marts.mart_regional_renewable_daily<br/>(MWh, coverage %, density, PostGIS geom)"]
    STG -->|"dbt table"| MART_Q["marts.mart_data_quality_audit<br/>(completeness / 96, nulls, MW < 0, lag)"]

    STG -.->|"44 dbt tests +<br/>source freshness"| QA["Data Quality Gate<br/>(generic + 3 singular SQL tests)"]
    MART_E -.-> QA
    MART_Q -.-> QA

    MART_E --> APP["Streamlit Dashboard<br/>(Tab 1: Mix renouvelable & Tab 2: Série temporelle)"]
    MART_Q --> APP2["Streamlit Dashboard<br/>(Tab 3: Observatoire de la qualité)"]
    MART_E --> PBI["Power BI Desktop & QGIS<br/>(sql/powerbi_views.sql + PostGIS)"]
    MART_Q --> PBI
```

---

## Dashboard Preview

The Streamlit application ([`app/dashboard.py`](app/dashboard.py)) uses a custom theme (`.streamlit/config.toml`) and is organized into **3 interactive tabs**:

### 1. Mix renouvelable régional (France)
Regional KPIs, interactive PostGIS choropleth map (`EPSG:4326`, Lambert-93 surface density), Wind vs. Solar breakdown, and exportable regional table:

![Mix renouvelable régional — KPIs et carte PostGIS](docs/screenshots/mix-renouvelable_1.png)

![Mix renouvelable régional — Comparaison filières et tableau détaillé](docs/screenshots/mix-renouvelable_2.png)

### 2. Série temporelle régionale
Multi-day regional evolution of renewable production and coverage rates with regional/national comparison and peak/low highlights:

![Série temporelle régionale](docs/screenshots/serie_temp.png)

### 3. Observatoire de la qualité des données
Live monitoring from `marts.mart_data_quality_audit`: completeness heatmap over 96 daily 15-minute intervals, null counts, negative MW anomaly detection, ingestion latency, and `OK / WARNING / CRITICAL` audit log:

![Observatoire de la qualité des données](docs/screenshots/qualit%C3%A9_donn%C3%A9es.png)

---

## Quickstart (3 Commands)

### Prerequisites
- **Docker Desktop** (with Docker Compose)
- **Python 3.11+**

### 1. Clone & install dependencies

```powershell
# Windows (PowerShell)
git clone https://github.com/wmartinez-rz/french-energy-data-pipeline-qa.git
cd french-energy-data-pipeline-qa
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,dbt,app]"
```

> **Port note:** Docker PostGIS maps to host port **`5433`** by default (`.env.example`) so it never collides with an existing local PostgreSQL instance on `5432`.

### 2. Start PostGIS, ingest live data, transform & test

```powershell
# 1. Start PostGIS 16-3.4 container (automatically creates .env from .env.example)
.\run.ps1 up

# 2. Ingest the last 7 days of real ODRE/RTE data + French metropolitan regions
.\run.ps1 ingest -Days 7

# 3. Build dbt models, run all 44 Data Quality tests, and launch the dashboard
.\run.ps1 dbt-run
.\run.ps1 dbt-test
.\run.ps1 dashboard
```

<details>
<summary>Linux / macOS equivalents (Makefile)</summary>

```bash
make up
make ingest DAYS=7
make dbt-run && make dbt-test
make dashboard
```

</details>

### Useful companion commands

| Command (PowerShell) | What it does |
| :--- | :--- |
| `.\run.ps1 lint` | Runs `ruff check src tests app` |
| `.\run.ps1 test` | Runs `pytest` unit test suite (mocked HTTP & DB, < 1s) |
| `.\run.ps1 dbt-freshness` | Checks source freshness SLA on `raw.eco2mix_regional` |
| `.\run.ps1 dbt-docs` | Generates and serves interactive dbt documentation + Lineage DAG |
| `.\run.ps1 powerbi-views` | Creates clean BI views (`marts.v_powerbi_*`) for Power BI Desktop |
| `.\run.ps1 psql` | Opens an interactive `psql` session inside the PostGIS container |

---

## Data Quality Rules Glossary

Every layer is guarded by automated assertions (`dbt test` + `dbt source freshness`) and continuously monitored in `marts.mart_data_quality_audit`:

| Quality Dimension | Rule / Business Check | Implementation | Target Layer |
| :--- | :--- | :--- | :--- |
| **Uniqueness** | Zero duplicate `(code_insee_region, date_heure)` observations or region-day rows | `unique` schema tests + in-memory & SQL deduplication | `staging`, `marts` |
| **Completeness (Schema)** | Mandatory keys, timestamps, energy aggregates, and geometries never null | `not_null` schema tests (28 assertions) | `staging`, `marts` |
| **Completeness (Volume)** | Daily completeness ratio against **96 expected 15-min slots/day** | `completeness_pct` in `mart_data_quality_audit` (`OK` / `WARNING` / `CRITICAL`) | `marts/quality` |
| **Referential Integrity** | Every `éCO2mix` region code exists in official French regions table | `relationships` test → `stg_fr_regions(code_insee_region)` | `staging`, `marts` |
| **Domain Validity** | INSEE codes restricted to the 12 continental RTE regions; valid status labels | `accepted_values` tests (`11..93`, `OK/WARNING/CRITICAL`, `96`) | `staging`, `marts` |
| **Physical Coherence** | `wind_mw >= 0`, `solar_mw >= 0`, `consumption_mw > 0`, regional cap `< 50,000 MW` | Singular SQL test [`assert_non_negative_generation.sql`](dbt_energy/tests/assert_non_negative_generation.sql) | `staging` |
| **Freshness (SLA)** | Latest measurement ≤ 24h old; ingestion source warn at 6h / error at 24h | Singular test [`assert_data_freshness.sql`](dbt_energy/tests/assert_data_freshness.sql) + `dbt source freshness` | `raw`, `staging` |
| **Geospatial Validity** | Every mart polygon is non-null, non-empty, topologically valid (`ST_IsValid`), and strictly `EPSG:4326` | Singular PostGIS test [`assert_valid_postgis_geometries.sql`](dbt_energy/tests/assert_valid_postgis_geometries.sql) | `marts/energy` |

---

## Power BI Desktop & QGIS Integration

### Power BI Desktop
Power BI's native PostgreSQL connector does not serialize raw PostGIS binary geometry columns directly. Run `.\run.ps1 powerbi-views` to materialize [`sql/powerbi_views.sql`](sql/powerbi_views.sql), then in **Power BI Desktop**:
1. **Get Data → PostgreSQL database**
2. Server: `localhost:5433` | Database: `energy_fr` | User: `energy_user`
3. Select the 3 star-schema-ready views:
   - `marts.v_powerbi_renewable_daily` (fact: daily MWh, coverage %, density, centroids)
   - `marts.v_powerbi_data_quality_audit` (fact: daily completeness, nulls, lag, status)
   - `marts.v_powerbi_regions_dim` (dimension: 13 regions, Lambert-93 `area_km2`, `is_continental_rte_grid`)

### QGIS (Direct PostGIS Layer)
Connect QGIS directly to `localhost:5433` / `energy_fr` and load `marts.mart_regional_renewable_daily` (column `geom`, `MultiPolygon`, `EPSG:4326`, indexed with `GiST`) for immediate spatial styling and analysis.

---

## Repository Structure

```text
french-energy-data-pipeline-qa/
├── .github/workflows/ci.yml                 # GitHub Actions CI: ruff + pytest
├── .streamlit/config.toml                   # Default custom Streamlit theme
├── app/dashboard.py                         # Streamlit app (3 tabs: Mix, Time Series, QA Observatory)
├── docs/screenshots/                        # Dashboard screenshots embedded in README
├── dbt_energy/
│   ├── dbt_project.yml
│   ├── profiles.yml.example                 # Env-var driven dbt profile template
│   ├── macros/generate_schema_name.sql      # Clean staging/marts schema routing
│   ├── models/
│   │   ├── staging/
│   │   │   ├── _sources.yml                 # raw_energy sources + freshness SLA
│   │   │   ├── _staging.yml                 # Staging docs + generic tests
│   │   │   ├── stg_eco2mix_regional.sql     # Typing, UTC/Europe-Paris TZ, deduplication
│   │   │   └── stg_fr_regions.sql           # EPSG:4326 geom + Lambert-93 area + interior anchor
│   │   └── marts/
│   │       ├── energy/
│   │       │   ├── _energy.yml
│   │       │   └── mart_regional_renewable_daily.sql
│   │       └── quality/
│   │           ├── _quality.yml
│   │           └── mart_data_quality_audit.sql
│   └── tests/                               # 3 singular SQL tests (energy, freshness, PostGIS)
├── docker/init/01_init_schemas.sql          # Enables PostGIS + raw/staging/marts schemas
├── sql/powerbi_views.sql                    # Clean PostgreSQL views for Power BI Desktop
├── src/ingest/                              # Modular Python ingestion package (httpx/Pydantic/psycopg)
├── tests/                                   # pytest unit test suite (mocked HTTP & DB)
├── docker-compose.yml                       # postgis/postgis:16-3.4 + healthcheck + volume
├── pyproject.toml                           # PEP 621 dependencies, pytest & ruff config
├── run.ps1                                  # Windows PowerShell task runner
└── Makefile                                 # Linux/macOS task runner
```

---

## Data Sources & Attribution
- **Electricity telemetry:** [ODRE / RTE — `éCO2mix` régional temps réel](https://odre.opendatasoft.com/explore/dataset/eco2mix-regional-tr/) (Open License Etalab 2.0).
- **Administrative boundaries:** [France GeoJSON — Simplified Metropolitan Regions](https://github.com/gregoiredavid/france-geojson) derived from IGN Admin Express (Open License).
