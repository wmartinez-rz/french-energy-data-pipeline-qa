"""Streamlit dashboard for French regional renewable energy & Data Quality observability.

Three views:

1. Mix renouvelable régional (France) — PostGIS choropleth map + daily KPIs from
   `marts.mart_regional_renewable_daily`.
2. Série temporelle régionale — one region followed over several days, compared with
   the national average or another region.
3. Observatoire de la qualité des données — completeness, nulls, negative MW anomalies
   and freshness latency from `marts.mart_data_quality_audit`.
"""

from __future__ import annotations

import html
import json
from datetime import timedelta
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import psycopg
import streamlit as st

from ingest.config import get_settings

st.set_page_config(
    page_title="France Energy Pipeline & Data Quality Observatory",
    layout="wide",
)

# --------------------------------------------------------------------------------------
# Design tokens
# --------------------------------------------------------------------------------------
INK = "#16242B"
MUTED = "#5D6C73"
RULE = "#D5DDDA"
GRID = "#E1E7E4"
PAPER = "#F4F6F5"
TEAL = "#1F7A6D"
WIND = "#2F6DB5"
SOLAR = "#E9A23B"
HYDRO = "#4DA3A0"
BIO = "#7E9B4E"
NUCLEAR = "#7B6AA8"
THERMAL = "#8A9399"
ALERT = "#B5483A"
FONT_STACK = "Hanken Grotesk, Helvetica Neue, Arial, sans-serif"

CSS_TOKENS = (
    ":root{"
    f"--ink:{INK};--muted:{MUTED};--rule:{RULE};--paper:{PAPER};"
    f"--teal:{TEAL};--wind:{WIND};--solar:{SOLAR};--alert:{ALERT};"
    "}"
)

CSS_RULES = """
@import url('https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;500;600&family=Newsreader:opsz,wght@6..72,400;6..72,500&display=swap');

html, body, .stApp, [data-testid="stAppViewContainer"] {
    background: var(--paper);
    color: var(--ink);
    font-family: 'Hanken Grotesk', 'Helvetica Neue', Arial, sans-serif;
}
[data-testid="stHeader"] { background: transparent; }
#MainMenu, footer { visibility: hidden; }
.block-container { max-width: 1320px; padding-top: 2.4rem; padding-bottom: 4rem; }

[data-testid="stSidebar"] { background: #E8EDEB; border-right: 1px solid var(--rule); }
[data-testid="stSidebar"] h3 {
    font-family: 'Newsreader', Georgia, serif !important;
    font-weight: 500 !important;
    font-size: 1.3rem !important;
}
.side-note { font-size: .88rem; line-height: 1.55; color: var(--muted); }
.side-note b { color: var(--ink); font-weight: 600; }
.side-note code {
    font-size: .8rem;
    background: rgba(22,36,43,.06);
    padding: 1px 5px;
    border-radius: 3px;
}

div.hero { margin-bottom: 1.6rem; }
div.hero h1 {
    font-family: 'Newsreader', Georgia, serif !important;
    font-weight: 500 !important;
    font-size: 2.75rem !important;
    letter-spacing: -0.015em;
    line-height: 1.08 !important;
    margin: 0 0 .6rem 0 !important;
    padding: 0 !important;
}
div.hero p.lede { font-size: 1.12rem; max-width: 60ch; margin: 0 0 .5rem 0; }
div.hero p.src { font-size: .86rem; color: var(--muted); margin: 0; }

button[data-baseweb="tab"] {
    font-family: inherit;
    font-size: 1rem;
    color: var(--muted);
    padding: .6rem 0;
    margin-right: 2rem;
    background: transparent;
}
button[data-baseweb="tab"][aria-selected="true"] { color: var(--ink); font-weight: 600; }
div[data-baseweb="tab-highlight"] { background-color: var(--teal); height: 2px; }
div[data-baseweb="tab-border"] { background-color: var(--rule); }

[data-testid="stWidgetLabel"] p { font-size: .85rem; color: var(--muted); }
div[data-baseweb="select"] > div,
div[data-baseweb="input"] > div { background: #fff; border-color: var(--rule); border-radius: 4px; }
.stButton button, .stDownloadButton button {
    border-radius: 4px;
    border: 1px solid var(--ink);
    background: transparent;
    color: var(--ink);
    font-weight: 500;
}
.stButton button:hover, .stDownloadButton button:hover {
    background: var(--ink);
    color: #fff;
    border-color: var(--ink);
}
[data-testid="stDataFrame"] { border: 1px solid var(--rule); border-radius: 4px; }

.kpis {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    border-top: 1px solid var(--ink);
    border-bottom: 1px solid var(--rule);
    margin: 1.4rem 0 2.2rem 0;
}
.kpi { padding: 1.1rem 1.4rem 1.2rem 1.4rem; border-left: 1px solid var(--rule); }
.kpi:first-child { border-left: 0; padding-left: 0; }
.kpi .l { font-size: .85rem; color: var(--muted); margin-bottom: .45rem; }
.kpi .v {
    font-family: 'Newsreader', Georgia, serif;
    font-size: 2.15rem;
    font-weight: 500;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
}
.kpi .v.txt { font-size: 1.5rem; line-height: 1.3; }
.kpi .v .u {
    font-family: 'Hanken Grotesk', sans-serif;
    font-size: .85rem;
    color: var(--muted);
    margin-left: .35rem;
}
.kpi .n {
    font-size: .83rem;
    color: var(--teal);
    margin-top: .35rem;
    font-variant-numeric: tabular-nums;
}
.kpi .n.warn { color: var(--alert); }

.sec { margin: .4rem 0 .6rem 0; }
.sec h3 {
    font-family: 'Newsreader', Georgia, serif !important;
    font-weight: 500 !important;
    font-size: 1.4rem !important;
    letter-spacing: -0.005em;
    margin: 0 !important;
    padding: 0 !important;
}
.sec p { font-size: .9rem; color: var(--muted); margin: .2rem 0 0 0; max-width: 70ch; }
.gap { height: 1.6rem; }
"""


