from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from alerta_nino_ec.config import ProjectPaths
from alerta_nino_ec.reports.pdf_generator import generate_canton_pdf_report
from alerta_nino_ec.risk.composite_index import (
    _build_risk_rows,
    classify_risk_tier,
    compute_and_save_cantonal_risk,
    compute_canton_sensitivity,
    compute_hazard_score,
)


def _make_tmp_paths(tmp_path: Path) -> ProjectPaths:
    paths = ProjectPaths(
        root=tmp_path,
        data_raw=tmp_path / "data" / "raw",
        data_processed=tmp_path / "data" / "processed",
        data_manifests=tmp_path / "data" / "manifests",
        models=tmp_path / "models",
        reports=tmp_path / "reports",
    )
    paths.ensure_dirs()
    return paths


def test_risk_tier_and_hazard_monotonicity() -> None:
    assert classify_risk_tier(10.0) == "Verde"
    assert classify_risk_tier(30.0) == "Amarillo"
    assert classify_risk_tier(60.0) == "Naranja"
    assert classify_risk_tier(85.0) == "Rojo"
    assert classify_risk_tier(150.0) == "Rojo"

    hazards = compute_hazard_score(pd.Series([-20.0, 0.0, 50.0, 200.0]), pd.Series([40.0] * 4))
    assert hazards.iloc[0] == 0.0
    assert hazards.iloc[1] == 0.0
    assert hazards.iloc[2] < hazards.iloc[3] <= 100.0


def test_canton_sensitivity_and_full_risk_tables(tmp_path: Path) -> None:
    paths = _make_tmp_paths(tmp_path)
    dates = pd.date_range("2000-01-01", periods=24, freq="MS")

    enso_df = pd.DataFrame(
        {
            "date": dates,
            "oni": [0.8 if i % 2 == 0 else 0.1 for i in range(len(dates))],
        }
    )
    prov_rows = []
    cant_rows = []
    for d in dates:
        prov_rows.append(
            {
                "station_id": "EC09",
                "date": d,
                "month": d.month,
                "precip_mm": 100.0,
            }
        )
        cant_rows.append(
            {
                "station_id": "EC0901",
                "prov_pcode": "EC09",
                "date": d,
                "month": d.month,
                "precip_mm": 130.0,
            }
        )
        cant_rows.append(
            {
                "station_id": "EC0902",
                "prov_pcode": "EC09",
                "date": d,
                "month": d.month,
                "precip_mm": 80.0,
            }
        )
    prov_monthly = pd.DataFrame(prov_rows)
    cant_monthly = pd.DataFrame(cant_rows)

    sens = compute_canton_sensitivity(cant_monthly, prov_monthly, enso_df)
    assert len(sens) == 2
    assert np.isclose(sens.loc[sens["pcode"] == "EC0901", "canton_wet_ratio"].iloc[0], 1.3)

    exposure_df = pd.DataFrame(
        {
            "pcode": ["EC0901", "EC0902"],
            "canton": ["Guayaquil", "Daule"],
            "prov_pcode": ["EC09", "EC09"],
            "provincia": ["Guayas", "Guayas"],
            "region": ["Costa", "Costa"],
            "is_znd": [False, False],
            "area_km2": [4000.0, 500.0],
            "centroid_lat": [-2.17, -1.86],
            "centroid_lon": [-79.92, -79.98],
            "population_2022": [2_746_403.0, 220_000.0],
            "pop_density_hab_km2": [686.6, 440.0],
            "elevation_mean_m": [18.0, 12.0],
            "lowland_fraction_lt300m": [1.0, 1.0],
            "lowland_score": [94.0, 96.0],
            "density_score": [78.0, 68.0],
        }
    )

    op_fc_rows = []
    for h in range(1, 7):
        op_fc_rows.append(
            {
                "station_id": "EC09",
                "provincia": "Guayas",
                "region": "Costa",
                "origin_date": pd.Timestamp("2026-11-01"),
                "target_date": pd.Timestamp("2026-11-01") + pd.DateOffset(months=h),
                "horizon": h,
                "y_clim_mean_mm": 150.0,
                "y_clim_std_mm": 60.0,
                "pred_clim_mm": 0.0,
                "pred_pers_mm": 20.0,
                "pred_gb_mm": 90.0 + h * 5,
                "pred_tft_mm": 75.0 + h * 4,
                "pred_ens_mm": 82.5 + h * 4.5,
                "oni": 2.1,
                "roni": 1.8,
                "nino12_anom": 3.5,
            }
        )
    op_fc = pd.DataFrame(op_fc_rows)

    bt_fc = pd.DataFrame(
        {
            "station_id": ["EC09", "EC09"],
            "provincia": ["Guayas", "Guayas"],
            "region": ["Costa", "Costa"],
            "event_name": ["1997-98", "1997-98"],
            "target_date": [pd.Timestamp("1998-01-01"), pd.Timestamp("1998-02-01")],
            "horizon": [1, 1],
            "y_clim_mean_mm": [200.0, 260.0],
            "y_clim_std_mm": [80.0, 90.0],
            "y_anom_mm": [220.0, 310.0],
            "pred_gb_mm": [180.0, 250.0],
            "pred_tft_mm": [160.0, 220.0],
            "pred_ens_mm": [170.0, 235.0],
            "oni": [2.2, 2.0],
            "roni": [2.0, 1.8],
            "nino12_anom": [3.8, 3.6],
        }
    )

    built = _build_risk_rows(
        exposure_df.assign(canton_wet_ratio=[1.2, 0.9]),
        op_fc[op_fc["horizon"] == 1],
        "Ensemble (GB + TFT)",
        "pred_ens_mm",
        "h=1",
        "2026-12",
        "operational",
    )
    assert built.loc[0, "alert_level"] in {"Naranja", "Rojo", "Amarillo", "Verde"}

    exposure_df.to_parquet(paths.canton_exposure_parquet, index=False)
    cant_monthly.to_parquet(paths.precip_cantonal_parquet, index=False)
    prov_monthly.to_parquet(paths.precip_provincial_parquet, index=False)
    enso_df.to_parquet(paths.enso_parquet, index=False)
    op_fc.to_parquet(paths.operational_forecasts_parquet, index=False)
    bt_fc.to_parquet(paths.backtest_predictions_parquet, index=False)

    op_risk, ev_risk = compute_and_save_cantonal_risk(paths)
    assert not op_risk.empty and not ev_risk.empty
    assert paths.canton_risk_parquet.exists()
    assert paths.canton_risk_events_parquet.exists()
    assert {"peak_1_3m", "peak_1_6m", "h=1"}.issubset(set(op_risk["period_key"]))
    assert set(ev_risk["period_key"]) == {"1997-98"}


