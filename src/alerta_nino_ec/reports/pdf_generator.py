"""Generate downloadable 2-page executive PDF bulletins per Ecuadorian canton."""

from __future__ import annotations

import io
import math
from datetime import UTC, datetime
from html import escape as html_escape

import matplotlib

matplotlib.use("Agg")
from typing import Any

import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from alerta_nino_ec.config import RISK_COLORS, TEST_EVENT_WINDOWS
from alerta_nino_ec.pages.build_site import (
    ACTION_PROFILES,
    EMERGENCY_CONTACTS,
    INAMHI_ALERTS_URL,
    LAST_PROTOCOL_VERIFIED_DATE,
    MONTH_NAMES_ES,
    OFFICIAL_ALERTS_STATUS,
    PREVENTIVE_DISCLAIMER,
    build_share_url,
    resolve_action_guide,
    validate_official_alerts_status,
)

STAGE_LABELS_PDF: dict[str, str] = {
    "preparacion": "Antes / Preparación",
    "evento": "Evento observado",
    "recuperacion": "Recuperación",
}
EXP_LABELS_PDF: dict[str, str] = {
    "zona_baja": "Zona baja (< 300 m)",
    "ladera": "Ladera (≥ 300 m)",
}
ENV_LABELS_PDF: dict[str, str] = {"urbano": "Urbano", "rural": "Rural"}


def _make_forecast_chart(
    prov_forecasts: pd.DataFrame,
    provincia: str,
    model_col: str,
    wet_ratio: float,
) -> io.BytesIO:
    """Render 1–6 month provincial rainfall forecast vs climatology PNG in memory."""
    sub = prov_forecasts.sort_values("horizon").copy()
    labels = [pd.to_datetime(d).strftime("%Y-%m") for d in sub["target_date"]]
    clim = (sub["y_clim_mean_mm"].to_numpy(dtype=float) * wet_ratio).clip(min=0.0)
    pred = (clim + sub[model_col].to_numpy(dtype=float) * wet_ratio).clip(min=0.0)

    fig, ax = plt.subplots(figsize=(6.8, 2.35), dpi=160)
    x = range(len(labels))
    width = 0.36
    ax.bar(
        [i - width / 2 for i in x], clim, width=width, color="#94a3b8", label="Normal climatológica"
    )
    ax.bar(
        [i + width / 2 for i in x], pred, width=width, color="#0284c7", label="Pronóstico ajustado"
    )
    ymax = max(float(clim.max()), float(pred.max()), 1.0)
    ax.set_ylim(0.0, ymax * 1.26)
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("Precipitación (mm/mes)", fontsize=8)
    ax.set_title(
        f"Pronóstico mensual a 1–6 meses — {provincia} (escala cantonal)",
        fontsize=9.5,
        fontweight="bold",
        pad=8,
    )
    ax.grid(axis="y", alpha=0.3, linestyle="--")
    ax.legend(fontsize=7.8, frameon=False, ncol=2, loc="upper center")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def _format_ym_es(val: object) -> str:
    """Format timestamp or YYYY-MM string as short Spanish month-year label."""
    ts = pd.to_datetime(val)
    return f"{MONTH_NAMES_ES.get(int(ts.month), str(ts.month))} {int(ts.year)}"


def _format_event_window_es(period_key: str) -> str:
    """Return human-readable Spanish reference window for a known ENSO event key."""
    win = TEST_EVENT_WINDOWS.get(period_key)
    if not win:
        return period_key
    return f"{_format_ym_es(win[0])} – {_format_ym_es(win[1])}"


def _finite_float_or_none(row: pd.Series, col: str) -> float | None:
    """Extract a finite float from ``row[col]`` or return ``None`` if absent/NaN."""
    if col not in row.index:
        return None
    raw = row[col]
    if raw is None or pd.isna(raw):
        return None
    val = float(raw)
    return val if math.isfinite(val) else None


