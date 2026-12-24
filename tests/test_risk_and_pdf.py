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