def test_generate_canton_pdf_report_bytes() -> None:
    canton_row = pd.Series(
        {
            "pcode": "EC0901",
            "canton": "Guayaquil",
            "prov_pcode": "EC09",
            "provincia": "Guayas",
            "region": "Costa",
            "period_key": "peak_1_3m",
            "target_label": "Pico 1–3m",
            "model": "Ensemble (GB + TFT)",
            "risk_index": 76.4,
            "alert_level": "Rojo",
            "population_2022": 2_746_403.0,
            "pop_density_hab_km2": 620.5,
            "elevation_mean_m": 18.0,
            "forecast_anom_mm": 120.5,
            "forecast_anom_pct": 54.2,
            "forecast_precip_mm": 342.8,
            "clim_mean_mm": 222.3,
            "oni": 2.73,
            "roni": 2.15,
            "nino12_anom": 5.68,
            "canton_wet_ratio": 1.05,
            "hazard_score": 78.0,
            "lowland_score": 94.0,
            "density_score": 72.0,
            "exposure_score": 84.1,
        }
    )
    prov_fc = pd.DataFrame(
        {
            "horizon": [1, 2, 3, 4, 5, 6],
            "target_date": pd.date_range("2026-12-01", periods=6, freq="MS"),
            "y_clim_mean_mm": [80.0, 210.0, 250.0, 220.0, 140.0, 40.0],
            "pred_ens_mm": [40.0, 90.0, 110.0, 85.0, 30.0, 10.0],
        }
    )
    enso_df = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=36, freq="MS"),
            "oni": [0.5] * 36,
            "roni": [0.4] * 36,
            "nino12_anom": [1.0] * 36,
        }
    )
    pdf_bytes = generate_canton_pdf_report(canton_row, prov_fc, enso_df, model_col="pred_ens_mm")
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 15_000