def _make_historical_anomaly_chart(
    backtest_df: pd.DataFrame,
    provincia: str,
    prov_pcode: str,
    period_key: str,
    model_name: str,
    model_col: str,
    wet_ratio: float,
) -> io.BytesIO | None:
    """Render monthly historical anomaly series strictly inside a held-out El Niño event."""
    if backtest_df.empty:
        return None
    sub = backtest_df.copy()
    if "event_name" in sub.columns:
        sub = sub[sub["event_name"] == period_key]
    if "horizon" in sub.columns:
        sub = sub[sub["horizon"] == 1]
    if "station_id" in sub.columns:
        sub = sub[sub["station_id"] == prov_pcode]
    elif "provincia" in sub.columns:
        sub = sub[sub["provincia"] == provincia]
    if sub.empty or "target_date" not in sub.columns:
        return None

    win = TEST_EVENT_WINDOWS.get(period_key)
    sub["target_date"] = pd.to_datetime(sub["target_date"])
    if win:
        sub = sub[
            (sub["target_date"] >= pd.Timestamp(win[0]))
            & (sub["target_date"] <= pd.Timestamp(win[1]))
        ]
    sub = sub.sort_values("target_date")
    if sub.empty:
        return None

    series_col = "y_anom_mm" if model_name == "Observado (CHIRPS v2)" else model_col
    if series_col not in sub.columns:
        return None

    labels = [d.strftime("%Y-%m") for d in sub["target_date"]]
    x = list(range(len(labels)))
    fig, ax = plt.subplots(figsize=(6.8, 2.35), dpi=160)

    if "y_anom_mm" in sub.columns:
        obs_vals = sub["y_anom_mm"].to_numpy(dtype=float) * wet_ratio
        ax.bar(
            x,
            obs_vals,
            width=0.62,
            color="#94a3b8",
            alpha=0.72,
            label="Observado CHIRPS v2 (anomalía)",
        )
    if series_col != "y_anom_mm":
        mod_vals = sub[series_col].to_numpy(dtype=float) * wet_ratio
        ax.plot(
            x,
            mod_vals,
            color="#1d4ed8",
            linewidth=2.0,
            marker="o",
            markersize=3.2,
            label=f"{model_name} (h=1)",
        )

    ax.axhline(0.0, color="#475569", linewidth=0.7)
    y_vals = []
    if "y_anom_mm" in sub.columns:
        y_vals.extend(list(sub["y_anom_mm"].to_numpy(dtype=float) * wet_ratio))
    if series_col != "y_anom_mm":
        y_vals.extend(list(sub[series_col].to_numpy(dtype=float) * wet_ratio))
    ymin_a = min(0.0, min(y_vals) if y_vals else 0.0)
    ymax_a = max(1.0, max(y_vals) if y_vals else 1.0)
    span_a = max(10.0, ymax_a - ymin_a)
    ax.set_ylim(ymin_a - span_a * 0.06, ymax_a + span_a * 0.28)
    step = 2 if len(labels) > 10 else 1
    ax.set_xticks(x[::step])
    ax.set_xticklabels(labels[::step], fontsize=7.5, rotation=20)
    ax.set_ylabel("Anomalía (mm/mes)", fontsize=8)
    ax.set_title(
        f"Serie histórica mensual — El Niño {period_key} — {provincia} (escala cantonal)",
        fontsize=9.2,
        fontweight="bold",
        pad=8,
    )
    ax.grid(axis="y", alpha=0.3, linestyle="--")
    ax.legend(fontsize=7.3, frameon=False, ncol=2, loc="upper center")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def _make_enso_chart(
    enso_df: pd.DataFrame,
    event_window: tuple[str, str] | None = None,
    event_name: str | None = None,
) -> io.BytesIO | None:
    """Render ENSO indices either for recent 36 months (operational) or a specific event."""
    clean = enso_df.dropna(subset=["date"]).copy()
    if clean.empty:
        return None
    clean["date"] = pd.to_datetime(clean["date"])
    clean = clean.sort_values("date")

    if event_window is not None:
        start_ts, end_ts = pd.Timestamp(event_window[0]), pd.Timestamp(event_window[1])
        subset = clean[(clean["date"] >= start_ts) & (clean["date"] <= end_ts)].copy()
        if subset.empty:
            return None
        span_lbl = f"{_format_ym_es(subset['date'].min())} – {_format_ym_es(subset['date'].max())}"
        title = f"Índices ENSO históricos — El Niño {event_name or ''} ({span_lbl}, NOAA CPC)"
    else:
        subset = clean.tail(36).copy()
        if subset.empty:
            return None
        first_ym = subset["date"].min().strftime("%Y-%m")
        last_ym = subset["date"].max().strftime("%Y-%m")
        span_lbl = f"{first_ym} a {last_ym}"
        title = f"Evolución reciente de índices ENSO ({span_lbl}, NOAA CPC)"

    present_cols = [
        c for c in ("oni", "roni", "nino12_anom") if c in subset.columns and subset[c].notna().any()
    ]
    if not present_cols:
        return None

    dates = subset["date"]
    fig, ax = plt.subplots(figsize=(6.8, 2.2), dpi=160)
    ax.axhspan(0.5, 6.5, color="#fecaca", alpha=0.22, label="Umbral El Niño (≥ +0.5 °C)")
    ax.axhspan(-3.0, -0.5, color="#bfdbfe", alpha=0.22, label="Umbral La Niña (≤ -0.5 °C)")
    ax.axhline(0.0, color="#64748b", linewidth=0.7)
    ax.axhline(0.5, color="#ef4444", linewidth=0.8, linestyle="--")
    ax.axhline(-0.5, color="#3b82f6", linewidth=0.8, linestyle="--")
    if "oni" in present_cols:
        ax.plot(dates, subset["oni"], color="#dc2626", linewidth=1.8, label="ONI (ERSSTv6)")
    if "roni" in present_cols:
        ax.plot(
            dates,
            subset["roni"],
            color="#ea580c",
            linewidth=1.5,
            linestyle="-.",
            label="RONI (Oficial CPC)",
        )
    if "nino12_anom" in present_cols:
        ax.plot(
            dates,
            subset["nino12_anom"],
            color="#0f766e",
            linewidth=1.2,
            alpha=0.85,
            label="Niño 1+2",
        )

    ymin = min(-1.5, float(subset[present_cols].min().min()) - 0.3)
    raw_ymax = max(2.0, float(subset[present_cols].max().max()) + 0.45)
    ymax = raw_ymax + max(0.8, (raw_ymax - ymin) * 0.28)
    ax.set_ylim(ymin, ymax)
    ax.set_ylabel("Anomalía SST (°C)", fontsize=8)
    ax.set_title(title, fontsize=9.1, fontweight="bold")
    ax.tick_params(axis="x", labelsize=7.5, rotation=20)
    ax.legend(fontsize=7, frameon=False, ncol=3, loc="upper center")
    ax.grid(alpha=0.25, linestyle="--")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def _build_canton_pdf_story(
    canton_row: pd.Series,
    prov_forecasts: pd.DataFrame,
    enso_df: pd.DataFrame,
    model_col: str = "pred_ens_mm",
    backtest_df: pd.DataFrame | None = None,
    profile: str = "hogar",
    *,
    stage: str = "preparacion",
    exposicion: str = "auto",
    entorno: str = "auto",
    vista: str = "completa",
    freshness_meta: dict[str, Any] | None = None,
    official_alerts_meta: dict[str, Any] | None = None,
    locality_note: str | None = None,
) -> list[object]:
    """Assemble ReportLab flowables for a balanced 2-page preventive cantonal PDF."""
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleCustom",
        parent=styles["Title"],
        fontSize=14.2,
        leading=17.0,
        textColor=colors.HexColor("#0f172a"),
        alignment=0,
        spaceAfter=1,
    )
    subtitle_style = ParagraphStyle(
        "SubtitleCustom",
        parent=styles["Normal"],
        fontSize=7.5,
        leading=9.6,
        textColor=colors.HexColor("#475569"),
        spaceAfter=3,
    )
    disclaimer_style = ParagraphStyle(
        "DisclaimerCustom",
        parent=styles["Normal"],
        fontSize=7.4,
        leading=9.6,
        textColor=colors.HexColor("#78350f"),
    )
    hist_note_style = ParagraphStyle(
        "HistNoteCustom",
        parent=styles["Normal"],
        fontSize=7.6,
        leading=9.8,
        textColor=colors.HexColor("#1e3a8a"),
    )
    stale_style = ParagraphStyle(
        "StaleCustom",
        parent=styles["Normal"],
        fontSize=7.4,
        leading=9.4,
        textColor=colors.HexColor("#7c2d12"),
    )
    h2_style = ParagraphStyle(
        "H2Custom",
        parent=styles["Heading2"],
        fontSize=9.6,
        leading=11.6,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=4.0,
        spaceAfter=2.2,
    )
    body_style = ParagraphStyle(
        "BodyCustom",
        parent=styles["Normal"],
        fontSize=6.9,
        leading=8.7,
        textColor=colors.HexColor("#1e293b"),
    )
    small_style = ParagraphStyle(
        "SmallCustom",
        parent=styles["Normal"],
        fontSize=6.6,
        leading=8.2,
        textColor=colors.HexColor("#334155"),
    )
    footer_style = ParagraphStyle(
        "FooterCustom",
        parent=styles["Normal"],
        fontSize=6.5,
        leading=8.3,
        textColor=colors.HexColor("#475569"),
    )

    tier = str(canton_row["alert_level"])
    badge_hex = RISK_COLORS.get(tier, "#64748b")
    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    canton_name = str(canton_row["canton"])
    provincia = str(canton_row["provincia"])
    prov_pcode = str(canton_row["prov_pcode"])
    region = str(canton_row["region"])
    period_key = str(canton_row["period_key"])
    model_name = str(canton_row["model"])
    elev_m = float(canton_row["elevation_mean_m"])
    dens_v = float(canton_row.get("pop_density_hab_km2", 0.0))
    is_historical = period_key in TEST_EVENT_WINDOWS
    event_window_label = _format_event_window_es(period_key) if is_historical else ""
    wet_ratio = float(canton_row.get("canton_wet_ratio", 1.0))

    safe_profile = profile if profile in ACTION_PROFILES else "hogar"
    eff_stage = "preparacion" if is_historical else stage
    eff_exp = ("zona_baja" if elev_m < 300.0 else "ladera") if exposicion == "auto" else exposicion
    eff_env = ("urbano" if dens_v >= 150.0 else "rural") if entorno == "auto" else entorno
    guide = resolve_action_guide(safe_profile, stage=eff_stage, exposicion=eff_exp, entorno=eff_env)
    oa = validate_official_alerts_status(official_alerts_meta or OFFICIAL_ALERTS_STATUS)

    origin_ref = ""
    if not is_historical and not prov_forecasts.empty and "origin_date" in prov_forecasts.columns:
        origin_non_null = prov_forecasts["origin_date"].dropna()
        if not origin_non_null.empty:
            origin_ref = pd.to_datetime(origin_non_null).max().strftime("%Y-%m-%d")

    latest_enso_ref = ""
    if not is_historical and not enso_df.empty and "date" in enso_df.columns:
        enso_valid = enso_df.dropna(subset=["date"])
        if "oni" in enso_valid.columns and enso_valid["oni"].notna().any():
            enso_valid = enso_valid.dropna(subset=["oni"])
        if not enso_valid.empty:
            latest_enso_ref = _format_ym_es(pd.to_datetime(enso_valid["date"]).max())

    share_url = build_share_url(
        pcode=str(canton_row["pcode"]),
        perfil=safe_profile,
        mode="event" if is_historical else "operational",
        horizonte=None if is_historical else period_key,
        evento=period_key if is_historical else None,
        modelo=model_name,
        etapa=eff_stage,
        exposicion=exposicion,
        entorno=entorno,
        vista=vista,
    )

    elements: list[object] = []

    # Header banner
    header_title = (
        f"<b>ALERTA NIÑO EC</b><br/>Análisis Histórico — El Niño {period_key} — {canton_name}"
        if is_historical
        else f"<b>ALERTA NIÑO EC</b><br/>Guía Preventiva Cantonal — {canton_name}"
    )
    header_data = [
        [
            Paragraph(header_title, title_style),
            Paragraph(
                f"<b>NIVEL<br/>{tier.upper()}</b><br/>{float(canton_row['risk_index']):.1f} / 100",
                ParagraphStyle(
                    "Badge",
                    parent=styles["Normal"],
                    fontSize=10.2,
                    leading=12.4,
                    alignment=1,
                    textColor=colors.white,
                ),
            ),
        ]
    ]
    header_tbl = Table(header_data, colWidths=[5.4 * inch, 1.9 * inch])
    header_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#f1f5f9")),
                ("BACKGROUND", (1, 0), (1, 0), colors.HexColor(badge_hex)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(header_tbl)
    elements.append(Spacer(1, 3))

    if is_historical:
        sub_html = (
            f"Provincia: <b>{provincia}</b> · Región: <b>{region}</b> · "
            f"PCODE: <b>{canton_row['pcode']}</b> · Ventana: <b>{event_window_label}</b> · "
            f"Modelo: <b>{model_name}</b> · Generado: {generated_at} · "
            "<b>ANÁLISIS HISTÓRICO (NO ES AVISO VIGENTE)</b>"
        )
    else:
        origin_seg = f" · Emisión: <b>{origin_ref}</b>" if origin_ref else ""
        sub_html = (
            f"Provincia: <b>{provincia}</b> · Región: <b>{region}</b> · "
            f"PCODE: <b>{canton_row['pcode']}</b> · Horizonte: <b>{period_key} "
            f"({canton_row['target_label']})</b>{origin_seg} · Modelo: <b>{model_name}</b> · "
            f"Generado: {generated_at}"
        )
    elements.append(Paragraph(sub_html, subtitle_style))
    elements.append(Spacer(1, 2.5))

    # Prominent disclaimer + official alerts status + temporal boundary BEFORE KPIs
    disc_lead = (
        f"<b>ANÁLISIS HISTÓRICO (NO ES UN AVISO VIGENTE) — El Niño {period_key} "
        f"({event_window_label}).</b> "
        if is_historical
        else "<b>Aviso importante:</b> "
    )
    disclaimer_tbl = Table(
        [
            [
                Paragraph(
                    f"{disc_lead}{PREVENTIVE_DISCLAIMER}. Estado de alertas oficiales: "
                    f"<b>{oa['status_label']}</b>. Perspectiva climática mensual (1–6 meses); "
                    "NO reemplaza el pronóstico del tiempo a 24–72 h ni determina si una vía es "
                    "segura. Avisos oficiales INAMHI: "
                    f"<b>{INAMHI_ALERTS_URL}</b> · SNGR · ERFEN · Emergencias: <b>ECU 911</b>.",
                    disclaimer_style,
                )
            ]
        ],
        colWidths=[7.3 * inch],
    )
    disclaimer_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fef3c7")),
                ("BOX", (0, 0), (-1, -1), 0.9, colors.HexColor("#d97706")),
                ("LINEBEFORE", (0, 0), (0, -1), 3.0, colors.HexColor("#b45309")),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 4.2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.2),
            ]
        )
    )
    elements.append(disclaimer_tbl)
    elements.append(Spacer(1, 3.5))

    # Optional locality caveat or stale data alert on Page 1
    extra_notes: list[str] = []
    if locality_note:
        extra_notes.append(
            f"<b>Localidad consultada:</b> {html_escape(locality_note)}. "
            f"Escala cantonal ({canton_row['pcode']}): no existe desagregación parroquial "
            "ni comunal."
        )
    if freshness_meta and freshness_meta.get("overall_status") == "stale":
        stale_list = ", ".join(str(x) for x in freshness_meta.get("stale_feeds", []))
        extra_notes.append(
            f"<b>Advertencia de datos atrasados:</b> feeds desactualizados ({stale_list}). "
            "Verifica información reciente en INAMHI y SNGR."
        )
    if extra_notes:
        note_tbl = Table(
            [[Paragraph(" · ".join(extra_notes), stale_style)]], colWidths=[7.3 * inch]
        )
        note_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ffedd5")),
                    ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#c2410c")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        elements.append(note_tbl)
        elements.append(Spacer(1, 3.5))

    # KPI Summary grid (strict temporal labels; zero fallback to current ENSO in historical mode)
    anom_mm = float(canton_row["forecast_anom_mm"])
    anom_pct = float(canton_row["forecast_anom_pct"])
    fc_mm = float(canton_row["forecast_precip_mm"])
    cl_mm = float(canton_row["clim_mean_mm"])

    oni_v = _finite_float_or_none(canton_row, "oni")
    roni_v = _finite_float_or_none(canton_row, "roni")
    n12_v = _finite_float_or_none(canton_row, "nino12_anom")
    if is_historical:
        enso_lbl_1 = f"ONI / RONI ({period_key})"
        enso_lbl_2 = f"Niño 1+2 ({period_key})"
        if oni_v is not None or roni_v is not None:
            oni_s = f"{oni_v:+.2f}" if oni_v is not None else "N/D"
            roni_s = f"{roni_v:+.2f}" if roni_v is not None else "N/D"
            enso_val_1 = f"{oni_s} / {roni_s} °C"
        else:
            enso_val_1 = "No disponible"
        enso_val_2 = f"{n12_v:+.2f} °C" if n12_v is not None else "No disponible"
        kpi_data = [
            ["Indicador", "Valor", "Indicador", "Valor"],
            [
                "Índice histórico compuesto",
                f"{float(canton_row['risk_index']):.1f} / 100 ({tier})",
                "Población (Censo 2022)",
                f"{int(round(float(canton_row['population_2022']))):,} hab.",
            ],
            [
                "Anomalía pico estimada",
                f"{anom_mm:+.1f} mm ({anom_pct:+.1f}%)",
                "Densidad poblacional",
                f"{dens_v:,.1f} hab/km²",
            ],
            [
                "Lluvia pico / Normal",
                f"{fc_mm:.1f} / {cl_mm:.1f} mm",
                "Elevación media (DEM)",
                f"{elev_m:,.0f} m s.n.m.",
            ],
            [enso_lbl_1, enso_val_1, enso_lbl_2, enso_val_2],
        ]
    else:
        enso_ref_txt = latest_enso_ref or "actual"
        oni_s = f"{oni_v:+.2f}" if oni_v is not None else "N/D"
        roni_s = f"{roni_v:+.2f}" if roni_v is not None else "N/D"
        n12_s = f"{n12_v:+.2f} °C" if n12_v is not None else "N/D"
        kpi_data = [
            ["Indicador", "Valor", "Indicador", "Valor"],
            [
                "Índice preventivo compuesto",
                f"{float(canton_row['risk_index']):.1f} / 100 ({tier})",
                "Población (Censo 2022)",
                f"{int(round(float(canton_row['population_2022']))):,} hab.",
            ],
            [
                "Anomalía lluvia estimada",
                f"{anom_mm:+.1f} mm ({anom_pct:+.1f}%)",
                "Densidad poblacional",
                f"{dens_v:,.1f} hab/km²",
            ],
            [
                "Lluvia estimada / Normal",
                f"{fc_mm:.1f} / {cl_mm:.1f} mm",
                "Elevación media (DEM)",
                f"{elev_m:,.0f} m s.n.m.",
            ],
            [
                f"ONI / RONI ({enso_ref_txt})",
                f"{oni_s} / {roni_s} °C",
                f"Niño 1+2 ({enso_ref_txt})",
                n12_s,
            ],
        ]

    kpi_tbl = Table(kpi_data, colWidths=[2.0 * inch, 1.65 * inch, 2.0 * inch, 1.65 * inch])
    kpi_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.6),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.3),
            ]
        )
    )
    elements.append(kpi_tbl)
    elements.append(Spacer(1, 6))

    # Charts on page 1 (strict temporal separation)
    if is_historical:
        hist_png = (
            _make_historical_anomaly_chart(
                backtest_df=backtest_df,
                provincia=provincia,
                prov_pcode=prov_pcode,
                period_key=period_key,
                model_name=model_name,
                model_col=model_col,
                wet_ratio=wet_ratio,
            )
            if backtest_df is not None
            else None
        )
        if hist_png is not None:
            elements.append(Image(hist_png, width=7.0 * inch, height=2.22 * inch))
            elements.append(Spacer(1, 5))
        else:
            no_fc_tbl = Table(
                [
                    [
                        Paragraph(
                            "<b>Nota temporal:</b> La proyección de lluvia a 1–6 meses solo está "
                            "disponible en modo operativo. No se adjuntó serie mensual histórica "
                            f"verificable para El Niño {period_key} ({event_window_label}).",
                            hist_note_style,
                        )
                    ]
                ],
                colWidths=[7.3 * inch],
            )
            no_fc_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eff6ff")),
                        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#93c5fd")),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            elements.append(no_fc_tbl)
            elements.append(Spacer(1, 5))

        enso_png = _make_enso_chart(
            enso_df,
            event_window=TEST_EVENT_WINDOWS[period_key],
            event_name=period_key,
        )
        if enso_png is not None:
            elements.append(Image(enso_png, width=7.0 * inch, height=2.08 * inch))
        else:
            elements.append(
                Paragraph(
                    "<i>No hay registros ENSO históricos en el extracto proporcionado "
                    "para esta ventana (se omiten los indicadores actuales).</i>",
                    small_style,
                )
            )
    else:
        if not prov_forecasts.empty and model_col in prov_forecasts.columns:
            fc_png = _make_forecast_chart(prov_forecasts, provincia, model_col, wet_ratio)
            elements.append(Image(fc_png, width=7.0 * inch, height=2.22 * inch))
            elements.append(Spacer(1, 5))
        enso_png = _make_enso_chart(enso_df)
        if enso_png is not None:
            elements.append(Image(enso_png, width=7.0 * inch, height=2.08 * inch))

    elements.append(PageBreak())

    # PAGE 2: Citizen Action v2 (3 Priorities / Avoid / Warning Signs) + Multi-profile + Channels
    terrain_key = "baja" if elev_m < 300.0 else "andina"
    terrain_note = (
        "por ser zona baja (< 300 m s.n.m.), conviene priorizar preparación ante anegamientos, "
        "inundaciones urbanas/rurales y desbordamiento de ríos o esteros"
        if terrain_key == "baja"
        else "por ser zona alta o de ladera (≥ 300 m s.n.m.), conviene priorizar cuidado ante "
        "crecidas de quebradas, deslizamientos y cortes en vías de montaña"
    )
    if is_historical:
        rain_phrase = (
            f"en el evento histórico El Niño {period_key} ({event_window_label}) un pico de "
            f"aproximadamente <b>{anom_mm:+.0f} mm ({anom_pct:+.0f}%)</b> respecto a lo normal"
            if abs(anom_mm) >= 1.0
            else f"en el evento histórico El Niño {period_key} ({event_window_label}) "
            "valores cercanos a lo normal del mes"
        )
    else:
        rain_phrase = (
            f"aproximadamente <b>{anom_mm:+.0f} mm ({anom_pct:+.0f}%)</b> respecto a lo normal"
            if abs(anom_mm) >= 1.0
            else "valores cercanos a lo normal del mes"
        )
    tier_plain_lead = {
        "Verde": "Nivel bajo orientativo: mantén prevención básica y vigilancia rutinaria.",
        "Amarillo": "Precaución orientativa: prepara drenajes y mochila con calma.",
        "Naranja": "Atención alta orientativa: protege bienes, revisa rutas y sigue avisos.",
        "Rojo": (
            "Prioridad alta de preparación: consulta avisos oficiales de INAMHI, SNGR y "
            "COE Cantonal."
        ),
    }.get(tier, "Consulta siempre los avisos meteorológicos oficiales.")

    elements.append(
        Paragraph(
            f"¿Qué representa el nivel histórico {tier.upper()} ({period_key})?"
            if is_historical
            else f"¿Qué significa el nivel {tier.upper()} para tu cantón?",
            h2_style,
        )
    )
    prof_label = ACTION_PROFILES[safe_profile]["label"]
    ctx_txt = (
        f"Perfil: <b>{prof_label}</b> · Etapa: <b>"
        f"{'Referencia histórica' if is_historical else STAGE_LABELS_PDF[eff_stage]}</b> · "
        f"Contexto: <b>{EXP_LABELS_PDF[eff_exp]} / {ENV_LABELS_PDF[eff_env]}</b>"
    )
    elements.append(
        Paragraph(
            f"<b>{tier_plain_lead}</b> En <b>{canton_name}</b> ({provincia}), el modelo estima "
            f"{rain_phrase} en el período <b>{canton_row['target_label']}</b> "
            f"(elevación media: {elev_m:,.0f} m). En tu territorio, {terrain_note}. {ctx_txt}.",
            body_style,
        )
    )
    elements.append(Spacer(1, 2.5))

    # Action-First v2 structured table for active profile + stage + exposure + environment
    v2_head = (
        f"Guía Ciudadana — Ejercicio Histórico (El Niño {period_key}) · {prof_label}"
        if is_historical
        else f"Acciones Prioritarias, Qué Evitar y Señales ECU 911 — {prof_label}"
    )
    elements.append(Paragraph(v2_head, h2_style))
    prio_html = "<br/>".join(
        f"{i + 1}. {html_escape(t)}" for i, t in enumerate(guide["prioridades_3"])
    )
    avoid_html = "<br/>".join(f"• {html_escape(t)}" for t in guide["que_evitar"][:4])
    signs_html = "<br/>".join(f"• {html_escape(t)}" for t in guide["senales_ecu911"][:3])
    v2_rows = [
        ["Bloque", f"Orientación verificada (fuentes oficiales: {LAST_PROTOCOL_VERIFIED_DATE})"],
        [Paragraph("<b>3 prioridades</b>", body_style), Paragraph(prio_html, body_style)],
        [Paragraph("<b>Qué evitar</b>", body_style), Paragraph(avoid_html, body_style)],
        [Paragraph("<b>Señales ECU 911</b>", body_style), Paragraph(signs_html, body_style)],
    ]
    v2_tbl = Table(v2_rows, colWidths=[1.25 * inch, 6.05 * inch])
    v2_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0c4a6e")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7.2),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [
                        colors.HexColor("#f0f9ff"),
                        colors.HexColor("#fef2f2"),
                        colors.HexColor("#fff7ed"),
                    ],
                ),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#cbd5e1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
                ("TOPPADDING", (0, 0), (-1, -1), 2.6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elements.append(v2_tbl)
    elements.append(Spacer(1, 2.5))

    # Multi-profile compact checklist synced with ACTION_PROFILES (incl. hogar safety text)
    measures_heading = (
        f"Medidas Preventivas de Referencia (Ejercicio Histórico — El Niño {period_key}) — "
        f"Nivel {tier.upper()}"
        if is_historical
        else f"Medidas Preventivas Sugeridas — Nivel {tier.upper()}"
    )
    elements.append(Paragraph(measures_heading, h2_style))
    action_rows: list[list[object]] = [["Perfil", "Medidas orientativas (lenguaje práctico)"]]
    profile_list = [("hogar", "Hogar y familia"), (safe_profile, prof_label)]
    seen_p: set[str] = set()
    for pkey, plbl in profile_list:
        if pkey in seen_p:
            continue
        seen_p.add(pkey)
        items = ACTION_PROFILES[pkey]["by_tier"].get(tier, {}).get(terrain_key, [])
        bullet_html = "<br/>".join(f"• {html_escape(item)}" for item in items)
        action_rows.append(
            [Paragraph(f"<b>{plbl}</b>", body_style), Paragraph(bullet_html, body_style)]
        )
    action_tbl = Table(action_rows, colWidths=[1.25 * inch, 6.05 * inch])
    action_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(badge_hex)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7.2),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#cbd5e1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
                ("TOPPADDING", (0, 0), (-1, -1), 2.3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.3),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elements.append(action_tbl)
    elements.append(Spacer(1, 2.5))

    elements.append(
        Paragraph(
            f"Canales Oficiales Primarios — Ecuador (Últ. verificación: "
            f"{LAST_PROTOCOL_VERIFIED_DATE})",
            h2_style,
        )
    )
    contact_rows: list[list[object]] = [["Institución", "Servicio", "Acceso"]]
    for item in EMERGENCY_CONTACTS:
        contact_rows.append(
            [
                Paragraph(f"<b>{html_escape(item['name'])}</b>", small_style),
                Paragraph(html_escape(item["role"]), small_style),
                Paragraph(
                    f"{html_escape(item['contact'])}<br/>{item['url'].replace('https://', '')}",
                    small_style,
                ),
            ]
        )
    contact_tbl = Table(contact_rows, colWidths=[1.95 * inch, 3.2 * inch, 2.15 * inch])
    contact_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7.0),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 3.8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3.8),
                ("TOPPADDING", (0, 0), (-1, -1), 2.0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.0),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    elements.append(contact_tbl)
    elements.append(Spacer(1, 2.5))

    elements.append(Paragraph("Descomposición Técnica del Índice de Riesgo", h2_style))
    hazard_desc = (
        f"Exceso de lluvia pico en el evento histórico El Niño {period_key} frente a lo normal."
        if is_historical
        else "Exceso de lluvia mensual pronosticada frente a lo normal."
    )
    comp_data = [
        ["Componente", "Puntaje", "Fórmula", "Interpretación"],
        [
            "Peligro de lluvia (H)",
            f"{float(canton_row['hazard_score']):.1f}",
            "Anom. + mm/std",
            Paragraph(hazard_desc, small_style),
        ],
        [
            "Zonas bajas (L) / Densidad (D)",
            f"{float(canton_row['lowland_score']):.1f} / {float(canton_row['density_score']):.1f}",
            "0.55L + 0.45D",
            Paragraph("DEM Copernicus/SRTM e INEC Censo 2022.", small_style),
        ],
        [
            "Exposición (E) → Índice (R)",
            f"{float(canton_row['exposure_score']):.1f} → {float(canton_row['risk_index']):.1f}",
            "0.55H + 0.45√(H·E)",
            Paragraph(f"<b>Clasificación orientativa: {tier.upper()}.</b>", small_style),
        ],
    ]
    comp_tbl = Table(comp_data, colWidths=[1.85 * inch, 1.05 * inch, 1.25 * inch, 3.15 * inch])
    comp_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 6.9),
                ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f8fafc")]),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e2e8f0")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#cbd5e1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 3.8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3.8),
                ("TOPPADDING", (0, 0), (-1, -1), 2.0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.0),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    elements.append(comp_tbl)
    elements.append(Spacer(1, 3.0))

    elements.append(
        Paragraph(
            f"<b>Fuentes y limitaciones:</b> {PREVENTIVE_DISCLAIMER}. Estado oficial: "
            f"{oa['status_label']}. Índices ENSO NOAA CPC; estaciones INAMHI/WMO (GHCN-Daily) "
            "y CHIRPS v2 (WFP/HDX, 1981–presente; transición planificada a CHIRPS v3); límites "
            "HDX COD-AB (221 cantones base 2022 + 3 ZND); INEC Censo 2022 y DEM. "
            "<b>NO simula inundaciones, deslizamientos ni caudales</b> y <b>NO sustituye</b> "
            f"avisos oficiales de <b>INAMHI ({INAMHI_ALERTS_URL}), SNGR, ERFEN ni ECU 911</b>.",
            footer_style,
        )
    )
    elements.append(Spacer(1, 2.0))
    escaped_url = html_escape(share_url, quote=True)
    elements.append(
        Paragraph(
            f"Alerta Niño EC · Lun/Jue 07:00 ECT · Últ. verificación protocolos: "
            f"{LAST_PROTOCOL_VERIFIED_DATE} · Licencia MIT<br/>"
            f'Enlace al escenario exacto: <link href="{escaped_url}" color="#0c4a6e">'
            f"{escaped_url}</link>",
            footer_style,
        )
    )
    return elements


