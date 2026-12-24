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
from alerta_nino_ec.pages.build_site import (
    ACTION_PROFILES,
    EMERGENCY_CONTACTS,
    INAMHI_ALERTS_URL,
    PREVENTIVE_DISCLAIMER,
)

RECOMMENDATIONS_BY_TIER: dict[str, list[str]] = {
    "Verde": [
        "Mantener monitoreo rutinario de avisos oficiales INAMHI / NOAA CPC / SNGR.",
        "Verificar planes cantonales de contingencia y limpieza preventiva de alcantarillado.",
        "Actualizar catastro de zonas agrícolas e infraestructura crítica en riberas.",
    ],
    "Amarillo": [
        "Activar monitoreo reforzado de niveles hídricos y pronósticos mensuales a 1–3 meses.",
        "Inspeccionar drenajes pluviales, puentes, taludes y rutas seguras prioritarias.",
        "Informar preventivamente a agricultores sobre posibles excesos de humedad y plagas.",
    ],
    "Naranja": [
        (
            "Convocar preventivamente al COE Cantonal para coordinar preparación ante lluvias "
            "intensas."
        ),
        "Preposicionar equipos de bombeo, kits humanitarios y albergues en parroquias bajas.",
        "Reforzar difusión de avisos oficiales en zonas inundables, riberas y laderas inestables.",
    ],
    "Rojo": [
        (
            "Priorizar preparación junto al COE Cantonal y consultar avisos oficiales de "
            "INAMHI y SNGR."
        ),
        (
            "Preparar rutas seguras en zonas inundables y seguir las órdenes oficiales de "
            "evacuación."
        ),
        (
            "No cruzar a pie ni en vehículo calles inundadas y no manipular tableros eléctricos "
            "si están mojados."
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


def _make_enso_chart(enso_df: pd.DataFrame) -> io.BytesIO:
    """Render last 36 months of ONI, RONI, and Niño 1+2 indices."""
    recent = enso_df.dropna(subset=["date"]).sort_values("date").tail(36).copy()
    dates = pd.to_datetime(recent["date"])

    fig, ax = plt.subplots(figsize=(6.8, 2.2), dpi=160)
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


def _build_canton_pdf_story(
    canton_row: pd.Series,
    prov_forecasts: pd.DataFrame,
    enso_df: pd.DataFrame,
    model_col: str = "pred_ens_mm",
) -> list[object]:
    """Assemble ReportLab flowables for a balanced 2-page preventive cantonal PDF."""
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleCustom",
        parent=styles["Title"],
        fontSize=15.5,
        leading=18.5,
        textColor=colors.HexColor("#0f172a"),
        alignment=0,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "SubtitleCustom",
        parent=styles["Normal"],
        fontSize=8.4,
        leading=11.0,
        textColor=colors.HexColor("#475569"),
        spaceAfter=4,
    )
    disclaimer_style = ParagraphStyle(
        "DisclaimerCustom",
        parent=styles["Normal"],
        fontSize=8.2,
        leading=11.2,
        textColor=colors.HexColor("#78350f"),
    )
    h2_style = ParagraphStyle(
        "H2Custom",
        parent=styles["Heading2"],
        fontSize=10.8,
        leading=13.2,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=6,
        spaceAfter=3.5,
    )
    body_style = ParagraphStyle(
        "BodyCustom",
        parent=styles["Normal"],
        fontSize=8.0,
        leading=10.4,
        textColor=colors.HexColor("#1e293b"),
    )
    small_style = ParagraphStyle(
        "SmallCustom",
        parent=styles["Normal"],
        fontSize=7.4,
        leading=9.6,
        textColor=colors.HexColor("#334155"),
    )
    footer_style = ParagraphStyle(
        "FooterCustom",
        parent=styles["Normal"],
        fontSize=7.1,
        leading=9.4,
        textColor=colors.HexColor("#64748b"),
    )

    tier = str(canton_row["alert_level"])
    badge_hex = RISK_COLORS.get(tier, "#64748b")
    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    canton_name = str(canton_row["canton"])
    provincia = str(canton_row["provincia"])
    region = str(canton_row["region"])
    period_key = str(canton_row["period_key"])
    is_historical = period_key in {"1997-98", "2015-16", "2023-24"}
    wet_ratio = float(canton_row.get("canton_wet_ratio", 1.0))

    elements: list[object] = []

    # Header banner
    header_data = [
        [
            Paragraph(
                f"<b>ALERTA NIÑO EC</b><br/>Boletín Cantonal Preventivo — {canton_name}",
                title_style,
            ),
            Paragraph(
                f"<b>NIVEL<br/>{tier.upper()}</b><br/>{float(canton_row['risk_index']):.1f} / 100",
                ParagraphStyle(
                    "Badge",
                    parent=styles["Normal"],
                    fontSize=10.5,
                    leading=13,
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
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    elements.append(header_tbl)
    elements.append(Spacer(1, 4))

    hist_tag = " · <b>ESCENARIO HISTÓRICO (NO ES PRONÓSTICO ACTUAL)</b>" if is_historical else ""
    elements.append(
        Paragraph(
            f"Provincia: <b>{provincia}</b> · Región: <b>{region}</b> · "
            f"PCODE: <b>{canton_row['pcode']}</b> · Horizonte: <b>{period_key} "
            f"({canton_row['target_label']})</b> · Modelo: <b>{canton_row['model']}</b> · "
            f"Generado: {generated_at}{hist_tag}",
            subtitle_style,
        )
    )
    elements.append(Spacer(1, 3))

    # Prominent disclaimer & official alerts link BEFORE indicators or actions
    disclaimer_tbl = Table(
        [
            [
                Paragraph(
                    f"<b>Aviso importante:</b> {PREVENTIVE_DISCLAIMER}. No simula inundaciones, "
                    "deslizamientos ni caudales. Consulta siempre avisos oficiales en INAMHI: "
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
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(disclaimer_tbl)
    elements.append(Spacer(1, 6))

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
            "Anomalía lluvia estimada",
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
                ("FONTSIZE", (0, 0), (-1, -1), 8.0),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(kpi_tbl)
    elements.append(Spacer(1, 8))

    # Charts on page 1
    if not prov_forecasts.empty and model_col in prov_forecasts.columns:
        fc_png = _make_forecast_chart(prov_forecasts, provincia, model_col, wet_ratio)
        elements.append(Image(fc_png, width=7.1 * inch, height=2.40 * inch))
        elements.append(Spacer(1, 6))

    enso_png = _make_enso_chart(enso_df)
    elements.append(Image(enso_png, width=7.1 * inch, height=2.25 * inch))

    elements.append(PageBreak())

    # Page 2: Plain-Spanish explanation + ALL updated protocols + Contacts + Decomposition
    elev_m = float(canton_row["elevation_mean_m"])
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
            f"en este escenario histórico aproximadamente <b>{anom_mm:+.0f} mm "
            f"({anom_pct:+.0f}%)</b> respecto a lo normal"
            if abs(anom_mm) >= 1.0
            else "en este escenario histórico valores cercanos a lo normal del mes"
        )
    else:
        rain_phrase = (
            f"aproximadamente <b>{anom_mm:+.0f} mm ({anom_pct:+.0f}%)</b> respecto a lo normal"
            if abs(anom_mm) >= 1.0
            else "valores cercanos a lo normal del mes"
        )
    tier_plain_lead = {
        "Verde": "Riesgo bajo orientativo: mantén prevención básica y vigilancia rutinaria.",
        "Amarillo": "Precaución orientativa: prepara drenajes y mochila con calma.",
        "Naranja": "Atención alta orientativa: protege bienes, revisa rutas y sigue avisos.",
        "Rojo": (
            "Prioridad alta de preparación: consulta avisos oficiales de INAMHI, SNGR y "
            "COE Cantonal."
        ),
    }.get(tier, "Consulta siempre los avisos meteorológicos oficiales.")

    elements.append(Paragraph(f"¿Qué significa el nivel {tier.upper()} para tu cantón?", h2_style))
    elements.append(
        Paragraph(
            f"<b>{tier_plain_lead}</b> En <b>{canton_name}</b> ({provincia}), el modelo estima "
            f"{rain_phrase} en el período <b>{canton_row['target_label']}</b> "
            f"(elevación media: {elev_m:,.0f} m). En tu territorio, {terrain_note}.",
            body_style,
        )
    )
    elements.append(Spacer(1, 5))

    elements.append(Paragraph(f"Medidas Preventivas Sugeridas — Nivel {tier.upper()}", h2_style))
    action_rows: list[list[object]] = [["Perfil", "Medidas orientativas (lenguaje práctico)"]]
    profile_labels = [
        ("hogar", "Hogar y familia"),
        ("agricultura", "Campo y producción"),
        ("gad", "GAD / Comunidad"),
    ]
    for profile_key, label in profile_labels:
        items = ACTION_PROFILES[profile_key]["by_tier"].get(tier, {}).get(terrain_key, [])
        bullet_html = "<br/>".join(f"• {item}" for item in items)
        action_rows.append(
            [Paragraph(f"<b>{label}</b>", body_style), Paragraph(bullet_html, body_style)]
        )

    action_tbl = Table(action_rows, colWidths=[1.35 * inch, 5.95 * inch])
    action_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(badge_hex)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.2),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elements.append(action_tbl)
    elements.append(Spacer(1, 5))

    elements.append(Paragraph("Canales Oficiales de Emergencia e Información — Ecuador", h2_style))
    contact_rows: list[list[object]] = [["Institución", "Servicio", "Acceso"]]
    for item in EMERGENCY_CONTACTS:
        contact_rows.append(
            [
                Paragraph(f"<b>{item['name']}</b>", small_style),
                Paragraph(item["role"], small_style),
                Paragraph(
                    f"{item['contact']}<br/>{item['url'].replace('https://', '')}",
                    small_style,
                ),
            ]
        )
    contact_tbl = Table(contact_rows, colWidths=[2.0 * inch, 3.15 * inch, 2.15 * inch])
    contact_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7.8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 2.8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.8),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    elements.append(contact_tbl)
    elements.append(Spacer(1, 5))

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
            f"Clasificación orientativa: {tier.upper()}.",
        ],
    ]
    comp_tbl = Table(comp_data, colWidths=[1.75 * inch, 0.85 * inch, 1.3 * inch, 3.4 * inch])
    comp_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.6),
                ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f8fafc")]),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e2e8f0")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 2.8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.8),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    elements.append(comp_tbl)
    elements.append(Spacer(1, 5))

    elements.append(
        Paragraph(
            f"<b>Fuentes y limitaciones:</b> {PREVENTIVE_DISCLAIMER}. Índices ENSO NOAA CPC "
            "(ERSSTv6/v5); estaciones INAMHI/WMO (GHCN-Daily) y respaldo CHIRPS v2 (WFP/HDX, "
            "1981–presente); límites HDX OCHA COD-AB (IGM/INEC, 221 cantones base 2022 + 3 ZND); "
            "INEC Censo 2022 y DEM Copernicus/SRTM (Open-Meteo). <b>NO simula inundaciones, "
            "deslizamientos ni caudales</b> y <b>NO reemplaza</b> avisos oficiales de "
            f"<b>INAMHI ({INAMHI_ALERTS_URL}), SNGR, ERFEN ni ECU 911</b>.",
            footer_style,
        )
    )
    elements.append(Spacer(1, 3))
    elements.append(
        Paragraph(
            "Alerta Niño EC · Actualización automática Lun/Jue 07:00 ECT · Licencia MIT · "
            "https://jordanvt18.github.io/alerta-nino-ec/",
            footer_style,
        )
    )
    return elements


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
    elements = _build_canton_pdf_story(canton_row, prov_forecasts, enso_df, model_col=model_col)
    doc.build(elements)
    buf.seek(0)
    return buf.read()