def _make_santa_elena_naranja_row() -> pd.Series:
    return pd.Series(
        {
            "pcode": "EC2401",
            "canton": "Santa Elena",
            "prov_pcode": "EC24",
            "provincia": "Santa Elena",
            "region": "Costa",
            "period_key": "peak_1_3m",
            "target_label": "Pico 1–3m",
            "model": "Ensemble (GB + TFT)",
            "risk_index": 70.8,
            "alert_level": "Naranja",
            "population_2022": 186_687.0,
            "pop_density_hab_km2": 50.9,
            "elevation_mean_m": 87.0,
            "forecast_anom_mm": 152.3,
            "forecast_anom_pct": 105.0,
            "forecast_precip_mm": 297.4,
            "clim_mean_mm": 145.1,
            "oni": 2.73,
            "roni": 2.15,
            "nino12_anom": 5.68,
            "canton_wet_ratio": 1.02,
            "hazard_score": 69.3,
            "lowland_score": 88.0,
            "density_score": 52.0,
            "exposure_score": 71.8,
        }
    )


def _make_duran_rojo_row() -> pd.Series:
    return pd.Series(
        {
            "pcode": "EC0907",
            "canton": "Duran",
            "prov_pcode": "EC09",
            "provincia": "Guayas",
            "region": "Costa",
            "period_key": "peak_1_3m",
            "target_label": "Pico 1–3m",
            "model": "Ensemble (GB + TFT)",
            "risk_index": 81.4,
            "alert_level": "Rojo",
            "population_2022": 303_910.0,
            "pop_density_hab_km2": 935.0,
            "elevation_mean_m": 3.0,
            "forecast_anom_mm": 225.3,
            "forecast_anom_pct": 116.1,
            "forecast_precip_mm": 419.4,
            "clim_mean_mm": 194.1,
            "oni": 2.73,
            "roni": 2.15,
            "nino12_anom": 5.68,
            "canton_wet_ratio": 1.12,
            "hazard_score": 76.6,
            "lowland_score": 98.0,
            "density_score": 76.0,
            "exposure_score": 88.1,
        }
    )


def _make_guayaquil_rojo_row() -> pd.Series:
    return pd.Series(
        {
            "pcode": "EC0901",
            "canton": "Guayaquil",
            "prov_pcode": "EC09",
            "provincia": "Guayas",
            "region": "Costa",
            "period_key": "peak_1_3m",
            "target_label": "Pico 1–3m",
            "model": "Ensemble (GB + TFT)",
            "risk_index": 77.7,
            "alert_level": "Rojo",
            "population_2022": 2_746_403.0,
            "pop_density_hab_km2": 620.5,
            "elevation_mean_m": 19.0,
            "forecast_anom_mm": 170.2,
            "forecast_anom_pct": 116.1,
            "forecast_precip_mm": 316.8,
            "clim_mean_mm": 146.6,
            "oni": 2.73,
            "roni": 2.15,
            "nino12_anom": 5.68,
            "canton_wet_ratio": 1.05,
            "hazard_score": 72.7,
            "lowland_score": 94.0,
            "density_score": 72.0,
            "exposure_score": 84.1,
        }
    )


