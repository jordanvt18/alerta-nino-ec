"""Alerta Niño EC — Interactive Streamlit + Folium + Plotly Early Warning Dashboard."""

from __future__ import annotations

import json
from typing import Any

import folium
import geopandas as gpd
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from streamlit_folium import st_folium

from alerta_nino_ec.config import (
    DEFAULT_PATHS,
    RISK_COLORS,
    TEST_EVENT_WINDOWS,
)
from alerta_nino_ec.reports.pdf_generator import generate_canton_pdf_report
from alerta_nino_ec.risk.composite_index import MODEL_COL_MAP

st.set_page_config(
    page_title="Alerta Niño EC · Sistema de Alerta Temprana",
    page_icon="🌧️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.2rem; padding-bottom: 1.5rem; }
    .hero-banner {
        background: linear-gradient(120deg, #0f172a 0%, #0c4a6e 55%, #0369a1 100%);
        color: #f8fafc;
        padding: 1.1rem 1.4rem;
        border-radius: 12px;
        margin-bottom: 1rem;
    }
    .hero-title { font-size: 1.65rem; font-weight: 700; margin: 0; }
    .hero-sub { font-size: 0.92rem; color: #bae6fd; margin: 0.2rem 0 0 0; }
    .kpi-card {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 0.7rem 0.9rem;
        text-align: left;
    }
    .kpi-label {
        font-size: 0.75rem; color: #64748b;
        text-transform: uppercase; letter-spacing: 0.04em;
    }
    .kpi-value { font-size: 1.35rem; font-weight: 700; color: #0f172a; margin-top: 0.15rem; }
    .tier-badge {
        display: inline-block;
        padding: 0.22rem 0.65rem;
        border-radius: 999px;
        color: #ffffff;
        font-weight: 700;
        font-size: 0.85rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def load_dashboard_data() -> dict[str, Any]:
    """Load processed Parquet, GeoJSON, and JSON report artifacts."""
    paths = DEFAULT_PATHS
    data: dict[str, Any] = {
        "enso": pd.read_parquet(paths.enso_parquet),
        "precip_prov": pd.read_parquet(paths.precip_provincial_parquet),
        "clim": pd.read_parquet(paths.climatology_parquet),
        "op_fc": pd.read_parquet(paths.operational_forecasts_parquet),
        "backtest": pd.read_parquet(paths.backtest_predictions_parquet),
        "risk_op": pd.read_parquet(paths.canton_risk_parquet),
        "risk_ev": pd.read_parquet(paths.canton_risk_events_parquet),
        "cantons_gdf": gpd.read_file(paths.cantons_geojson).to_crs("EPSG:4326"),
        "metrics": pd.read_parquet(paths.reports / "event_validation_metrics.parquet"),
    }
    bench_path = paths.reports / "benchmark_pandas_vs_polars.json"
    data["benchmark"] = (
        json.loads(bench_path.read_text(encoding="utf-8")) if bench_path.exists() else {}
    )

    xval_path = paths.reports / "inamhi_vs_chirps_validation.json"
    data["xval"] = json.loads(xval_path.read_text(encoding="utf-8")) if xval_path.exists() else {}

    val_json = paths.reports / "event_validation_metrics.json"
    data["val_summary"] = (
        json.loads(val_json.read_text(encoding="utf-8")) if val_json.exists() else {}
    )

    man_path = paths.manifest_file
    data["manifest"] = json.loads(man_path.read_text(encoding="utf-8")) if man_path.exists() else {}
    return data


def _build_choropleth(
    cantons_gdf: gpd.GeoDataFrame,
    risk_slice: pd.DataFrame,
    selected_pcode: str,
) -> folium.Map:
    """Create interactive Folium choropleth with exact 4-tier semaphore colors."""
    merged = cantons_gdf[["pcode", "geometry"]].merge(
        risk_slice[
            [
                "pcode",
                "canton",
                "provincia",
                "region",
                "risk_index",
                "alert_level",
                "alert_color",
                "forecast_anom_mm",
                "forecast_anom_pct",
                "population_2022",
                "elevation_mean_m",
            ]
        ],
        on="pcode",
        how="left",
    )
    merged["risk_index"] = merged["risk_index"].fillna(0.0)
    merged["alert_level"] = merged["alert_level"].fillna("Verde")
    merged["alert_color"] = merged["alert_color"].fillna(RISK_COLORS["Verde"])
    merged["population_str"] = merged["population_2022"].fillna(0).map(lambda x: f"{int(x):,}")
    merged["anom_str"] = merged["forecast_anom_mm"].fillna(0).map(lambda x: f"{x:+.1f} mm")

    fmap = folium.Map(
        location=[-1.65, -79.2],
        zoom_start=6,
        tiles="OpenStreetMap",
        control_scale=True,
    )

    def style_fn(feature: dict[str, Any]) -> dict[str, Any]:
        props = feature["properties"]
        is_sel = props.get("pcode") == selected_pcode
        return {
            "fillColor": props.get("alert_color", RISK_COLORS["Verde"]),
            "color": "#0f172a" if is_sel else "#334155",
            "weight": 2.6 if is_sel else 0.5,
            "fillOpacity": 0.85 if is_sel else 0.72,
        }

    folium.GeoJson(
        merged.__geo_interface__,
        name="Riesgo Cantonal",
        style_function=style_fn,
        highlight_function=lambda _f: {"weight": 2.0, "color": "#0284c7", "fillOpacity": 0.9},
        tooltip=folium.GeoJsonTooltip(
            fields=[
                "canton",
                "provincia",
                "alert_level",
                "risk_index",
                "anom_str",
                "population_str",
            ],
            aliases=[
                "Cantón:",
                "Provincia:",
                "Semáforo:",
                "Índice (0–100):",
                "Anomalía lluvia:",
                "Población 2022:",
            ],
            localize=True,
            sticky=True,
        ),
    ).add_to(fmap)

    legend_html = """
    <div style="position: fixed; bottom: 26px; left: 26px; z-index: 9999;
                background: rgba(255,255,255,0.94); border: 1px solid #cbd5e1;
                border-radius: 8px; padding: 8px 12px; font-size: 12px; color: #0f172a;">
      <b>Semáforo de Riesgo (0–100)</b><br/>
      <span style="color:#22c55e;">■</span> Verde (&lt; 25) · Bajo<br/>
      <span style="color:#eab308;">■</span> Amarillo (25–50) · Moderado<br/>
      <span style="color:#f97316;">■</span> Naranja (50–75) · Alto<br/>
      <span style="color:#ef4444;">■</span> Rojo (≥ 75) · Crítico
    </div>
    """
    fmap.get_root().html.add_child(folium.Element(legend_html))
    return fmap


def _plot_enso_timeline(enso_df: pd.DataFrame) -> go.Figure:
    """Create Plotly figure of ONI, RONI, and Niño 1+2 with official CPC thresholds."""
    df = enso_df.dropna(subset=["date"]).sort_values("date").copy()
    df["date"] = pd.to_datetime(df["date"])

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.08,
        row_heights=[0.6, 0.4],
        subplot_titles=(
            "ONI & RONI — Índices Oceánicos Oficiales NOAA CPC (1950–Presente)",
            "Anomalía SST Niño 1+2 (costa de Ecuador) vs Niño 3.4 (Pacífico central)",
        ),
    )

    fig.add_trace(
        go.Scatter(
            x=df["date"],
            y=df["oni"],
            name="ONI (ERSSTv6)",
            line={"color": "#dc2626", "width": 1.8},
            hovertemplate="%{x|%Y-%m}<br>ONI: %{y:+.2f} °C<extra></extra>",
        ),
        row=1,
        col=1,
    )
    if "roni" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df["date"],
                y=df["roni"],
                name="RONI (Oficial PNS 26-05)",
                line={"color": "#ea580c", "width": 1.4, "dash": "dash"},
                hovertemplate="%{x|%Y-%m}<br>RONI: %{y:+.2f} °C<extra></extra>",
            ),
            row=1,
            col=1,
        )

    for thresh, color, label in (
        (0.5, "#ef4444", "El Niño (+0.5)"),
        (-0.5, "#2563eb", "La Niña (-0.5)"),
        (1.5, "#991b1b", "Fuerte (+1.5)"),
        (2.0, "#7f1d1d", "Muy fuerte (+2.0)"),
    ):
        fig.add_hline(
            y=thresh,
            line_dash="dot",
            line_color=color,
            line_width=1,
            annotation_text=label,
            annotation_position="right",
            row=1,
            col=1,
        )

    # Highlight held-out El Niño test events
    for ev_name, (start_s, end_s) in TEST_EVENT_WINDOWS.items():
        fig.add_vrect(
            x0=start_s,
            x1=end_s,
            fillcolor="#fecaca",
            opacity=0.22,
            line_width=0,
            annotation_text=f"Test {ev_name}",
            annotation_position="top left",
            row=1,
            col=1,
        )
        fig.add_vrect(
            x0=start_s,
            x1=end_s,
            fillcolor="#fecaca",
            opacity=0.18,
            line_width=0,
            row=2,
            col=1,
        )

    fig.add_trace(
        go.Scatter(
            x=df["date"],
            y=df["nino12_anom"],
            name="Niño 1+2 (costa Ecuador)",
            line={"color": "#0f766e", "width": 1.5},
        ),
        row=2,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=df["date"],
            y=df["nino34_anom"],
            name="Niño 3.4 (Pacífico central)",
            line={"color": "#4f46e5", "width": 1.2},
            opacity=0.8,
        ),
        row=2,
        col=1,
    )
    fig.add_hline(y=0.0, line_color="#64748b", line_width=0.8, row=2, col=1)

    fig.update_layout(
        height=600,
        hovermode="x unified",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.03, "x": 0},
        margin={"l": 45, "r": 25, "t": 65, "b": 40},
        template="plotly_white",
    )
    fig.update_yaxes(title_text="Anomalía (°C)", row=1, col=1)
    fig.update_yaxes(title_text="Anomalía (°C)", row=2, col=1)
    return fig


