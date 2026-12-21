from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from alerta_nino_ec.config import ProjectPaths
from alerta_nino_ec.features.engineering import (
    build_base_panel,
    build_horizon_dataset,
    build_sequence_samples,
    compute_province_static_meta,
    fit_climatology,
    is_test_event_mask,
    prepare_and_save_climatology,
)
from alerta_nino_ec.models.baselines import ClimatologyBaseline, PersistenceBaseline
from alerta_nino_ec.models.deep_learning import TemporalFusionForecaster
from alerta_nino_ec.models.evaluation import (
    _collect_tft_predictions_frame,
    _summarize_metrics,
    compute_metrics,
    train_and_evaluate_all,
)
from alerta_nino_ec.models.gradient_boosting import GradientBoostingForecaster


def test_climatology_excludes_test_events(sample_prov_precip_df: pd.DataFrame) -> None:
    df = sample_prov_precip_df.copy()
    # Inflate rainfall massively during 1997-98 test window
    df.loc[is_test_event_mask(df["date"]), "precip_mm"] = 9999.0
    clim = fit_climatology(df)
    assert clim["clim_mean_mm"].max() < 1000.0


def test_anti_leakage_in_horizon_split(
    sample_prov_precip_df: pd.DataFrame,
    sample_enso_df: pd.DataFrame,
) -> None:
    clim = fit_climatology(sample_prov_precip_df)
    meta = compute_province_static_meta()
    panel = build_base_panel(sample_prov_precip_df, sample_enso_df, clim, meta)
    h1_df, feat_cols = build_horizon_dataset(panel, horizon=1, climatology=clim)
    train_rows = h1_df[h1_df["is_train_eligible"]]
    assert not is_test_event_mask(train_rows["origin_date"]).any()
    assert not is_test_event_mask(train_rows["target_date_filled"]).any()
    assert len(feat_cols) > 30


def test_models_fit_predict_save_load(
    sample_prov_precip_df: pd.DataFrame,
    sample_enso_df: pd.DataFrame,
    tmp_path: Path,
) -> None:
    clim = fit_climatology(sample_prov_precip_df)
    meta = compute_province_static_meta()
    panel = build_base_panel(sample_prov_precip_df, sample_enso_df, clim, meta)

    # Baselines
    h1_df, _ = build_horizon_dataset(panel, horizon=1, climatology=clim)
    assert np.all(ClimatologyBaseline().predict(h1_df) == 0.0)
    assert len(PersistenceBaseline().predict(h1_df)) == len(h1_df)

    # Gradient Boosting (small fast fit with permutation importances)
    horizon_frames = {h: build_horizon_dataset(panel, h, clim) for h in (1, 2)}
    gb = GradientBoostingForecaster(horizons=(1, 2), max_iter=20, max_depth=3)
    gb.fit(horizon_frames, compute_importance=True)
    p_mm, lo, hi = gb.predict(horizon_frames[1][0].head(10), horizon=1)
    assert p_mm.shape == (10,)
    assert np.all(hi >= lo)
    gb_file = tmp_path / "gb.joblib"
    gb.save(gb_file)
    gb_loaded = GradientBoostingForecaster.load(gb_file)
    p2, _, _ = gb_loaded.predict(horizon_frames[1][0].head(10), horizon=1)
    assert np.allclose(p_mm, p2)

    # PyTorch TFT-LSTM (2 epochs CPU smoke test)
    seq = build_sequence_samples(panel, seq_len=6, horizons=(1, 2))
    tft = TemporalFusionForecaster(
        num_provinces=24, horizons=(1, 2), max_epochs=2, hidden_dim=16, device="cpu"
    )
    tft.fit(seq)
    preds = tft.predict_mm(seq)
    assert preds.shape == (len(seq["x_seq"]), 2)
    assert np.isfinite(preds).all()
    tft_df = _collect_tft_predictions_frame(seq, preds, tft, horizons=(1, 2))
    assert not tft_df.empty
    assert set(["pred_tft_mm", "tft_lower_mm", "tft_upper_mm"]).issubset(tft_df.columns)

    tft_file = tmp_path / "tft.pt"
    tft.save(tft_file)
    tft_loaded = TemporalFusionForecaster.load(tft_file, device="cpu")
    preds2 = tft_loaded.predict_mm(seq)
    assert np.allclose(preds, preds2, atol=1e-4)

    # Metrics helper (normal + empty array edge case)
    m = compute_metrics(
        np.array([10.0, 20.0, -5.0]),
        np.array([12.0, 18.0, -4.0]),
        clim_std=np.array([8.0, 8.0, 8.0]),
    )
    assert m["skill_score_mae"] > 0.7
    m_empty = compute_metrics(np.array([np.nan]), np.array([1.0]))
    assert m_empty["n_samples"] == 0.0


def test_train_and_evaluate_all_end_to_end_synthetic(
    sample_prov_precip_df: pd.DataFrame,
    sample_enso_df: pd.DataFrame,
    tmp_path: Path,
) -> None:
    paths = ProjectPaths(
        root=tmp_path,
        data_raw=tmp_path / "data" / "raw",
        data_processed=tmp_path / "data" / "processed",
        data_manifests=tmp_path / "data" / "manifests",
        models=tmp_path / "models",
        reports=tmp_path / "reports",
    )
    paths.ensure_dirs()
    # Extend synthetic precip/ENSO slightly into 2025 so operational rows exist
    extra_dates = pd.date_range("2025-01-01", "2025-03-01", freq="MS")
    extra_enso = pd.DataFrame(
        {
            "date": extra_dates,
            "year": extra_dates.year,
            "month": extra_dates.month,
            "oni": [1.2, 1.4, 1.5],
            "roni": [1.0, 1.2, 1.3],
            "nino12_anom": [1.6, 1.8, 2.0],
            "nino34_anom": [1.2, 1.4, 1.5],
            "nino3_anom": [1.3, 1.5, 1.6],
            "nino4_anom": [0.8, 0.9, 1.0],
            "oni_phase": ["El Niño"] * 3,
        }
    )
    full_enso = pd.concat([sample_enso_df, extra_enso], ignore_index=True)
    extra_precip = []
    for pcode in ("EC09", "EC13", "EC17", "EC16"):
        for d in extra_dates:
            extra_precip.append(
                {
                    "station_id": pcode,
                    "date": d,
                    "year": d.year,
                    "month": d.month,
                    "precip_mm": 120.0,
                    "version": "final",
                }
            )
    full_precip = pd.concat([sample_prov_precip_df, pd.DataFrame(extra_precip)], ignore_index=True)
    full_enso.to_parquet(paths.enso_parquet, index=False)
    full_precip.to_parquet(paths.precip_provincial_parquet, index=False)

    saved_clim = prepare_and_save_climatology(paths)
    assert not saved_clim.empty

    summary = train_and_evaluate_all(paths, max_epochs=2, device="cpu")
    assert summary["device_used"] == "cpu"
    assert (paths.models / "gb_forecaster.joblib").exists()
    assert (paths.models / "tft_lstm_forecaster.pt").exists()
    assert paths.backtest_predictions_parquet.exists()
    assert paths.operational_forecasts_parquet.exists()
    bt = pd.read_parquet(paths.backtest_predictions_parquet)
    metrics = _summarize_metrics(bt)
    assert "overall" in set(metrics["slice_type"])
    assert "costa_overall" in set(metrics["slice_type"])