def _extract_pdf_pages_text(pdf_bytes: bytes) -> list[str]:
    """Pure-Python text extractor for ReportLab PDFs (supports ASCII85Decode + FlateDecode)."""
    import base64
    import re
    import zlib

    def _decode_pdf_str(raw: bytes) -> str:
        def _repl(match: re.Match[bytes]) -> bytes:
            esc = match.group(1)
            if esc.isdigit():
                return bytes([int(esc, 8) & 0xFF])
            return {
                b"n": b"\n",
                b"r": b"\r",
                b"t": b"\t",
                b"b": b"\b",
                b"f": b"\f",
                b"(": b"(",
                b")": b")",
                b"\\": b"\\",
            }.get(esc, esc)

        unescaped = re.sub(rb"\\([0-7]{1,3}|[nrtbf()\\])", _repl, raw)
        return unescaped.decode("latin-1", errors="ignore")

    def _decode_stream(hdr: bytes, data: bytes) -> str:
        if b"/Subtype /Image" in hdr or b"/Subtype/Image" in hdr:
            return ""
        payload = data.strip()
        try:
            if b"ASCII85Decode" in hdr:
                payload = base64.a85decode(payload, adobe=True)
            content = zlib.decompress(payload) if b"FlateDecode" in hdr else payload
        except (ValueError, zlib.error):
            return ""
        chunks: list[str] = []
        for m in re.finditer(rb"\(((?:\\.|[^\\()])*)\)\s*Tj|\[((?:.|\n)*?)\]\s*TJ", content):
            if m.group(1) is not None:
                chunks.append(_decode_pdf_str(m.group(1)))
            elif m.group(2) is not None:
                parts = [
                    _decode_pdf_str(sm.group(1))
                    for sm in re.finditer(rb"\(((?:\\.|[^\\()])*)\)", m.group(2))
                ]
                chunks.append("".join(parts))
        return " ".join(c for c in chunks if c)

    streams: list[str] = []
    for m in re.finditer(rb"<<(.*?)>>\s*stream\r?\n(.*?)endstream", pdf_bytes, re.DOTALL):
        text = _decode_stream(m.group(1), m.group(2))
        if text.strip():
            streams.append(text)
    return streams


def _measure_pdf_story_heights(story: list[object], avail_w: float, avail_h: float) -> list[float]:
    from reportlab.platypus import PageBreak, Spacer

    heights: list[float] = []
    cur_h = 0.0
    prev_space_after = 0.0
    for item in story:
        if isinstance(item, PageBreak):
            heights.append(cur_h)
            cur_h = 0.0
            prev_space_after = 0.0
            continue
        if isinstance(item, Spacer):
            cur_h += float(item.height)
            prev_space_after = 0.0
            continue
        space_before = float(getattr(item, "getSpaceBefore", lambda: 0.0)())
        space_after = float(getattr(item, "getSpaceAfter", lambda: 0.0)())
        _, h = item.wrap(avail_w, avail_h)  # type: ignore[attr-defined]
        cur_h += max(prev_space_after, space_before) + float(h)
        prev_space_after = space_after
    heights.append(cur_h)
    return heights


def test_pdf_santa_elena_naranja_and_duran_rojo_safety_and_layout() -> None:
    import re

    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch

    from alerta_nino_ec.pages.build_site import INAMHI_ALERTS_URL, PREVENTIVE_DISCLAIMER
    from alerta_nino_ec.reports.pdf_generator import _build_canton_pdf_story

    prov_fc = pd.DataFrame(
        {
            "horizon": [1, 2, 3, 4, 5, 6],
            "target_date": pd.date_range("2026-12-01", periods=6, freq="MS"),
            "y_clim_mean_mm": [80.0, 210.0, 250.0, 220.0, 140.0, 40.0],
            "pred_ens_mm": [40.0, 90.0, 110.0, 85.0, 30.0, 10.0],
        }
    )
    enso_df = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=36, freq="MS"),
            "oni": [0.8] * 36,
            "roni": [0.6] * 36,
            "nino12_anom": [1.5] * 36,
        }
    )

    banned = [
        "rodillas",
        "mitad de la llanta",
        "desconecta breakers",
        "corta energía eléctrica",
        "evacúa de forma preventiva",
        "evacúa de inmediato",
    ]
    avail_w = letter[0] - 1.2 * inch
    avail_h = letter[1] - 0.9 * inch

    for row in [
        _make_santa_elena_naranja_row(),
        _make_duran_rojo_row(),
        _make_guayaquil_rojo_row(),
    ]:
        pdf_bytes = generate_canton_pdf_report(row, prov_fc, enso_df, model_col="pred_ens_mm")
        n_pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf_bytes))
        assert n_pages == 2, f"{row['canton']} expected 2 pages, got {n_pages}"

        pages = _extract_pdf_pages_text(pdf_bytes)
        assert len(pages) == 2, f"{row['canton']} extracted {len(pages)} text streams"
        p1, p2 = pages[0], pages[1]

        disc_idx = p1.find(PREVENTIVE_DISCLAIMER)
        inamhi_idx = p1.find(INAMHI_ALERTS_URL.replace("https://", ""))
        kpi_idx = p1.find("Indicador")
        assert disc_idx != -1, f"{row['canton']} missing disclaimer on page 1"
        assert inamhi_idx != -1, f"{row['canton']} missing INAMHI alerts URL on page 1"
        assert kpi_idx != -1 and disc_idx < kpi_idx and inamhi_idx < kpi_idx

        p_all_lower = (p1 + " " + p2).lower()
        for phrase in banned:
            assert phrase not in p_all_lower, f"{row['canton']} contains banned phrase {phrase!r}"

        assert "No cruces a pie ni en vehículo calles, vías o cauces inundados." in p2
        assert "No manipules el tablero eléctrico" in p2
        if row["alert_level"] == "Rojo":
            assert "Prepara una ruta segura" in p2
            assert "sigue las órdenes oficiales de evacuación" in p2

        story = _build_canton_pdf_story(row, prov_fc, enso_df, model_col="pred_ens_mm")
        heights = _measure_pdf_story_heights(story, avail_w, avail_h)
        assert len(heights) == 2
        assert heights[0] <= avail_h, f"{row['canton']} page 1 overflow: {heights[0]} > {avail_h}"
        assert heights[1] <= avail_h, f"{row['canton']} page 2 overflow: {heights[1]} > {avail_h}"