def inject_style() -> None:
    """Inject global CSS (fonts, tabs, KPI band, widgets)."""
    st.markdown(f"<style>{CSS_TOKENS}{CSS_RULES}</style>", unsafe_allow_html=True)


# --------------------------------------------------------------------------------------
# Presentation helpers
# --------------------------------------------------------------------------------------
def fr_int(value: float) -> str:
    """Format an integer with narrow no-break spaces as thousands separator."""
    return f"{value:,.0f}".replace(",", "\u202f")


def fr_dec(value: float, digits: int = 1) -> str:
    """Format a decimal number with French separators."""
    return f"{value:,.{digits}f}".replace(",", "\u202f").replace(".", ",")


def section(title: str, note: str = "") -> None:
    """Render a section heading with an optional one-line explanation."""
    note_html = f"<p>{html.escape(note)}</p>" if note else ""
    st.markdown(
        f'<div class="sec"><h3>{html.escape(title)}</h3>{note_html}</div>',
        unsafe_allow_html=True,
    )


def spacer() -> None:
    """Vertical breathing room between blocks."""
    st.markdown('<div class="gap"></div>', unsafe_allow_html=True)


def kpi_band(items: list[dict[str, Any]]) -> None:
    """Render a horizontal band of indicators separated by thin vertical rules.

    Each item accepts: label, value, unit (optional), note (optional), text (bool),
    warn (bool, colours the note as an alert).
    """
    cells = []
    for item in items:
        unit = f'<span class="u">{html.escape(item["unit"])}</span>' if item.get("unit") else ""
        note_cls = "n warn" if item.get("warn") else "n"
        note = (
            f'<div class="{note_cls}">{html.escape(item["note"])}</div>' if item.get("note") else ""
        )
        value_cls = "v txt" if item.get("text") else "v"
        cells.append(
            '<div class="kpi">'
            f'<div class="l">{html.escape(item["label"])}</div>'
            f'<div class="{value_cls}">{html.escape(str(item["value"]))}{unit}</div>'
            f"{note}</div>"
        )
    st.markdown(f'<div class="kpis">{"".join(cells)}</div>', unsafe_allow_html=True)


def style_fig(fig: go.Figure, height: int, axes: bool = True) -> go.Figure:
    """Apply the shared Plotly look: transparent canvas, quiet grid, legend on top."""
    fig.update_layout(
        height=height,
        margin={"r": 8, "t": 8, "l": 0, "b": 8},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": FONT_STACK, "color": INK, "size": 13},
        hoverlabel={
            "bgcolor": "#FFFFFF",
            "bordercolor": RULE,
            "font": {"family": FONT_STACK, "size": 13, "color": INK},
        },
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "x": 0,
            "title_text": "",
            "bgcolor": "rgba(0,0,0,0)",
        },
    )
    if axes:
        fig.update_xaxes(showgrid=False, linecolor=RULE, ticks="outside", tickcolor=RULE)
        fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor="rgba(0,0,0,0)")
    return fig


def show_fig(fig: go.Figure) -> None:
    """Display a Plotly figure without the floating toolbar."""
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def get_postgres_dsn() -> str:
    """Resolve PostgreSQL DSN from Streamlit Cloud secrets (if set) or local `.env`."""
    try:
        secrets = st.secrets
        if "DATABASE_URL" in secrets:
            return str(secrets["DATABASE_URL"])
        if "POSTGRES_HOST" in secrets:
            host = secrets["POSTGRES_HOST"]
            port = int(secrets.get("POSTGRES_PORT", 5432))
            db = secrets["POSTGRES_DB"]
            user = secrets["POSTGRES_USER"]
            password = secrets["POSTGRES_PASSWORD"]
            sslmode = secrets.get("POSTGRES_SSLMODE", "require")
            return f"postgresql://{user}:{password}@{host}:{port}/{db}?sslmode={sslmode}"
    except Exception:
        pass
    return get_settings().postgres_dsn