def generate_canton_pdf_report(
    canton_row: pd.Series,
    prov_forecasts: pd.DataFrame,
    enso_df: pd.DataFrame,
    model_col: str = "pred_ens_mm",
    backtest_df: pd.DataFrame | None = None,
    profile: str = "hogar",
    *,
    stage: str = "preparacion",
    exposicion: str = "auto",
    entorno: str = "auto",
    vista: str = "completa",
    freshness_meta: dict[str, Any] | None = None,
    official_alerts_meta: dict[str, Any] | None = None,
    locality_note: str | None = None,
) -> bytes:
    """Generate a polished 2-page PDF bulletin for one Ecuadorian canton.

    Args:
        canton_row: Single row from ``canton_risk_index.parquet`` or event replay.
        prov_forecasts: Provincial 1–6 month forecast rows (ignored in historical event mode).
        enso_df: Historical monthly NOAA CPC ENSO DataFrame.
        model_col: Forecast column name in ``prov_forecasts`` / ``backtest_df``.
        backtest_df: Optional historical backtest DataFrame for held-out event charts.
        profile: Sector profile key encoded into the canonical share URL footer.
        stage: Action stage (``preparacion``, ``evento``, or ``recuperacion``).
        exposicion: Exposure override (``auto``, ``zona_baja``, or ``ladera``).
        entorno: Environment override (``auto``, ``urbano``, or ``rural``).
        vista: View mode encoded into the canonical share URL footer.
        freshness_meta: Optional freshness report dictionary for stale feed warnings.
        official_alerts_meta: Optional validated official alerts status dictionary.
        locality_note: Optional sub-cantonal locality label (e.g. ``Pechiche / Chanduy``).

    Returns:
        Raw PDF bytes ready for saving or downloading.
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
        title=f"Alerta Niño EC - {canton_row['canton']}",
    )
    elements = _build_canton_pdf_story(
        canton_row,
        prov_forecasts,
        enso_df,
        model_col=model_col,
        backtest_df=backtest_df,
        profile=profile,
        stage=stage,
        exposicion=exposicion,
        entorno=entorno,
        vista=vista,
        freshness_meta=freshness_meta,
        official_alerts_meta=official_alerts_meta,
        locality_note=locality_note,
    )
    doc.build(elements)
    buf.seek(0)
    return buf.read()