def test_pdf_historical_mode_excludes_future_forecast_and_current_enso() -> None:
    import re

    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch

    from alerta_nino_ec.pages.build_site import build_share_url
    from alerta_nino_ec.reports.pdf_generator import _build_canton_pdf_story

    # Intentionally supply FUTURE operational forecasts and CURRENT 2024-2026 ENSO values
    # to verify historical PDF generation never leaks them into an event analysis PDF.
    op_prov_fc = pd.DataFrame(
        {
            "horizon": [1, 2, 3, 4, 5, 6],
            "origin_date": [pd.Timestamp("2026-11-01")] * 6,
            "target_date": pd.date_range("2026-12-01", periods=6, freq="MS"),
            "y_clim_mean_mm": [80.0, 210.0, 250.0, 220.0, 140.0, 40.0],
            "pred_ens_mm": [40.0, 90.0, 110.0, 85.0, 30.0, 10.0],
        }
    )
    enso_current_only = pd.DataFrame(
        {
            "date": pd.date_range("2024-10-01", periods=25, freq="MS"),
            "oni": [2.73] * 25,
            "roni": [2.15] * 25,
            "nino12_anom": [5.68] * 25,
        }
    )
    enso_with_1997 = pd.concat(
        [
            pd.DataFrame(
                {
                    "date": pd.date_range("1997-05-01", periods=16, freq="MS"),
                    "oni": [2.37 if i == 7 else 1.5 for i in range(16)],
                    "roni": [2.28 if i == 7 else 1.4 for i in range(16)],
                    "nino12_anom": [3.96 if i == 3 else 2.2 for i in range(16)],
                }
            ),
            enso_current_only,
        ],
        ignore_index=True,
    )
    bt_1997 = pd.DataFrame(
        {
            "station_id": ["EC09"] * 16,
            "provincia": ["Guayas"] * 16,
            "event_name": ["1997-98"] * 16,
            "horizon": [1] * 16,
            "target_date": pd.date_range("1997-05-01", periods=16, freq="MS"),
            "y_anom_mm": [30.0 + i * 25.0 for i in range(16)],
            "pred_ens_mm": [20.0 + i * 20.0 for i in range(16)],
        }
    )

    row_1997 = pd.Series(
        {
            "pcode": "EC0901",
            "canton": "Guayaquil",
            "prov_pcode": "EC09",
            "provincia": "Guayas",
            "region": "Costa",
            "period_key": "1997-98",
            "target_label": "Pico El Niño 1997-98",
            "model": "Ensemble (GB + TFT)",
            "risk_index": 86.3,
            "alert_level": "Rojo",
            "population_2022": 2_746_403.0,
            "pop_density_hab_km2": 620.5,
            "elevation_mean_m": 19.0,
            "forecast_anom_mm": 349.0,
            "forecast_anom_pct": 150.0,
            "forecast_precip_mm": 581.6,
            "clim_mean_mm": 232.6,
            "oni": 1.91,
            "roni": 1.82,
            "nino12_anom": 2.64,
            "canton_wet_ratio": 1.05,
            "hazard_score": 83.5,
            "lowland_score": 94.0,
            "density_score": 72.0,
            "exposure_score": 84.1,
        }
    )

    row_2015_missing_enso = row_1997.copy()
    row_2015_missing_enso["period_key"] = "2015-16"
    row_2015_missing_enso["target_label"] = "Pico El Niño 2015-16"
    row_2015_missing_enso["model"] = "Observado (CHIRPS v2)"
    row_2015_missing_enso["oni"] = float("nan")
    row_2015_missing_enso["roni"] = float("nan")
    row_2015_missing_enso["nino12_anom"] = float("nan")
    row_2015_missing_enso["alert_level"] = "Naranja"
    row_2015_missing_enso["risk_index"] = 60.9

    avail_w = letter[0] - 1.2 * inch
    avail_h = letter[1] - 0.9 * inch

    # Case 1: 1997-98 with verifiable historical backtest & ENSO
    pdf_97 = generate_canton_pdf_report(
        row_1997,
        op_prov_fc,
        enso_with_1997,
        model_col="pred_ens_mm",
        backtest_df=bt_1997,
        profile="gad",
    )
    assert len(re.findall(rb"/Type\s*/Page[^s]", pdf_97)) == 2
    p1_97, p2_97 = _extract_pdf_pages_text(pdf_97)
    all_97 = p1_97 + " " + p2_97
    assert "May 1997" in p1_97 and "Ago 1998" in p1_97
    assert "NO ES UN AVISO VIGENTE" in p1_97
    assert "+1.91 / +1.82" in p1_97
    assert "+2.64" in p1_97
    assert "2.73" not in all_97 and "5.68" not in all_97
    assert "Pronóstico mensual" not in all_97
    all_97_no_gen = re.sub(r"Generado:\s*\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}\s*UTC", "", all_97)
    assert "Dic 2026" not in all_97_no_gen and "Ene 2027" not in all_97_no_gen
    assert "2027-01" not in all_97_no_gen and "2027-02" not in all_97_no_gen
    assert "Ejercicio Histórico" in p2_97
    expected_97_url = build_share_url(
        "EC0901", perfil="gad", mode="event", evento="1997-98", modelo="Ensemble (GB + TFT)"
    )
    assert expected_97_url in p2_97.replace(" ", "")
    heights_97 = _measure_pdf_story_heights(
        _build_canton_pdf_story(
            row_1997, op_prov_fc, enso_with_1997, backtest_df=bt_1997, profile="gad"
        ),
        avail_w,
        avail_h,
    )
    assert heights_97[0] <= avail_h and heights_97[1] <= avail_h

    # Case 2: 2015-16 without backtest_df and without historical ENSO rows
    pdf_15 = generate_canton_pdf_report(
        row_2015_missing_enso,
        op_prov_fc,
        enso_current_only,
        model_col="y_anom_mm",
        backtest_df=None,
        profile="hogar",
    )
    assert len(re.findall(rb"/Type\s*/Page[^s]", pdf_15)) == 2
    p1_15, p2_15 = _extract_pdf_pages_text(pdf_15)
    all_15 = p1_15 + " " + p2_15
    assert "May 2015" in p1_15 and "Ago 2016" in p1_15
    assert "No disponible" in p1_15
    assert "2.73" not in all_15 and "5.68" not in all_15
    assert "Pronóstico mensual" not in all_15
    all_15_no_gen = re.sub(r"Generado:\s*\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}\s*UTC", "", all_15)
    assert "Dic 2026" not in all_15_no_gen and "Ene 2027" not in all_15_no_gen
    assert "2027-01" not in all_15_no_gen and "2027-02" not in all_15_no_gen
    assert "solo está disponible en modo operativo" in p1_15
    expected_15_url = build_share_url(
        "EC0901",
        perfil="hogar",
        mode="event",
        evento="2015-16",
        modelo="Observado (CHIRPS v2)",
    )
    assert expected_15_url in p2_15.replace(" ", "")
    heights_15 = _measure_pdf_story_heights(
        _build_canton_pdf_story(
            row_2015_missing_enso, op_prov_fc, enso_current_only, profile="hogar"
        ),
        avail_w,
        avail_h,
    )
    assert heights_15[0] <= avail_h and heights_15[1] <= avail_h