def main() -> None:
    """Render the Alerta Niño EC Streamlit application."""
    if not DEFAULT_PATHS.canton_risk_parquet.exists():
        st.error(
            "No se encontraron datos procesados. Ejecute primero `uv run alerta-nino run-all`."
        )
        return

    data = load_dashboard_data()
    enso_df: pd.DataFrame = data["enso"]
    risk_op: pd.DataFrame = data["risk_op"]
    risk_ev: pd.DataFrame = data["risk_ev"]
    op_fc: pd.DataFrame = data["op_fc"]
    backtest: pd.DataFrame = data["backtest"]
    precip_prov: pd.DataFrame = data["precip_prov"]
    cantons_gdf: gpd.GeoDataFrame = data["cantons_gdf"]
    metrics_df: pd.DataFrame = data["metrics"]
    benchmark: dict[str, Any] = data["benchmark"]
    xval: dict[str, Any] = data["xval"]
    val_summary: dict[str, Any] = data["val_summary"]

    latest_enso = enso_df.dropna(subset=["oni"]).sort_values("date").iloc[-1]
    latest_date_str = pd.to_datetime(latest_enso["date"]).strftime("%Y-%m")
    latest_n12 = enso_df.dropna(subset=["nino12_anom"]).sort_values("date").iloc[-1]

    # Header banner
    st.markdown(
        f"""
        <div class="hero-banner">
            <div class="hero-title">🌧️ Alerta Niño EC — Sistema de Alerta Temprana para Ecuador</div>
            <div class="hero-sub">
                Monitoreo NOAA CPC (ONI · RONI · Niño 1+2) · Precipitación INAMHI/CHIRPS v2 ·
                Pronóstico 1–6 meses (GB + PyTorch TFT-LSTM) ·
                Riesgo Cantonal (último ENSO: {latest_date_str})
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Sidebar controls
    with st.sidebar:
        st.header("⚙️ Controles del Sistema")
        mode = st.radio(
            "Modo de visualización",
            options=["Pronóstico operativo", "Replay histórico El Niño"],
            index=0,
        )

        if mode == "Pronóstico operativo":
            model_options = list(MODEL_COL_MAP.keys())
            selected_model = st.selectbox("Modelo de pronóstico", model_options, index=0)
            period_options = [
                ("peak_1_3m", "Pico 1–3 meses"),
                ("peak_1_6m", "Pico 1–6 meses"),
                ("h=1", "Horizonte +1 mes"),
                ("h=2", "Horizonte +2 meses"),
                ("h=3", "Horizonte +3 meses"),
                ("h=4", "Horizonte +4 meses"),
                ("h=5", "Horizonte +5 meses"),
                ("h=6", "Horizonte +6 meses"),
            ]
            selected_period = st.selectbox(
                "Horizonte temporal",
                options=[p[0] for p in period_options],
                format_func=lambda k: dict(period_options)[k],
                index=0,
            )
            active_risk = risk_op[
                (risk_op["model"] == selected_model) & (risk_op["period_key"] == selected_period)
            ].copy()
        else:
            ev_options = ["1997-98", "2015-16", "2023-24"]
            selected_period = st.selectbox("Evento El Niño", ev_options, index=0)
            ev_models = [
                "Observado (CHIRPS v2)",
                "Ensemble (GB + TFT)",
                "Gradient Boosting",
                "TFT-LSTM (PyTorch)",
            ]
            selected_model = st.selectbox("Serie / Modelo", ev_models, index=0)
            active_risk = risk_ev[
                (risk_ev["model"] == selected_model) & (risk_ev["period_key"] == selected_period)
            ].copy()

        regions = ["Todas", "Costa", "Sierra", "Amazonía", "Insular"]
        selected_region = st.selectbox("Filtrar por región natural", regions, index=0)
        if selected_region != "Todas":
            active_risk = active_risk[active_risk["region"] == selected_region].copy()

        active_risk = active_risk.sort_values("risk_index", ascending=False).reset_index(drop=True)
        prov_list = ["Todas"] + sorted(active_risk["provincia"].dropna().unique().tolist())
        selected_prov_filter = st.selectbox("Provincia", prov_list, index=0)
        map_risk = (
            active_risk
            if selected_prov_filter == "Todas"
            else active_risk[active_risk["provincia"] == selected_prov_filter].copy()
        )
        if map_risk.empty:
            map_risk = active_risk

        canton_labels = {
            f"{r['canton']} ({r['provincia']})": str(r["pcode"]) for _, r in map_risk.iterrows()
        }
        chosen_label = st.selectbox(
            "Cantón para ficha y reporte PDF",
            options=list(canton_labels.keys()),
            index=0,
        )
        selected_pcode = canton_labels[chosen_label]
        selected_row = map_risk[map_risk["pcode"] == selected_pcode].iloc[0]

        model_col = MODEL_COL_MAP.get(selected_model, "pred_ens_mm")
        prov_fc_for_pdf = op_fc[op_fc["station_id"] == selected_row["prov_pcode"]].copy()
        pdf_bytes = generate_canton_pdf_report(
            selected_row,
            prov_fc_for_pdf,
            enso_df,
            model_col=model_col if model_col in prov_fc_for_pdf.columns else "pred_ens_mm",
        )
        safe_canton = str(selected_row["canton"]).lower().replace(" ", "_")
        st.download_button(
            label=f"📄 Descargar PDF: {selected_row['canton']}",
            data=pdf_bytes,
            file_name=f"alerta_nino_{safe_canton}_{selected_period}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
        st.caption(
            "Herramienta técnica de apoyo; no sustituye alertas oficiales de SNGR, INAMHI ni ERFEN."
        )

    # Top KPI strip
    high_alert_count = int(active_risk["alert_level"].isin(["Naranja", "Rojo"]).sum())
    pop_exposed = int(
        active_risk.loc[
            active_risk["alert_level"].isin(["Naranja", "Rojo"]), "population_2022"
        ].sum()
    )
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.markdown(
        f'<div class="kpi-card"><div class="kpi-label">ONI ({latest_date_str})</div>'
        f'<div class="kpi-value">{float(latest_enso["oni"]):+.2f} °C</div></div>',
        unsafe_allow_html=True,
    )
    k2.markdown(
        f'<div class="kpi-card"><div class="kpi-label">RONI Oficial CPC</div>'
        f'<div class="kpi-value">{float(latest_enso["roni"]):+.2f} °C</div></div>',
        unsafe_allow_html=True,
    )
    k3.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Niño 1+2 (Costa EC)</div>'
        f'<div class="kpi-value">{float(latest_n12["nino12_anom"]):+.2f} °C</div></div>',
        unsafe_allow_html=True,
    )
    k4.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Cantones Naranja/Rojo</div>'
        f'<div class="kpi-value">{high_alert_count} / {len(active_risk)}</div></div>',
        unsafe_allow_html=True,
    )
    k5.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Población en alerta alta</div>'
        f'<div class="kpi-value">{pop_exposed:,}</div></div>',
        unsafe_allow_html=True,
    )

    st.write("")
    tab_map, tab_enso, tab_rain, tab_val = st.tabs(
        [
            "🗺️ Mapa de Riesgo Cantonal",
            "🌊 Evolución ENSO (NOAA)",
            "📊 Lluvia Observada vs Pronosticada",
            "🧪 Validación, Benchmark y Limitaciones",
        ]
    )

    # TAB 1: Choropleth Map + Canton Detail
    with tab_map:
        col_map, col_info = st.columns([1.75, 1.0])
        with col_map:
            st.subheader(
                f"Mapa Coroplético Cantonal — {selected_model} ({selected_row['target_label']})"
            )
            fmap = _build_choropleth(cantons_gdf, map_risk, selected_pcode)
            st_folium(fmap, height=540, width=None, returned_objects=[])
        with col_info:
            tier = str(selected_row["alert_level"])
            badge_color = RISK_COLORS.get(tier, "#64748b")
            st.subheader(f"Ficha Cantonal: {selected_row['canton']}")
            st.markdown(
                f'<span class="tier-badge" style="background:{badge_color};">'
                f"SEMÁFORO {tier.upper()} · {float(selected_row['risk_index']):.1f}/100</span>",
                unsafe_allow_html=True,
            )
            st.write("")
            c1, c2 = st.columns(2)
            c1.metric(
                "Anomalía lluvia",
                f"{float(selected_row['forecast_anom_mm']):+.1f} mm",
                f"{float(selected_row['forecast_anom_pct']):+.1f}%",
            )
            c2.metric(
                "Lluvia est. / normal",
                f"{float(selected_row['forecast_precip_mm']):.0f} mm",
                f"Normal {float(selected_row['clim_mean_mm']):.0f} mm",
            )
            c3, c4 = st.columns(2)
            c3.metric("Población (2022)", f"{int(round(float(selected_row['population_2022']))):,}")
            c4.metric("Elevación media", f"{float(selected_row['elevation_mean_m']):,.0f} m")

            comp_df = pd.DataFrame(
                {
                    "Componente": [
                        "Peligro (H)",
                        "Zonas bajas (L)",
                        "Densidad (D)",
                        "Exposición (E)",
                        "Riesgo (R)",
                    ],
                    "Puntaje": [
                        float(selected_row["hazard_score"]),
                        float(selected_row["lowland_score"]),
                        float(selected_row["density_score"]),
                        float(selected_row["exposure_score"]),
                        float(selected_row["risk_index"]),
                    ],
                }
            )
            fig_comp = px.bar(
                comp_df,
                x="Puntaje",
                y="Componente",
                orientation="h",
                range_x=[0, 100],
                color="Puntaje",
                color_continuous_scale=["#22c55e", "#eab308", "#f97316", "#ef4444"],
                height=210,
            )
            fig_comp.update_layout(
                margin={"l": 10, "r": 10, "t": 10, "b": 10},
                coloraxis_showscale=False,
                yaxis={
                    "categoryorder": "array",
                    "categoryarray": list(reversed(comp_df["Componente"])),
                },
            )
            st.plotly_chart(fig_comp, use_container_width=True)

            st.caption("Top 12 cantones por índice de riesgo compuesto:")
            top_tbl = (
                active_risk[
                    [
                        "canton",
                        "provincia",
                        "alert_level",
                        "risk_index",
                        "forecast_anom_mm",
                        "population_2022",
                    ]
                ]
                .head(12)
                .copy()
            )
            top_tbl.columns = [
                "Cantón",
                "Provincia",
                "Semáforo",
                "Riesgo",
                "Anom (mm)",
                "Pob. 2022",
            ]
            st.dataframe(top_tbl, hide_index=True, use_container_width=True, height=230)

    # TAB 2: ENSO Timeline
    with tab_enso:
        st.subheader("Evolución Histórica de Índices ENSO (NOAA CPC)")
        st.plotly_chart(_plot_enso_timeline(enso_df), use_container_width=True)
        st.info(
            "Nota científica (NWS/CPC PNS 26-05, 2026): NOAA CPC adoptó oficialmente el "
            "**RONI** (Relative Oceanic Niño Index) junto al ONI tradicional para corregir "
            "el calentamiento de fondo de los océanos tropicales. En Ecuador, el índice "
            "**Niño 1+2** es el indicador regional más cercano a la respuesta pluviométrica de "
            "la Costa."
        )
        recent_tbl = (
            enso_df.dropna(subset=["oni"])
            .sort_values("date", ascending=False)
            .head(12)[
                ["date", "oni", "roni", "nino12_anom", "nino34_anom", "oni_phase", "oni_intensity"]
            ]
            .copy()
        )
        recent_tbl["date"] = pd.to_datetime(recent_tbl["date"]).dt.strftime("%Y-%m")
        st.dataframe(recent_tbl, hide_index=True, use_container_width=True)

    # TAB 3: Observed vs Forecasted Rainfall by Province
    with tab_rain:
        st.subheader("Precipitación Mensual Observada vs Pronosticada por Provincia")
        prov_names = sorted(op_fc["provincia"].unique().tolist())
        default_idx = prov_names.index("Guayas") if "Guayas" in prov_names else 0
        c_p, c_v = st.columns([1.2, 1.8])
        with c_p:
            chosen_prov = st.selectbox("Seleccione provincia", prov_names, index=default_idx)
        with c_v:
            rain_view = st.radio(
                "Vista",
                [
                    "Pronóstico operativo 1–6 meses",
                    "Validación histórica (1997-98, 2015-16, 2023-24)",
                ],
                horizontal=True,
            )

        if rain_view == "Pronóstico operativo 1–6 meses":
            p_fc = op_fc[op_fc["provincia"] == chosen_prov].sort_values("horizon").copy()
            p_fc["target_str"] = pd.to_datetime(p_fc["target_date"]).dt.strftime("%Y-%m")
            hist = (
                precip_prov[precip_prov["provincia"] == chosen_prov]
                .sort_values("date")
                .tail(18)
                .copy()
            )
            hist["date_str"] = pd.to_datetime(hist["date"]).dt.strftime("%Y-%m")

            fig_r = go.Figure()
            fig_r.add_trace(
                go.Scatter(
                    x=hist["date_str"],
                    y=hist["precip_mm"],
                    name="Observado (CHIRPS v2)",
                    line={"color": "#0f172a", "width": 2.2},
                )
            )
            fig_r.add_trace(
                go.Scatter(
                    x=p_fc["target_str"],
                    y=p_fc["y_clim_mean_mm"],
                    name="Normal climatológica",
                    line={"color": "#94a3b8", "width": 1.6, "dash": "dot"},
                )
            )
            ens_mm = (p_fc["y_clim_mean_mm"] + p_fc["pred_ens_mm"]).clip(lower=0.0)
            ens_lo = (p_fc["y_clim_mean_mm"] + p_fc["ens_lower_mm"]).clip(lower=0.0)
            ens_hi = (p_fc["y_clim_mean_mm"] + p_fc["ens_upper_mm"]).clip(lower=0.0)
            fig_r.add_trace(
                go.Scatter(
                    x=pd.concat([p_fc["target_str"], p_fc["target_str"][::-1]]),
                    y=pd.concat([ens_hi, ens_lo[::-1]]),
                    fill="toself",
                    fillcolor="rgba(2, 132, 199, 0.16)",
                    line={"color": "rgba(255,255,255,0)"},
                    name="Banda 80% (conformal)",
                )
            )
            fig_r.add_trace(
                go.Scatter(
                    x=p_fc["target_str"],
                    y=ens_mm,
                    name="Ensemble (GB + TFT-LSTM)",
                    line={"color": "#0284c7", "width": 2.6},
                    mode="lines+markers",
                )
            )
            fig_r.add_trace(
                go.Scatter(
                    x=p_fc["target_str"],
                    y=(p_fc["y_clim_mean_mm"] + p_fc["pred_gb_mm"]).clip(lower=0.0),
                    name="Gradient Boosting",
                    line={"color": "#f97316", "width": 1.6, "dash": "dash"},
                )
            )
            fig_r.add_trace(
                go.Scatter(
                    x=p_fc["target_str"],
                    y=(p_fc["y_clim_mean_mm"] + p_fc["pred_tft_mm"]).clip(lower=0.0),
                    name="TFT-LSTM (PyTorch)",
                    line={"color": "#7c3aed", "width": 1.6, "dash": "dashdot"},
                )
            )
            fig_r.update_layout(
                height=440,
                template="plotly_white",
                hovermode="x unified",
                yaxis_title="Precipitación mensual (mm)",
                title=f"Pronóstico operativo 1–6 meses — {chosen_prov}",
                legend={"orientation": "h", "yanchor": "bottom", "y": 1.02},
            )
            st.plotly_chart(fig_r, use_container_width=True)
        else:
            c_e, c_h = st.columns(2)
            with c_e:
                ev_pick = st.selectbox(
                    "Evento El Niño", ["1997-98", "2015-16", "2023-24"], index=0, key="rain_ev"
                )
            with c_h:
                h_pick = st.selectbox(
                    "Horizonte de anticipación (meses)", [1, 2, 3, 4, 5, 6], index=0, key="rain_h"
                )
            bt_sub = backtest[
                (backtest["provincia"] == chosen_prov)
                & (backtest["event_name"] == ev_pick)
                & (backtest["horizon"] == h_pick)
            ].sort_values("target_date")
            fig_bt = go.Figure()
            fig_bt.add_trace(
                go.Bar(
                    x=bt_sub["target_date"],
                    y=bt_sub["y_anom_mm"],
                    name="Anomalía observada (CHIRPS v2)",
                    marker_color="#0f172a",
                    opacity=0.72,
                )
            )
            fig_bt.add_trace(
                go.Scatter(
                    x=bt_sub["target_date"],
                    y=bt_sub["pred_ens_mm"],
                    name="Ensemble (GB+TFT)",
                    line={"color": "#0284c7", "width": 2.4},
                    mode="lines+markers",
                )
            )
            fig_bt.add_trace(
                go.Scatter(
                    x=bt_sub["target_date"],
                    y=bt_sub["pred_gb_mm"],
                    name="Gradient Boosting",
                    line={"color": "#f97316", "width": 1.6, "dash": "dash"},
                )
            )
            fig_bt.add_trace(
                go.Scatter(
                    x=bt_sub["target_date"],
                    y=bt_sub["pred_tft_mm"],
                    name="TFT-LSTM",
                    line={"color": "#7c3aed", "width": 1.6, "dash": "dot"},
                )
            )
            fig_bt.add_trace(
                go.Scatter(
                    x=bt_sub["target_date"],
                    y=bt_sub["pred_pers_mm"],
                    name="Persistencia",
                    line={"color": "#94a3b8", "width": 1.2},
                )
            )
            fig_bt.update_layout(
                height=430,
                template="plotly_white",
                hovermode="x unified",
                yaxis_title="Anomalía de precipitación (mm/mes)",
                title=(
                    f"Validación fuera de muestra — {chosen_prov} · "
                    f"El Niño {ev_pick} (h=+{h_pick}m)"
                ),
                legend={"orientation": "h", "yanchor": "bottom", "y": 1.02},
            )
            st.plotly_chart(fig_bt, use_container_width=True)

    # TAB 4: Validation Metrics, Benchmark & Limitations
    with tab_val:
        st.subheader("Validación por Eventos El Niño (1997-98 · 2015-16 · 2023-24)")
        slice_pick = st.selectbox(
            "Nivel de agregación",
            ["overall", "costa_overall", "event", "costa_event", "horizon", "region"],
            format_func=lambda s: {
                "overall": "Nacional (todos los eventos)",
                "costa_overall": "Región Costa (todos los eventos)",
                "event": "Por evento (nacional)",
                "costa_event": "Por evento (Costa)",
                "horizon": "Por horizonte (h=1..6)",
                "region": "Por región natural",
            }[s],
        )
        m_sub = metrics_df[metrics_df["slice_type"] == slice_pick].copy()
        st.dataframe(m_sub.drop(columns=["slice_type"]), hide_index=True, use_container_width=True)

        fig_ss = px.bar(
            m_sub[m_sub["model"] != "Climatología"],
            x="slice_value",
            y="skill_score_mae",
            color="model",
            barmode="group",
            title="Skill Score MAE vs Climatología (> 0 supera la climatología)",
            labels={
                "slice_value": "Subconjunto",
                "skill_score_mae": "Skill Score (1 - MAE/MAE_clim)",
            },
            height=340,
            template="plotly_white",
        )
        fig_ss.add_hline(y=0.0, line_color="#0f172a", line_width=1.2)
        st.plotly_chart(fig_ss, use_container_width=True)

        st.divider()
        st.subheader("⚡ Benchmark Pandas vs Polars (datos reales CHIRPS v2 Ecuador)")
        if benchmark.get("benchmarks"):
            b_df = pd.DataFrame(benchmark["benchmarks"])
            eq_label = "✅ Sí" if benchmark["all_equivalent"] else "⚠️ Revisar"
            st.caption(
                f"Filas procesadas: **{benchmark['dataset_rows']:,}** · "
                f"Pandas {benchmark['pandas_version']} vs Polars {benchmark['polars_version']} · "
                f"Warmup: {benchmark['warmup_runs']} · "
                f"Repeticiones: {benchmark['timed_repeats']} · "
                f"Equivalencia numérica: {eq_label}"
            )
            fig_b = px.bar(
                b_df,
                x="operation",
                y=["pandas_sec", "polars_sec"],
                barmode="group",
                title="Tiempo medio de ejecución (segundos, menor es mejor)",
                height=300,
                template="plotly_white",
            )
            st.plotly_chart(fig_b, use_container_width=True)
            st.dataframe(
                b_df[
                    [
                        "label",
                        "pandas_sec",
                        "polars_sec",
                        "speedup_polars_vs_pandas",
                        "pandas_peak_mb",
                        "polars_peak_mb",
                    ]
                ],
                hide_index=True,
                use_container_width=True,
            )

        if xval.get("stations_compared", 0) > 0:
            st.subheader("Validación cruzada INAMHI/WMO (GHCN-Daily) vs CHIRPS v2")
            st.write(
                f"Estaciones comparadas: **{xval['stations_compared']}** "
                f"({xval['total_station_months']:,} estación-meses) · "
                f"Correlación r agrupada: **{xval['pooled_pearson_r']:.3f}** · "
                f"MAE agrupado: **{xval['pooled_mae_mm']:.1f} mm** · "
                f"Sesgo: **{xval['pooled_bias_mm']:+.1f} mm**"
            )

        if val_summary.get("device_used"):
            st.caption(
                f"Dispositivo de entrenamiento PyTorch registrado: `{val_summary['device_used']}`"
            )

        st.divider()
        st.subheader("⚠️ Limitaciones y Alcance Científico")
        st.markdown(
            "- **No sustituye alertas oficiales:** Este sistema es una herramienta abierta de "
            "apoyo técnico; las decisiones de emergencia corresponden a **SNGR**, **INAMHI** y "
            "el **Comité Nacional ERFEN**.\n"
            "- **Variabilidad regional y diversidad ENSO:** La teleconexión ENSO-lluvia es más "
            "fuerte en la **Costa** y **Galápagos** en eventos canónicos del Pacífico oriental "
            "(ej. 1997-98) que en eventos del Pacífico central (2015-16) o en **Sierra/Amazonía**, "
            "donde predominan convección local y efectos orográficos andinos.\n"
            "- **Sin modelado hidrodinámico:** El índice compuesto por cantón combina anomalía "
            "de lluvia, elevación (DEM) y densidad poblacional; no simula caudales fluviales, "
            "mareas de sicigia ni diques/obras de drenaje.\n"
            "- **Cobertura INAMHI:** Cuando el portal `datosabiertos.gob.ec` restringe descargas "
            "automatizadas, el pipeline recurre a estaciones WMO/INAMHI vía NOAA NCEI GHCN-Daily "
            "y al respaldo satelital **CHIRPS v2** (WFP/HDX)."
        )


if __name__ == "__main__":
    main()