# --------------------------------------------------------------------------------------
# Data loading
# --------------------------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner="Chargement des marts PostGIS...")
def load_energy_mart() -> tuple[pd.DataFrame, dict[str, Any]]:
    """Query daily regional renewable KPIs and PostGIS GeoJSON geometries."""
    dsn = get_postgres_dsn()
    query = """
    SELECT
        date_paris,
        code_insee_region,
        region_name,
        total_intervals,
        valid_consumption_intervals,
        is_full_day,
        wind_mwh::double precision AS wind_mwh,
        solar_mwh::double precision AS solar_mwh,
        wind_solar_mwh::double precision AS wind_solar_mwh,
        hydro_mwh::double precision AS hydro_mwh,
        bioenergy_mwh::double precision AS bioenergy_mwh,
        total_renewable_mwh::double precision AS total_renewable_mwh,
        nuclear_mwh::double precision AS nuclear_mwh,
        thermal_mwh::double precision AS thermal_mwh,
        consumption_mwh::double precision AS consumption_mwh,
        wind_solar_coverage_pct::double precision AS wind_solar_coverage_pct,
        total_renewable_coverage_pct::double precision AS total_renewable_coverage_pct,
        area_km2::double precision AS area_km2,
        wind_solar_density_mwh_per_1000km2::double precision
            AS wind_solar_density_mwh_per_1000km2,
        centroid_lon::double precision AS centroid_lon,
        centroid_lat::double precision AS centroid_lat,
        last_measured_at_utc
    FROM marts.mart_regional_renewable_daily
    ORDER BY date_paris DESC, region_name ASC;
    """
    geo_query = """
    SELECT
        code_insee_region,
        region_name,
        ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.01)) AS geojson_str
    FROM staging.stg_fr_regions
    WHERE is_continental_rte_grid = TRUE
    ORDER BY code_insee_region;
    """
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(query)
        cols = [desc.name for desc in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)

        cur.execute(geo_query)
        geo_rows = cur.fetchall()

    df["date_paris"] = pd.to_datetime(df["date_paris"]).dt.date

    features = [
        {
            "type": "Feature",
            "id": row[0],
            "properties": {"code_insee_region": row[0], "region_name": row[1]},
            "geometry": json.loads(row[2]),
        }
        for row in geo_rows
    ]
    geojson = {"type": "FeatureCollection", "features": features}
    return df, geojson