def test_pdf_operational_mode_includes_reference_dates_and_canonical_url() -> None:
    from alerta_nino_ec.pages.build_site import build_share_url

    row = _make_guayaquil_rojo_row()
    prov_fc = pd.DataFrame(
        {
            "horizon": [1, 2, 3, 4, 5, 6],
            "origin_date": [pd.Timestamp("2026-11-01")] * 6,
            "target_date": pd.date_range("2026-12-01", periods=6, freq="MS"),
            "y_clim_mean_mm": [80.0, 210.0, 250.0, 220.0, 140.0, 40.0],
            "pred_ens_mm": [40.0, 90.0, 110.0, 85.0, 30.0, 10.0],
        }
    )
    enso_df = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=34, freq="MS"),
            "oni": [0.8] * 34,
            "roni": [0.6] * 34,
            "nino12_anom": [1.5] * 34,
        }
    )
    pdf_bytes = generate_canton_pdf_report(row, prov_fc, enso_df, model_col="pred_ens_mm")
    p1, p2 = _extract_pdf_pages_text(pdf_bytes)
    assert "2026-11-01" in p1
    assert "Oct 2026" in p1
    expected_url = build_share_url(
        "EC0901",
        perfil="hogar",
        mode="operational",
        horizonte="peak_1_3m",
        modelo="Ensemble (GB + TFT)",
    )
    assert expected_url in p2.replace(" ", "")


