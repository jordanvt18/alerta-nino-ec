"""Generate downloadable 2-page executive PDF bulletins per Ecuadorian canton."""

from __future__ import annotations

import io
from datetime import UTC, datetime

import matplotlib

matplotlib.use("Agg")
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

from alerta_nino_ec.config import RISK_COLORS
from alerta_nino_ec.pages.build_site import ACTION_PROFILES, EMERGENCY_CONTACTS

RECOMMENDATIONS_BY_TIER: dict[str, list[str]] = {
    "Verde": [
        "Mantener monitoreo rutinario de boletines semanales INAMHI / NOAA CPC / SNGR.",
        "Verificar planes cantonales de contingencia y limpieza preventiva de alcantarillado.",
        "Actualizar catastro de zonas agrícolas e infraestructura crítica en riberas.",
    ],
    "Amarillo": [
        "Activar monitoreo reforzado de niveles hídricos y pronósticos mensuales a 1–3 meses.",
        "Inspeccionar drenajes pluviales, puentes, taludes y rutas de evacuación prioritarias.",
        "Informar preventivamente a agricultores sobre posibles excesos de humedad y plagas.",
    ],
    "Naranja": [
        "Convocar preventivamente al COE Cantonal para coordinar respuesta ante lluvias extremas.",
        "Preposicionar equipos de bombeo, kits humanitarios y albergues en parroquias bajas.",
        "Emitir alertas focalizadas para zonas inundables, riberas de ríos y laderas inestables.",
    ],
    "Rojo": [
        "Activar estado de alerta máxima en COE Cantonal y ejecutar planes de mitigación urgentes.",
        "Priorizar evacuación preventiva de asentamientos críticos en planicies inundables.",
        (
            "Garantizar continuidad de agua potable, electricidad, salud y "
            "corredores viales estratégicos."
        ),
    ],
}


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

    fig, ax = plt.subplots(figsize=(6.8, 2.7), dpi=160)
    x = range(len(labels))
    width = 0.36
    ax.bar(
        [i - width / 2 for i in x], clim, width=width, color="#94a3b8", label="Normal climatológica"
    )
    ax.bar(
        [i + width / 2 for i in x], pred, width=width, color="#0284c7", label="Pronóstico ajustado"
    )
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("Precipitación (mm/mes)", fontsize=8)
    ax.set_title(
        f"Pronóstico mensual a 1–6 meses — {provincia} (escala cantonal)",
        fontsize=9.5,
        fontweight="bold",
    )
    ax.grid(axis="y", alpha=0.3, linestyle="--")
    ax.legend(fontsize=8, frameon=False, loc="upper right")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def _make_enso_chart(enso_df: pd.DataFrame) -> io.BytesIO:
    """Render last 36 months of ONI, RONI, and Niño 1+2 indices."""
    recent = enso_df.dropna(subset=["date"]).sort_values("date").tail(36).copy()
    dates = pd.to_datetime(recent["date"])

    fig, ax = plt.subplots(figsize=(6.8, 2.5), dpi=160)
    ax.axhspan(0.5, 6.5, color="#fecaca", alpha=0.22, label="Umbral El Niño (≥ +0.5 °C)")
    ax.axhspan(-3.0, -0.5, color="#bfdbfe", alpha=0.22, label="Umbral La Niña (≤ -0.5 °C)")
    ax.axhline(0.0, color="#64748b", linewidth=0.7)
    ax.axhline(0.5, color="#ef4444", linewidth=0.8, linestyle="--")
    ax.axhline(-0.5, color="#3b82f6", linewidth=0.8, linestyle="--")
    if "oni" in recent.columns:
        ax.plot(dates, recent["oni"], color="#dc2626", linewidth=1.8, label="ONI (ERSSTv6)")
    if "roni" in recent.columns:
        ax.plot(
            dates,
            recent["roni"],
            color="#ea580c",
            linewidth=1.5,
            linestyle="-.",
            label="RONI (Oficial CPC)",
        )
    if "nino12_anom" in recent.columns:
        ax.plot(
            dates,
            recent["nino12_anom"],
            color="#0f766e",
            linewidth=1.2,
            alpha=0.85,
            label="Niño 1+2",
        )

    ymin = min(-1.5, float(recent[["oni", "roni", "nino12_anom"]].min().min()) - 0.3)
    ymax = max(2.0, float(recent[["oni", "roni", "nino12_anom"]].max().max()) + 0.4)
    ax.set_ylim(ymin, ymax)
    ax.set_ylabel("Anomalía SST (°C)", fontsize=8)
    ax.set_title(
        "Evolución reciente de índices ENSO (últimos 36 meses, NOAA CPC)",
        fontsize=9.5,
        fontweight="bold",
    )
    ax.tick_params(axis="x", labelsize=7.5, rotation=20)
    ax.legend(fontsize=7, frameon=False, ncol=3, loc="upper left")
    ax.grid(alpha=0.25, linestyle="--")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def generate_canton_pdf_report(
    canton_row: pd.Series,
    prov_forecasts: pd.DataFrame,
    enso_df: pd.DataFrame,
    model_col: str = "pred_ens_mm",
) -> bytes:
    """Generate a polished 2-page PDF bulletin for one Ecuadorian canton.

    Args:
        canton_row: Single row from ``canton_risk_index.parquet`` or event replay.
        prov_forecasts: Provincial 1–6 month forecast rows for ``canton_row["prov_pcode"]``.
        enso_df: Historical monthly NOAA CPC ENSO DataFrame.
        model_col: Forecast column name in ``prov_forecasts``.

    Returns:
        Raw PDF bytes ready for saving or ``st.download_button``.
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title=f"Alerta Niño EC - {canton_row['canton']}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleCustom",
        parent=styles["Title"],
        fontSize=17,
        textColor=colors.HexColor("#0f172a"),
        alignment=0,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "SubtitleCustom",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    h2_style = ParagraphStyle(
        "H2Custom",
        parent=styles["Heading2"],
        fontSize=11.5,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=10,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyCustom",
        parent=styles["Normal"],
        fontSize=8.8,
        leading=12.5,
        textColor=colors.HexColor("#1e293b"),
    )
    footer_style = ParagraphStyle(
        "FooterCustom",
        parent=styles["Normal"],
        fontSize=7.4,
        leading=10,
        textColor=colors.HexColor("#64748b"),
    )

    tier = str(canton_row["alert_level"])
    badge_hex = RISK_COLORS.get(tier, "#64748b")
    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    canton_name = str(canton_row["canton"])
    provincia = str(canton_row["provincia"])
    region = str(canton_row["region"])
    wet_ratio = float(canton_row.get("canton_wet_ratio", 1.0))

    elements: list[object] = []

    # Header banner
    header_data = [
        [
            Paragraph(
                f"<b>ALERTA NIÑO EC</b><br/>Boletín Cantonal de Riesgo Climático — {canton_name}",
                title_style,
            ),
            Paragraph(
                f"<b>SEMÁFORO<br/>{tier.upper()}</b><br/>"
                f"{float(canton_row['risk_index']):.1f} / 100",
                ParagraphStyle(
                    "Badge",
                    parent=styles["Normal"],
                    fontSize=11,
                    leading=14,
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
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    elements.append(header_tbl)
    elements.append(Spacer(1, 6))
    elements.append(
        Paragraph(
            f"Provincia: <b>{provincia}</b> · Región: <b>{region}</b> · "
            f"PCODE: <b>{canton_row['pcode']}</b> · Horizonte: <b>{canton_row['period_key']} "
            f"({canton_row['target_label']})</b> · Modelo: <b>{canton_row['model']}</b> · "
            f"Generado: {generated_at}",
            subtitle_style,
        )
    )

    # KPI Summary grid
    anom_mm = float(canton_row["forecast_anom_mm"])
    anom_pct = float(canton_row["forecast_anom_pct"])
    fc_mm = float(canton_row["forecast_precip_mm"])
    cl_mm = float(canton_row["clim_mean_mm"])
    kpi_data = [
        ["Indicador", "Valor", "Indicador", "Valor"],
        [
            "Índice de riesgo compuesto",
            f"{float(canton_row['risk_index']):.1f} / 100 ({tier})",
            "Población (Censo 2022)",
            f"{int(round(float(canton_row['population_2022']))):,} hab.",
        ],
        [
            "Anomalía lluvia pronosticada",
            f"{anom_mm:+.1f} mm ({anom_pct:+.1f}%)",
            "Densidad poblacional",
            f"{float(canton_row['pop_density_hab_km2']):,.1f} hab/km²",
        ],
        [
            "Lluvia estimada / Normal",
            f"{fc_mm:.1f} / {cl_mm:.1f} mm",
            "Elevación media (DEM)",
            f"{float(canton_row['elevation_mean_m']):,.0f} m s.n.m.",
        ],
        [
            "ONI / RONI (NOAA CPC)",
            f"{float(canton_row['oni']):+.2f} / {float(canton_row['roni']):+.2f} °C",
            "Niño 1+2 (costa Ecuador)",
            f"{float(canton_row['nino12_anom']):+.2f} °C",
        ],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[2.0 * inch, 1.65 * inch, 2.0 * inch, 1.65 * inch])
    kpi_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.2),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(kpi_tbl)
    elements.append(Spacer(1, 10))

    # Charts on page 1
    if not prov_forecasts.empty and model_col in prov_forecasts.columns:
        fc_png = _make_forecast_chart(prov_forecasts, provincia, model_col, wet_ratio)
        elements.append(Image(fc_png, width=7.1 * inch, height=2.82 * inch))
        elements.append(Spacer(1, 6))

    enso_png = _make_enso_chart(enso_df)
    elements.append(Image(enso_png, width=7.1 * inch, height=2.6 * inch))

    elements.append(PageBreak())

    # Page 2: Plain-Spanish explanation + Risk Decomposition + Actions + Emergency Channels
    elev_m = float(canton_row["elevation_mean_m"])
    terrain_key = "baja" if elev_m < 300.0 else "andina"
    terrain_note = (
        "por ser zona baja (< 300 m s.n.m.), el principal riesgo es la inundación de calles, "
        "viviendas, cultivos y el desbordamiento de ríos o esteros"
        if terrain_key == "baja"
        else "por ser zona alta o de ladera (≥ 300 m s.n.m.), el principal riesgo son crecidas "
        "de quebradas, deslizamientos de tierra y cortes en vías de montaña"
    )
    rain_phrase = (
        f"aproximadamente <b>{anom_mm:+.0f} mm ({anom_pct:+.0f}%)</b> respecto a lo normal"
        if abs(anom_mm) >= 1.0
        else "valores cercanos a lo normal del mes"
    )
    tier_plain_lead = {
        "Verde": "Situación tranquila con prevención básica.",
        "Amarillo": "Conviene prepararse con calma y revisar drenajes y rutas.",
        "Naranja": "Riesgo alto: toma medidas preventivas antes de lluvias intensas.",
        "Rojo": "Riesgo muy alto: prioriza la seguridad de tu familia y sigue al COE Cantonal.",
    }.get(tier, "Mantente atento a los avisos meteorológicos oficiales.")

    elements.append(Paragraph(f"¿Qué significa el nivel {tier.upper()} para tu cantón?", h2_style))
    elements.append(
        Paragraph(
            f"<b>{tier_plain_lead}</b> En <b>{canton_name}</b> ({provincia}), el modelo estima "
            f"{rain_phrase} en el período <b>{canton_row['target_label']}</b> "
            f"(elevación media: {elev_m:,.0f} m). En tu territorio, {terrain_note}.",
            body_style,
        )
    )
    elements.append(Spacer(1, 6))

    elements.append(Paragraph(f"Acciones Recomendadas — Nivel {tier.upper()}", h2_style))
    action_rows: list[list[object]] = [["Perfil", "Qué hacer ahora (lenguaje práctico)"]]
    profile_labels = [
        ("hogar", "Hogar y familia"),
        ("agricultura", "Campo y producción"),
        ("gad", "GAD / Comunidad"),
    ]
    for profile_key, label in profile_labels:
        items = ACTION_PROFILES[profile_key]["by_tier"].get(tier, {}).get(terrain_key, [])
        bullet_html = "<br/>".join(f"• {item}" for item in items[:4])
        action_rows.append(
            [Paragraph(f"<b>{label}</b>", body_style), Paragraph(bullet_html, body_style)]
        )

    action_tbl = Table(action_rows, colWidths=[1.45 * inch, 5.85 * inch])
    action_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(badge_hex)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 4.5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elements.append(action_tbl)
    elements.append(Spacer(1, 6))

    elements.append(Paragraph("Canales Oficiales de Emergencia — Ecuador", h2_style))
    contact_rows: list[list[object]] = [["Institución", "Servicio", "Acceso"]]
    for item in EMERGENCY_CONTACTS:
        contact_rows.append(
            [
                Paragraph(f"<b>{item['name']}</b>", footer_style),
                Paragraph(item["role"], footer_style),
                Paragraph(
                    f"{item['contact']}<br/>{item['url'].replace('https://', '')}", footer_style
                ),
            ]
        )
    contact_tbl = Table(contact_rows, colWidths=[2.0 * inch, 3.3 * inch, 2.0 * inch])
    contact_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.0),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 3.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    elements.append(contact_tbl)
    elements.append(Spacer(1, 6))

    elements.append(Paragraph("Descomposición Técnica del Índice de Riesgo", h2_style))
    comp_data = [
        ["Componente", "Puntaje", "Fórmula", "Interpretación"],
        [
            "Peligro de lluvia (H)",
            f"{float(canton_row['hazard_score']):.1f}",
            "Anom. + mm/std",
            "Exceso de lluvia mensual pronosticada frente a lo normal.",
        ],
        [
            "Zonas bajas (L)",
            f"{float(canton_row['lowland_score']):.1f}",
            "55% de E",
            "Susceptibilidad topográfica según elevación (DEM).",
        ],
        [
            "Densidad poblacional (D)",
            f"{float(canton_row['density_score']):.1f}",
            "45% de E",
            "Densidad log-escalada (INEC Censo 2022).",
        ],
        [
            "Exposición (E)",
            f"{float(canton_row['exposure_score']):.1f}",
            "0.55L + 0.45D",
            "Vulnerabilidad física y humana potencial del cantón.",
        ],
        [
            "Índice Final (R)",
            f"{float(canton_row['risk_index']):.1f}",
            "0.55H + 0.45√(H·E)",
            f"Clasificación semáforo: {tier.upper()}.",
        ],
    ]
    comp_tbl = Table(comp_data, colWidths=[1.75 * inch, 0.85 * inch, 1.3 * inch, 3.4 * inch])
    comp_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f8fafc")]),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e2e8f0")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 3.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    elements.append(comp_tbl)
    elements.append(Spacer(1, 6))

    elements.append(
        Paragraph(
            "<b>Fuentes y limitaciones:</b> Índices ENSO NOAA CPC (ERSSTv6/v5); estaciones "
            "INAMHI/WMO (GHCN-Daily) y respaldo CHIRPS v2 (WFP/HDX, 1981–presente); límites HDX "
            "OCHA COD-AB (IGM/INEC); INEC Censo 2022 y DEM Copernicus/SRTM (Open-Meteo). "
            "Este índice cantonal orienta la prevención comunitaria; <b>NO simula inundaciones, "
            "deslizamientos ni caudales</b> y <b>NO reemplaza</b> las alertas oficiales de "
            "<b>SNGR, INAMHI, ERFEN ni ECU 911</b>. Mayor habilidad en la Costa durante eventos "
            "El Niño canónicos fuertes.",
            footer_style,
        )
    )
    elements.append(Spacer(1, 4))
    elements.append(
        Paragraph(
            "Alerta Niño EC · Actualización automática Lun/Jue 07:00 ECT · Licencia MIT · "
            "https://jordanvt18.github.io/alerta-nino-ec/",
            footer_style,
        )
    )

    doc.build(elements)
    buf.seek(0)
    return buf.read()
