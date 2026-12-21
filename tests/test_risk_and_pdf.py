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