def test_pdf_2page_layout_across_four_regions_profiles_and_stages() -> None:
    import re

    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch

    from alerta_nino_ec.pages.build_site import build_share_url
    from alerta_nino_ec.reports.pdf_generator import _build_canton_pdf_story

    prov_fc = pd.DataFrame(
        {
            "horizon": [1, 2, 3, 4, 5, 6],
            "origin_date": [pd.Timestamp("2026-11-01")] * 6,
            "target_date": pd.date_range("2026-12-01", periods=6, freq="MS"),
            "y_clim_mean_mm": [80.0, 210.0, 250.0, 220.0, 140.0, 40.0],
            "pred_ens_mm": [40.0, 90.0, 110.0, 85.0, 30.0, 10.0],
        }
    )
    enso_df = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=34, freq="MS"),
            "oni": [0.8] * 34,
            "roni": [0.6] * 34,
            "nino12_anom": [1.5] * 34,
        }
    )

    cuenca_row = _make_guayaquil_rojo_row().copy()
    cuenca_row["pcode"] = "EC0101"
    cuenca_row["canton"] = "Cuenca"
    cuenca_row["prov_pcode"] = "EC01"
    cuenca_row["provincia"] = "Azuay"
    cuenca_row["region"] = "Sierra"
    cuenca_row["elevation_mean_m"] = 3239.0
    cuenca_row["pop_density_hab_km2"] = 186.5
    cuenca_row["risk_index"] = 44.8
    cuenca_row["alert_level"] = "Amarillo"

    tena_row = cuenca_row.copy()
    tena_row["pcode"] = "EC1501"
    tena_row["canton"] = "Tena"
    tena_row["prov_pcode"] = "EC15"
    tena_row["provincia"] = "Napo"
    tena_row["region"] = "Amazonía"
    tena_row["elevation_mean_m"] = 1060.0
    tena_row["pop_density_hab_km2"] = 20.7
    tena_row["risk_index"] = 0.0
    tena_row["alert_level"] = "Verde"
    tena_row["forecast_anom_mm"] = -5.1
    tena_row["forecast_anom_pct"] = -2.0

    orellana_row = tena_row.copy()
    orellana_row["pcode"] = "EC2201"
    orellana_row["canton"] = "Orellana"
    orellana_row["prov_pcode"] = "EC22"
    orellana_row["provincia"] = "Orellana"
    orellana_row["elevation_mean_m"] = 298.0
    orellana_row["pop_density_hab_km2"] = 13.5

    cases = [
        (_make_guayaquil_rojo_row(), "hogar", "preparacion", "auto", "auto", None),
        (
            _make_santa_elena_naranja_row(),
            "agricultura",
            "evento",
            "zona_baja",
            "rural",
            "Pechiche / Chanduy (escala cantonal Santa Elena)",
        ),
        (cuenca_row, "escuela", "preparacion", "ladera", "urbano", None),
        (tena_row, "gad", "recuperacion", "ladera", "rural", None),
        (orellana_row, "hogar", "preparacion", "zona_baja", "rural", None),
    ]

    avail_w = letter[0] - 1.2 * inch
    avail_h = letter[1] - 0.9 * inch
    banned = ["rodillas", "mitad de la llanta", "desconecta breakers", "sin peligro", "sin riesgo"]

    for row, prof, stage, exp, env, loc_note in cases:
        pdf_bytes = generate_canton_pdf_report(
            row,
            prov_fc,
            enso_df,
            model_col="pred_ens_mm",
            profile=prof,
            stage=stage,
            exposicion=exp,
            entorno=env,
            locality_note=loc_note,
        )
        n_pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf_bytes))
        assert n_pages == 2, f"{row['canton']}/{prof}/{stage} expected 2 pages, got {n_pages}"

        p1, p2 = _extract_pdf_pages_text(pdf_bytes)
        all_txt = (p1 + " " + p2).lower()
        assert "sin información oficial verificada" in p1.lower()
        assert any(tok in p1 for tok in ("24–72", "24-72", "24\x9672"))
        if loc_note:
            assert "pechiche" in p1.lower()
        assert "prioridades" in p2.lower() or "prioritarias" in p2.lower()
        assert "evitar" in p2.lower()
        assert "911" in p2
        assert "2026-12-31" in p2
        for phrase in banned:
            assert phrase not in all_txt, f"Banned {phrase!r} in {row['canton']}/{prof}/{stage}"

        expected_url = build_share_url(
            str(row["pcode"]),
            perfil=prof,
            mode="operational",
            horizonte="peak_1_3m",
            modelo="Ensemble (GB + TFT)",
            etapa=stage,
            exposicion=exp,
            entorno=env,
        )
        assert expected_url in p2.replace(" ", "")

        heights = _measure_pdf_story_heights(
            _build_canton_pdf_story(
                row,
                prov_fc,
                enso_df,
                model_col="pred_ens_mm",
                profile=prof,
                stage=stage,
                exposicion=exp,
                entorno=env,
                locality_note=loc_note,
            ),
            avail_w,
            avail_h,
        )
        assert heights[0] <= avail_h, f"{row['canton']} P1 overflow {heights[0]} > {avail_h}"
        assert heights[1] <= avail_h, f"{row['canton']} P2 overflow {heights[1]} > {avail_h}"


def test_pdf_stale_freshness_warning_and_historical_isolation() -> None:
    row = _make_guayaquil_rojo_row()
    prov_fc = pd.DataFrame(
        {
            "horizon": [1, 2, 3, 4, 5, 6],
            "origin_date": [pd.Timestamp("2026-11-01")] * 6,
            "target_date": pd.date_range("2026-12-01", periods=6, freq="MS"),
            "y_clim_mean_mm": [80.0, 210.0, 250.0, 220.0, 140.0, 40.0],
            "pred_ens_mm": [40.0, 90.0, 110.0, 85.0, 30.0, 10.0],
        }
    )
    enso_df = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=34, freq="MS"),
            "oni": [0.8] * 34,
            "roni": [0.6] * 34,
            "nino12_anom": [1.5] * 34,
        }
    )
    stale_meta = {
        "overall_status": "stale",
        "stale_feeds": ["chirps", "enso"],
        "missing_feeds": ["official_alerts"],
    }
    pdf_bytes = generate_canton_pdf_report(
        row, prov_fc, enso_df, model_col="pred_ens_mm", freshness_meta=stale_meta
    )
    p1, _ = _extract_pdf_pages_text(pdf_bytes)
    assert "atrasad" in p1.lower()