@st.cache_data(ttl=300, show_spinner="Chargement du mart d'audit qualité...")
def load_quality_mart() -> pd.DataFrame:
    """Query daily regional Data Quality KPIs from `marts.mart_data_quality_audit`."""
    dsn = get_postgres_dsn()
    query = """
    SELECT
        date_paris,
        code_insee_region,
        region_name,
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
        is_partial_current_day,
        ingestion_latency_minutes::double precision AS ingestion_latency_minutes,
        hours_since_last_measurement::double precision AS hours_since_last_measurement,
        quality_status,
        last_measured_at_utc,
        last_ingested_at
    FROM marts.mart_data_quality_audit
    ORDER BY date_paris DESC, region_name ASC;
    """
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(query)
        cols = [desc.name for desc in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
    df["date_paris"] = pd.to_datetime(df["date_paris"]).dt.date
    return df


# --------------------------------------------------------------------------------------
# Tab 1: regional mix
# --------------------------------------------------------------------------------------
def render_energy_tab(df: pd.DataFrame, geojson: dict[str, Any]) -> None:
    """Render the regional renewable mix for Metropolitan France."""
    available_dates = sorted(df["date_paris"].unique(), reverse=True)
    full_days = sorted(df.loc[df["is_full_day"], "date_paris"].unique(), reverse=True)
    default_date = full_days[0] if full_days else available_dates[0]
    default_idx = available_dates.index(default_date)

    metric_options = {
        "wind_solar_coverage_pct": "Couverture éolien + solaire (%)",
        "total_renewable_coverage_pct": "Couverture EnR totale (%)",
        "wind_mwh": "Production éolienne (MWh)",
        "solar_mwh": "Production solaire (MWh)",
        "wind_solar_density_mwh_per_1000km2": "Densité éolien + solaire (MWh / 1 000 km²)",
    }

    col_f1, col_f2 = st.columns([1, 2])
    with col_f1:
        selected_date = st.selectbox(
            "Jour opérationnel (Europe/Paris)",
            options=available_dates,
            index=default_idx,
            format_func=lambda d: f"{d} (jour complet)" if d in full_days else f"{d} (en cours)",
        )
    with col_f2:
        selected_metric = st.selectbox(
            "Indicateur cartographié",
            options=list(metric_options.keys()),
            format_func=lambda k: metric_options[k],
        )

    day_df = df[df["date_paris"] == selected_date].copy()
    total_wind = day_df["wind_mwh"].sum()
    total_solar = day_df["solar_mwh"].sum()
    total_conso = day_df["consumption_mwh"].sum()
    national_ws_pct = ((total_wind + total_solar) / total_conso * 100.0) if total_conso > 0 else 0.0
    top_row = day_df.sort_values("wind_solar_coverage_pct", ascending=False).iloc[0]

    kpi_band(
        [
            {"label": "Production éolienne", "value": fr_int(total_wind), "unit": "MWh"},
            {"label": "Production solaire", "value": fr_int(total_solar), "unit": "MWh"},
            {
                "label": "Part éolien + solaire dans la consommation",
                "value": fr_dec(national_ws_pct),
                "unit": "%",
                "note": "France continentale",
            },
            {
                "label": "Région en tête",
                "value": str(top_row["region_name"]),
                "text": True,
                "note": f"{fr_dec(top_row['wind_solar_coverage_pct'])} % de sa consommation",
            },
        ]
    )

    col_map, col_bar = st.columns([1.2, 1.0], gap="large")
    with col_map:
        section(
            "Carte régionale",
            f"{metric_options[selected_metric]}, le {selected_date}. "
            "Géométries PostGIS en EPSG:4326, surfaces en Lambert-93.",
        )
        fig_map = px.choropleth_map(
            day_df,
            geojson=geojson,
            locations="code_insee_region",
            featureidkey="properties.code_insee_region",
            color=selected_metric,
            hover_name="region_name",
            hover_data={
                "code_insee_region": False,
                "wind_mwh": ":,.1f",
                "solar_mwh": ":,.1f",
                "consumption_mwh": ":,.1f",
                "wind_solar_coverage_pct": ":.2f",
                "area_km2": ":,.0f",
            },
            color_continuous_scale=["#EEF4F1", "#BFDCCB", "#72B59C", "#2A8071", "#12494F"],
            map_style="carto-positron",
            zoom=4.4,
            center={"lat": 46.6, "lon": 2.4},
            opacity=0.85,
            labels={selected_metric: metric_options[selected_metric]},
        )
        fig_map.update_traces(marker_line_width=0.8, marker_line_color="#FFFFFF")
        fig_map.update_coloraxes(
            colorbar={"thickness": 10, "len": 0.55, "title": {"text": ""}, "outlinewidth": 0}
        )
        style_fig(fig_map, height=480, axes=False)
        fig_map.update_layout(margin={"r": 0, "t": 0, "l": 0, "b": 0})
        show_fig(fig_map)

    with col_bar:
        section("Éolien et solaire par région", "Production du jour, en MWh, classée par total.")
        bar_df = day_df.sort_values("wind_solar_mwh", ascending=True)
        fig_bar = px.bar(
            bar_df,
            x=["wind_mwh", "solar_mwh"],
            y="region_name",
            orientation="h",
            barmode="stack",
            labels={"value": "Énergie (MWh)", "region_name": "", "variable": ""},
            color_discrete_map={"wind_mwh": WIND, "solar_mwh": SOLAR},
        )
        fig_bar.for_each_trace(
            lambda t: t.update(name="Éolien" if t.name == "wind_mwh" else "Solaire")
        )
        style_fig(fig_bar, height=480)
        fig_bar.update_layout(bargap=0.35)
        show_fig(fig_bar)

    spacer()
    section(f"Détail régional du {selected_date}")
    display_cols = [
        "region_name",
        "wind_mwh",
        "solar_mwh",
        "total_renewable_mwh",
        "consumption_mwh",
        "wind_solar_coverage_pct",
        "total_renewable_coverage_pct",
        "wind_solar_density_mwh_per_1000km2",
        "area_km2",
    ]
    detail = day_df[display_cols].sort_values("wind_solar_coverage_pct", ascending=False)
    st.dataframe(
        detail,
        width="stretch",
        hide_index=True,
        column_config={
            "region_name": st.column_config.TextColumn("Région"),
            "wind_mwh": st.column_config.NumberColumn("Éolien (MWh)", format="%.0f"),
            "solar_mwh": st.column_config.NumberColumn("Solaire (MWh)", format="%.0f"),
            "total_renewable_mwh": st.column_config.NumberColumn(
                "EnR totales (MWh)", format="%.0f"
            ),
            "consumption_mwh": st.column_config.NumberColumn("Consommation (MWh)", format="%.0f"),
            "wind_solar_coverage_pct": st.column_config.ProgressColumn(
                "Couverture éolien + solaire",
                format="%.1f %%",
                min_value=0,
                max_value=float(max(100.0, detail["wind_solar_coverage_pct"].max())),
            ),
            "total_renewable_coverage_pct": st.column_config.NumberColumn(
                "Couverture EnR (%)", format="%.1f"
            ),
            "wind_solar_density_mwh_per_1000km2": st.column_config.NumberColumn(
                "Densité (MWh / 1 000 km²)", format="%.1f"
            ),
            "area_km2": st.column_config.NumberColumn("Surface (km²)", format="%.0f"),
        },
    )
    st.download_button(
        label="Télécharger le CSV (Power BI / Excel)",
        data=detail.to_csv(index=False).encode("utf-8"),
        file_name=f"france_renewable_daily_{selected_date}.csv",
        mime="text/csv",
    )


# --------------------------------------------------------------------------------------
# Tab 2: regional time series
# --------------------------------------------------------------------------------------
SOURCE_OPTIONS = {
    "wind_mwh": ("Éolien", WIND),
    "solar_mwh": ("Solaire", SOLAR),
    "hydro_mwh": ("Hydraulique", HYDRO),
    "bioenergy_mwh": ("Bioénergies", BIO),
    "nuclear_mwh": ("Nucléaire", NUCLEAR),
    "thermal_mwh": ("Thermique", THERMAL),
}

COVERAGE_OPTIONS = {
    "wind_solar_coverage_pct": ("Éolien + solaire", "wind_solar_mwh"),
    "total_renewable_coverage_pct": ("EnR totales", "total_renewable_mwh"),
}

NATIONAL_LABEL = "Moyenne France continentale"
NO_COMPARISON_LABEL = "Aucune comparaison"


def pooled_pct(frame: pd.DataFrame, numerator_col: str) -> float:
    """Coverage over a period: total production divided by total consumption."""
    conso = frame["consumption_mwh"].sum()
    return float(frame[numerator_col].sum() / conso * 100.0) if conso > 0 else float("nan")


def render_timeseries_tab(df: pd.DataFrame) -> None:
    """Follow one region over several days and compare it with a reference."""
    regions = sorted(df["region_name"].unique())
    min_d, max_d = df["date_paris"].min(), df["date_paris"].max()
    default_start = max(min_d, max_d - timedelta(days=13))

    row1 = st.columns([1.2, 1.3, 1.3, 1.2])
    with row1[0]:
        region = st.selectbox("Région", options=regions, key="ts_region")
    with row1[1]:
        date_range = st.date_input(
            "Période",
            value=(default_start, max_d),
            min_value=min_d,
            max_value=max_d,
            format="DD/MM/YYYY",
            key="ts_range",
        )
    with row1[2]:
        comparison = st.selectbox(
            "Comparer avec",
            options=[NATIONAL_LABEL, NO_COMPARISON_LABEL] + [r for r in regions if r != region],
            key="ts_compare",
        )
    with row1[3]:
        coverage_key = st.selectbox(
            "Indicateur de couverture",
            options=list(COVERAGE_OPTIONS.keys()),
            format_func=lambda k: COVERAGE_OPTIONS[k][0],
            key="ts_coverage",
        )

    row2 = st.columns([2.6, 1.4])
    with row2[0]:
        source_keys = st.multiselect(
            "Filières affichées",
            options=list(SOURCE_OPTIONS.keys()),
            default=["wind_mwh", "solar_mwh"],
            format_func=lambda k: SOURCE_OPTIONS[k][0],
            key="ts_sources",
        )
    with row2[1]:
        st.markdown('<div style="height:1.9rem"></div>', unsafe_allow_html=True)
        include_partial = st.toggle(
            "Inclure le jour en cours (incomplet)", value=False, key="ts_partial"
        )

    if not isinstance(date_range, (tuple, list)) or len(date_range) != 2:
        st.info("Choisissez une date de début et une date de fin pour afficher la série.")
        return
    start, end = date_range

    period = df[(df["date_paris"] >= start) & (df["date_paris"] <= end)]
    if not include_partial:
        period = period[period["is_full_day"]]
    reg = period[period["region_name"] == region].sort_values("date_paris")
    if reg.empty:
        st.info("Aucun jour disponible pour cette région sur la période choisie.")
        return

    coverage_label, numerator_col = COVERAGE_OPTIONS[coverage_key]

    # Comparison series (daily) and pooled value over the period.
    comp_series: pd.Series | None = None
    comp_pooled: float | None = None
    if comparison == NATIONAL_LABEL:
        grouped = period.groupby("date_paris").agg(
            num=(numerator_col, "sum"), conso=("consumption_mwh", "sum")
        )
        grouped = grouped[grouped["conso"] > 0]
        comp_series = grouped["num"] / grouped["conso"] * 100.0
        comp_pooled = pooled_pct(period, numerator_col)
    elif comparison != NO_COMPARISON_LABEL:
        other = period[period["region_name"] == comparison].sort_values("date_paris")
        comp_series = other.set_index("date_paris")[coverage_key]
        comp_pooled = pooled_pct(other, numerator_col)

    region_pct = pooled_pct(reg, numerator_col)
    best = reg.loc[reg[coverage_key].idxmax()]
    low = reg.loc[reg[coverage_key].idxmin()]
    total_ws = reg["wind_solar_mwh"].sum()

    items: list[dict[str, Any]] = [
        {
            "label": "Jours analysés",
            "value": str(len(reg)),
            "note": f"du {reg['date_paris'].min():%d/%m/%Y} au {reg['date_paris'].max():%d/%m/%Y}",
        },
        {"label": "Éolien + solaire sur la période", "value": fr_int(total_ws), "unit": "MWh"},
        {
            "label": f"Couverture {coverage_label.lower()}",
            "value": fr_dec(region_pct),
            "unit": "%",
            "note": "production totale / consommation totale",
        },
    ]
    if comp_pooled is not None and pd.notna(comp_pooled):
        gap = region_pct - comp_pooled
        comp_name = comparison.lower() if comparison == NATIONAL_LABEL else comparison
        items.append(
            {
                "label": f"Écart avec {comp_name}",
                "value": f"{gap:+.1f}".replace(".", ","),
                "unit": "pts",
                "note": f"référence à {fr_dec(comp_pooled)} %",
                "warn": gap < 0,
            }
        )
    low_note = f"{fr_dec(low[coverage_key])} % le {low['date_paris']:%d/%m}"
    items.append(
        {
            "label": "Meilleur jour",
            "value": f"{best['date_paris']:%d/%m}",
            "note": f"{fr_dec(best[coverage_key])} % (plus bas : {low_note})",
        }
    )
    kpi_band(items)

    col_cov, col_mix = st.columns(2, gap="large")

    with col_cov:
        section(
            f"Couverture {coverage_label.lower()}",
            f"Part de la consommation de {region} couverte chaque jour.",
        )
        fig_cov = go.Figure()
        fig_cov.add_trace(
            go.Scatter(
                x=reg["date_paris"],
                y=reg[coverage_key],
                name=region,
                mode="lines+markers",
                line={"color": TEAL, "width": 3},
                marker={"size": 7},
                hovertemplate="%{x|%d/%m/%Y}<br>%{y:.1f} %<extra>" + region + "</extra>",
            )
        )
        if comp_series is not None and not comp_series.empty:
            fig_cov.add_trace(
                go.Scatter(
                    x=comp_series.index,
                    y=comp_series.values,
                    name=comparison,
                    mode="lines+markers",
                    line={"color": THERMAL, "width": 2, "dash": "dot"},
                    marker={"size": 5},
                    hovertemplate="%{x|%d/%m/%Y}<br>%{y:.1f} %<extra>" + comparison + "</extra>",
                )
            )
        style_fig(fig_cov, height=400)
        fig_cov.update_yaxes(title_text="% de la consommation", rangemode="tozero")
        fig_cov.update_xaxes(tickformat="%d/%m", title_text="")
        fig_cov.update_layout(hovermode="x unified")
        show_fig(fig_cov)

    with col_mix:
        section(
            "Production par filière et consommation",
            "Les jours incomplets apparaissent en teinte atténuée.",
        )
        fig_mix = go.Figure()
        opacity = [1.0 if full else 0.45 for full in reg["is_full_day"]]
        for key in source_keys:
            label, color = SOURCE_OPTIONS[key]
            fig_mix.add_trace(
                go.Bar(
                    x=reg["date_paris"],
                    y=reg[key],
                    name=label,
                    marker={"color": color, "opacity": opacity},
                    hovertemplate="%{y:,.0f} MWh<extra>" + label + "</extra>",
                )
            )
        fig_mix.add_trace(
            go.Scatter(
                x=reg["date_paris"],
                y=reg["consumption_mwh"],
                name="Consommation",
                mode="lines+markers",
                line={"color": INK, "width": 2},
                marker={"size": 5},
                hovertemplate="%{y:,.0f} MWh<extra>Consommation</extra>",
            )
        )
        style_fig(fig_mix, height=400)
        fig_mix.update_layout(barmode="stack", bargap=0.3, hovermode="x unified")
        fig_mix.update_yaxes(title_text="Énergie (MWh)")
        fig_mix.update_xaxes(tickformat="%d/%m", title_text="")
        show_fig(fig_mix)

    spacer()
    section(f"Détail quotidien, {region}")
    table_cols = [
        "date_paris",
        "wind_mwh",
        "solar_mwh",
        "hydro_mwh",
        "bioenergy_mwh",
        "total_renewable_mwh",
        "consumption_mwh",
        "wind_solar_coverage_pct",
        "total_renewable_coverage_pct",
        "is_full_day",
    ]
    table = reg[table_cols].sort_values("date_paris", ascending=False)
    st.dataframe(
        table,
        width="stretch",
        hide_index=True,
        column_config={
            "date_paris": st.column_config.DateColumn("Jour", format="DD/MM/YYYY"),
            "wind_mwh": st.column_config.NumberColumn("Éolien (MWh)", format="%.0f"),
            "solar_mwh": st.column_config.NumberColumn("Solaire (MWh)", format="%.0f"),
            "hydro_mwh": st.column_config.NumberColumn("Hydraulique (MWh)", format="%.0f"),
            "bioenergy_mwh": st.column_config.NumberColumn("Bioénergies (MWh)", format="%.0f"),
            "total_renewable_mwh": st.column_config.NumberColumn(
                "EnR totales (MWh)", format="%.0f"
            ),
            "consumption_mwh": st.column_config.NumberColumn("Consommation (MWh)", format="%.0f"),
            "wind_solar_coverage_pct": st.column_config.ProgressColumn(
                "Couverture éolien + solaire",
                format="%.1f %%",
                min_value=0,
                max_value=float(max(100.0, table["wind_solar_coverage_pct"].max())),
            ),
            "total_renewable_coverage_pct": st.column_config.NumberColumn(
                "Couverture EnR (%)", format="%.1f"
            ),
            "is_full_day": st.column_config.CheckboxColumn("Jour complet"),
        },
    )
    st.download_button(
        label="Télécharger la série (CSV)",
        data=table.to_csv(index=False).encode("utf-8"),
        file_name=f"france_renewable_series_{region.lower().replace(' ', '_')}_{start}_{end}.csv",
        mime="text/csv",
    )


# --------------------------------------------------------------------------------------
# Tab 3: data quality
# --------------------------------------------------------------------------------------
def render_quality_tab(qa_df: pd.DataFrame) -> None:
    """Render the Data Quality Observatory from `mart_data_quality_audit`."""
    closed_days = qa_df[~qa_df["is_partial_current_day"]]
    avg_completeness = closed_days["completeness_pct"].mean() if not closed_days.empty else 0.0
    total_nulls = int(qa_df["null_any_core_metric_count"].sum())
    total_anomalies = int(qa_df["anomaly_rows_count"].sum())
    latest_lag = qa_df.sort_values("last_measured_at_utc", ascending=False).iloc[0][
        "ingestion_latency_minutes"
    ]
    critical_count = int((qa_df["quality_status"] == "CRITICAL").sum())

    kpi_band(
        [
            {
                "label": "Complétude moyenne",
                "value": fr_dec(avg_completeness, 2),
                "unit": "%",
                "note": "jours clos uniquement",
            },
            {"label": "Valeurs nulles détectées", "value": fr_int(total_nulls)},
            {
                "label": "Anomalies physiques",
                "value": fr_int(total_anomalies),
                "note": "puissances inférieures à 0 MW",
                "warn": total_anomalies > 0,
            },
            {
                "label": "Latence d'ingestion",
                "value": fr_dec(latest_lag),
                "unit": "min",
                "note": "dernier lot reçu",
            },
            {
                "label": "Alertes critiques",
                "value": fr_int(critical_count),
                "note": "jours-régions en statut CRITICAL",
                "warn": critical_count > 0,
            },
        ]
    )

    col_heat, col_trend = st.columns([1.3, 1.0], gap="large")
    with col_heat:
        section(
            "Matrice de complétude",
            "Part des 96 pas de 15 minutes reçus pour chaque région et chaque jour.",
        )
        pivot = qa_df.pivot(index="region_name", columns="date_paris", values="completeness_pct")
        pivot = pivot.reindex(sorted(pivot.columns), axis=1)
        pivot.columns = [f"{c:%d/%m}" for c in pivot.columns]
        fig_heat = px.imshow(
            pivot,
            text_auto=".1f",
            color_continuous_scale=[
                [0.0, ALERT],
                [0.85, "#E9C46A"],
                [0.95, "#A9D1BF"],
                [1.0, TEAL],
            ],
            zmin=0,
            zmax=100,
            aspect="auto",
            labels={"x": "Jour (Europe/Paris)", "y": "", "color": "Complétude (%)"},
        )
        fig_heat.update_traces(xgap=2, ygap=2)
        fig_heat.update_coloraxes(
            colorbar={"thickness": 10, "len": 0.6, "title": {"text": ""}, "outlinewidth": 0}
        )
        style_fig(fig_heat, height=450, axes=False)
        fig_heat.update_xaxes(side="bottom", showgrid=False)
        show_fig(fig_heat)

    with col_trend:
        section("Nulls et anomalies par jour", "Nombre de pas de 15 minutes concernés.")
        daily_qa = (
            qa_df.groupby("date_paris", as_index=False)[
                ["null_any_core_metric_count", "anomaly_rows_count"]
            ]
            .sum()
            .sort_values("date_paris")
        )
        fig_qa = px.bar(
            daily_qa,
            x="date_paris",
            y=["null_any_core_metric_count", "anomaly_rows_count"],
            barmode="group",
            labels={"date_paris": "", "value": "Pas de 15 min", "variable": ""},
            color_discrete_map={
                "null_any_core_metric_count": SOLAR,
                "anomaly_rows_count": ALERT,
            },
        )
        fig_qa.for_each_trace(
            lambda t: t.update(
                name="Valeurs nulles" if t.name == "null_any_core_metric_count" else "MW < 0"
            )
        )
        style_fig(fig_qa, height=450)
        fig_qa.update_layout(bargap=0.3)
        fig_qa.update_xaxes(tickformat="%d/%m")
        show_fig(fig_qa)

    spacer()
    section("Journal d'audit quotidien", "Table source : marts.mart_data_quality_audit.")
    status_filter = st.multiselect(
        "Filtrer par statut qualité",
        options=["OK", "WARNING", "CRITICAL"],
        default=["OK", "WARNING", "CRITICAL"],
    )
    filtered_qa = qa_df[qa_df["quality_status"].isin(status_filter)]
    audit_cols = [
        "date_paris",
        "region_name",
        "quality_status",
        "observed_intervals",
        "valid_intervals",
        "expected_intervals",
        "completeness_pct",
        "null_any_core_metric_count",
        "anomaly_rows_count",
        "ingestion_latency_minutes",
        "is_partial_current_day",
    ]
    st.dataframe(
        filtered_qa[audit_cols],
        width="stretch",
        hide_index=True,
        column_config={
            "date_paris": st.column_config.DateColumn("Jour", format="DD/MM/YYYY"),
            "region_name": st.column_config.TextColumn("Région"),
            "quality_status": st.column_config.TextColumn("Statut"),
            "observed_intervals": st.column_config.NumberColumn("Pas observés"),
            "valid_intervals": st.column_config.NumberColumn("Pas valides"),
            "expected_intervals": st.column_config.NumberColumn("Pas attendus"),
            "completeness_pct": st.column_config.ProgressColumn(
                "Complétude", format="%.1f %%", min_value=0, max_value=100
            ),
            "null_any_core_metric_count": st.column_config.NumberColumn("Nulls"),
            "anomaly_rows_count": st.column_config.NumberColumn("Anomalies"),
            "ingestion_latency_minutes": st.column_config.NumberColumn(
                "Latence (min)", format="%.1f"
            ),
            "is_partial_current_day": st.column_config.CheckboxColumn("Jour en cours"),
        },
    )


# --------------------------------------------------------------------------------------
# App
# --------------------------------------------------------------------------------------
def main() -> None:
    """Render the main Streamlit application."""
    inject_style()

    st.markdown(
        '<div class="hero">'
        "<h1>Énergie renouvelable en France</h1>"
        '<p class="lede">Production éolienne et solaire par région, et fiabilité des données '
        "qui l'alimentent.</p>"
        '<p class="src">Source : ODRE / RTE, éCO2mix régional au pas de 15 minutes. '
        "Stockage PostGIS, transformations et contrôles qualité avec dbt Core.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.markdown("### Contrôles")
        if st.button("Actualiser les données", width="stretch"):
            st.cache_data.clear()
            st.rerun()
        st.markdown(
            '<div class="side-note">'
            "<p><b>Périmètre RTE continental</b><br>"
            "12 régions métropolitaines. La Corse (INSEE 94) est une zone non interconnectée "
            "gérée par EDF SEI.</p>"
            "<p><b>Projections</b><br>"
            "Géométries : <code>EPSG:4326</code> (WGS84)<br>"
            "Surfaces en km² : <code>EPSG:2154</code> (Lambert-93)</p>"
            "</div>",
            unsafe_allow_html=True,
        )

    try:
        energy_df, geojson = load_energy_mart()
        qa_df = load_quality_mart()
    except Exception as exc:
        st.error(
            "Impossible de lire les tables `marts.*` dans PostgreSQL/PostGIS. "
            "Vérifiez que `docker compose up -d`, `ingest` et `dbt run` ont bien été exécutés."
        )
        st.exception(exc)
        return

    if energy_df.empty or qa_df.empty:
        st.warning("Aucune donnée disponible. Lancez `ingest` puis `dbt run`.")
        return

    tab_energy, tab_series, tab_qa = st.tabs(
        [
            "Mix renouvelable régional",
            "Série temporelle régionale",
            "Observatoire de la qualité des données",
        ]
    )
    with tab_energy:
        render_energy_tab(energy_df, geojson)
    with tab_series:
        render_timeseries_tab(energy_df)
    with tab_qa:
        render_quality_tab(qa_df)


if __name__ == "__main__":
    main()