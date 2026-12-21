"""Event-based model evaluation, training orchestrator, and operational forecasting."""

from __future__ import annotations

import json
import logging
from typing import Any

import numpy as np
import pandas as pd

from alerta_nino_ec.config import (
    DEFAULT_PATHS,
    ECUADOR_PROVINCES,
    FORECAST_HORIZONS,
    TEST_EVENT_WINDOWS,
    ProjectPaths,
)
from alerta_nino_ec.features.engineering import (
    build_base_panel,
    build_horizon_dataset,
    build_sequence_samples,
    compute_province_static_meta,
    fit_climatology,
)
from alerta_nino_ec.models.baselines import ClimatologyBaseline, PersistenceBaseline
from alerta_nino_ec.models.deep_learning import TemporalFusionForecaster
from alerta_nino_ec.models.gradient_boosting import GradientBoostingForecaster

logger = logging.getLogger(__name__)


def compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    clim_mae_ref: float | None = None,
    clim_rmse_ref: float | None = None,
    clim_std: np.ndarray | None = None,
) -> dict[str, float]:
    """Compute regression and El Niño skill metrics against climatology baseline.

    Args:
        y_true: Observed precipitation anomalies (mm).
        y_pred: Forecasted precipitation anomalies (mm).
        clim_mae_ref: Climatology baseline MAE (mm) for MAE skill score.
        clim_rmse_ref: Climatology baseline RMSE (mm) for RMSE skill score.
        clim_std: Optional monthly climatology std (mm) for wet-extreme hit rate.

    Returns:
        Dictionary containing MAE, RMSE, skill scores, Pearson r, and wet hit rate.
    """
    valid = np.isfinite(y_true) & np.isfinite(y_pred)
    yt = y_true[valid]
    yp = y_pred[valid]
    if len(yt) == 0:
        return {
            "n_samples": 0.0,
            "mae_mm": float("nan"),
            "rmse_mm": float("nan"),
            "skill_score_mae": float("nan"),
            "skill_score_rmse": float("nan"),
            "pearson_r": float("nan"),
            "wet_extreme_hit_rate": float("nan"),
        }

    mae = float(np.mean(np.abs(yt - yp)))
    rmse = float(np.sqrt(np.mean((yt - yp) ** 2)))
    ref_mae = clim_mae_ref if clim_mae_ref is not None else float(np.mean(np.abs(yt)))
    ref_rmse = clim_rmse_ref if clim_rmse_ref is not None else float(np.sqrt(np.mean(yt**2)))

    ss_mae = 1.0 - (mae / ref_mae) if ref_mae > 1e-6 else 0.0
    ss_rmse = 1.0 - (rmse / ref_rmse) if ref_rmse > 1e-6 else 0.0
    corr = float(np.corrcoef(yt, yp)[0, 1]) if np.std(yt) > 1e-6 and np.std(yp) > 1e-6 else 0.0

    hit_rate = float("nan")
    if clim_std is not None:
        sd = clim_std[valid]
        wet_obs = yt > sd
        if wet_obs.any():
            hit_rate = float(np.mean(yp[wet_obs] > 0.0))

    return {
        "n_samples": float(len(yt)),
        "mae_mm": round(mae, 2),
        "rmse_mm": round(rmse, 2),
        "skill_score_mae": round(ss_mae, 4),
        "skill_score_rmse": round(ss_rmse, 4),
        "pearson_r": round(corr, 4),
        "wet_extreme_hit_rate": round(hit_rate, 4) if np.isfinite(hit_rate) else float("nan"),
    }


def _collect_tft_predictions_frame(
    seq_data: dict[str, np.ndarray],
    tft_preds_mm: np.ndarray,
    tft_model: TemporalFusionForecaster,
    horizons: tuple[int, ...] = FORECAST_HORIZONS,
) -> pd.DataFrame:
    """Flatten TFT-LSTM ``[N, H]`` prediction array into tidy DataFrame for exact join."""
    rows: list[dict[str, Any]] = []
    n_seq = len(seq_data["origin_dates"])
    for i in range(n_seq):
        sid = str(seq_data["station_ids"][i])
        orig = str(seq_data["origin_dates"][i])
        for hi, h in enumerate(horizons):
            q_low, q_high = tft_model.interval_quantiles.get(h, (-60.0, 60.0))
            pred = float(tft_preds_mm[i, hi])
            rows.append(
                {
                    "station_id": sid,
                    "origin_date": orig,
                    "horizon": int(h),
                    "pred_tft_mm": pred,
                    "tft_lower_mm": pred + q_low,
                    "tft_upper_mm": pred + q_high,
                }
            )
    out = pd.DataFrame(rows)
    out["origin_date"] = pd.to_datetime(out["origin_date"])
    return out


def _summarize_metrics(backtest_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate MAE, RMSE, Skill Score vs Climatology across events, horizons, and regions."""
    model_cols = {
        "Climatología": "pred_clim_mm",
        "Persistencia": "pred_pers_mm",
        "Gradient Boosting": "pred_gb_mm",
        "TFT-LSTM (PyTorch)": "pred_tft_mm",
        "Ensemble (GB + TFT)": "pred_ens_mm",
    }

    records: list[dict[str, Any]] = []

    def _eval_slice(group_type: str, group_value: str, sub: pd.DataFrame) -> None:
        if sub.empty:
            return
        yt = sub["y_anom_mm"].to_numpy(dtype=float)
        sd = sub["y_clim_std_mm"].to_numpy(dtype=float)
        clim_ref = compute_metrics(yt, np.zeros_like(yt), clim_std=sd)
        for model_name, col in model_cols.items():
            yp = sub[col].to_numpy(dtype=float)
            m = compute_metrics(
                yt,
                yp,
                clim_mae_ref=clim_ref["mae_mm"],
                clim_rmse_ref=clim_ref["rmse_mm"],
                clim_std=sd,
            )
            records.append(
                {
                    "slice_type": group_type,
                    "slice_value": group_value,
                    "model": model_name,
                    "n_samples": int(m["n_samples"]),
                    "mae_mm": m["mae_mm"],
                    "rmse_mm": m["rmse_mm"],
                    "skill_score_mae": m["skill_score_mae"],
                    "skill_score_rmse": m["skill_score_rmse"],
                    "pearson_r": m["pearson_r"],
                    "wet_extreme_hit_rate": m["wet_extreme_hit_rate"],
                }
            )

    _eval_slice("overall", "Todos los eventos El Niño", backtest_df)
    for ev_name, grp in backtest_df.groupby("event_name"):
        _eval_slice("event", str(ev_name), grp)
    for h_val, grp in backtest_df.groupby("horizon"):
        _eval_slice("horizon", f"h={int(h_val)}", grp)
    for reg, grp in backtest_df.groupby("region"):
        _eval_slice("region", str(reg), grp)
    for ev_name, grp in backtest_df[backtest_df["region"] == "Costa"].groupby("event_name"):
        _eval_slice("costa_event", f"Costa {ev_name}", grp)
    _eval_slice(
        "costa_overall", "Costa (todos los eventos)", backtest_df[backtest_df["region"] == "Costa"]
    )

    return pd.DataFrame(records)


def train_and_evaluate_all(
    paths: ProjectPaths = DEFAULT_PATHS,
    max_epochs: int = 60,
    device: str = "auto",
) -> dict[str, Any]:
    """Train baselines, Gradient Boosting, and PyTorch TFT-LSTM; validate on 3 El Niños.

    Leaves El Niño 1997-98, 2015-16, and 2023-24 completely out of climatology fitting,
    feature scaling, hyperparameter tuning, early stopping, and training.

    Args:
        paths: Project filesystem paths container.
        max_epochs: Maximum training epochs for TFT-LSTM.
        device: PyTorch device (``auto``, ``cpu``, or ``cuda``).

    Returns:
        Summary dictionary with metrics, device used, and paths written.
    """
    paths.ensure_dirs()
    prov_df = pd.read_parquet(paths.precip_provincial_parquet)
    enso_df = pd.read_parquet(paths.enso_parquet)

    climatology = fit_climatology(prov_df)
    climatology.to_parquet(paths.climatology_parquet, index=False)

    static_meta = compute_province_static_meta(
        provinces_geojson=paths.provinces_geojson,
        exposure_parquet=paths.canton_exposure_parquet,
    )
    panel = build_base_panel(prov_df, enso_df, climatology, static_meta)

    horizon_frames: dict[int, tuple[pd.DataFrame, list[str]]] = {
        h: build_horizon_dataset(panel, h, climatology) for h in FORECAST_HORIZONS
    }

    # 1) Fit Gradient Boosting (direct h=1..6)
    logger.info("Training multi-horizon GradientBoostingForecaster...")
    gb_model = GradientBoostingForecaster(horizons=FORECAST_HORIZONS)
    gb_model.fit(horizon_frames, compute_importance=True)
    gb_path = paths.models / "gb_forecaster.joblib"
    gb_model.save(gb_path)

    # 2) Fit PyTorch Temporal Fusion LSTM
    logger.info(
        "Building causal sequences & training TemporalFusionForecaster (device=%s)...", device
    )
    seq_data = build_sequence_samples(panel, seq_len=12, horizons=FORECAST_HORIZONS)
    tft_model = TemporalFusionForecaster(
        num_provinces=len(ECUADOR_PROVINCES),
        horizons=FORECAST_HORIZONS,
        max_epochs=max_epochs,
        device=device,
    )
    tft_model.fit(seq_data)
    tft_path = paths.models / "tft_lstm_forecaster.pt"
    tft_model.save(tft_path)

    tft_preds_mm = tft_model.predict_mm(seq_data)
    tft_df = _collect_tft_predictions_frame(seq_data, tft_preds_mm, tft_model, FORECAST_HORIZONS)

    clim_baseline = ClimatologyBaseline()
    pers_baseline = PersistenceBaseline()

    # 3) Collect backtest predictions on held-out El Niño test events + latest operational forecast
    backtest_parts: list[pd.DataFrame] = []
    op_parts: list[pd.DataFrame] = []

    for h in FORECAST_HORIZONS:
        df_h, _ = horizon_frames[h]
        # Event backtest rows: target_date inside 1997-98, 2015-16, or 2023-24
        test_df = df_h.loc[df_h["is_test_target"] & df_h["y_anom_mm"].notna()].copy()
        test_df = test_df.merge(
            tft_df[tft_df["horizon"] == h],
            on=["station_id", "origin_date", "horizon"],
            how="inner",
        )
        gb_p, gb_lo, gb_hi = gb_model.predict(test_df, h)
        test_df["pred_clim_mm"] = clim_baseline.predict(test_df)
        test_df["pred_pers_mm"] = pers_baseline.predict(test_df)
        test_df["pred_gb_mm"] = gb_p
        test_df["gb_lower_mm"] = gb_lo
        test_df["gb_upper_mm"] = gb_hi
        test_df["pred_ens_mm"] = 0.5 * (test_df["pred_gb_mm"] + test_df["pred_tft_mm"])
        test_df["event_name"] = test_df["target_split"].map(
            lambda s: str(s).replace("test_", "").replace("_", "-")
        )
        test_df["target_date"] = pd.to_datetime(test_df["target_date_filled"])
        backtest_parts.append(
            test_df[
                [
                    "station_id",
                    "provincia",
                    "region",
                    "origin_date",
                    "target_date",
                    "horizon",
                    "event_name",
                    "y_precip_mm",
                    "y_clim_mean_mm",
                    "y_clim_std_mm",
                    "y_anom_mm",
                    "pred_clim_mm",
                    "pred_pers_mm",
                    "pred_gb_mm",
                    "gb_lower_mm",
                    "gb_upper_mm",
                    "pred_tft_mm",
                    "tft_lower_mm",
                    "tft_upper_mm",
                    "pred_ens_mm",
                    "oni",
                    "roni",
                    "nino12_anom",
                ]
            ]
        )

        # Operational forecast from the latest complete observed month per province
        latest_origin = df_h["origin_date"].max()
        op_df = df_h.loc[df_h["origin_date"] == latest_origin].copy()
        op_df = op_df.merge(
            tft_df[tft_df["horizon"] == h],
            on=["station_id", "origin_date", "horizon"],
            how="inner",
        )
        gb_op, gb_op_lo, gb_op_hi = gb_model.predict(op_df, h)
        op_df["pred_clim_mm"] = clim_baseline.predict(op_df)
        op_df["pred_pers_mm"] = pers_baseline.predict(op_df)
        op_df["pred_gb_mm"] = gb_op
        op_df["gb_lower_mm"] = gb_op_lo
        op_df["gb_upper_mm"] = gb_op_hi
        op_df["pred_ens_mm"] = 0.5 * (op_df["pred_gb_mm"] + op_df["pred_tft_mm"])
        op_df["ens_lower_mm"] = 0.5 * (op_df["gb_lower_mm"] + op_df["tft_lower_mm"])
        op_df["ens_upper_mm"] = 0.5 * (op_df["gb_upper_mm"] + op_df["tft_upper_mm"])
        op_df["target_date"] = pd.to_datetime(op_df["target_date_filled"])
        op_parts.append(
            op_df[
                [
                    "station_id",
                    "provincia",
                    "region",
                    "origin_date",
                    "target_date",
                    "horizon",
                    "y_clim_mean_mm",
                    "y_clim_std_mm",
                    "pred_clim_mm",
                    "pred_pers_mm",
                    "pred_gb_mm",
                    "gb_lower_mm",
                    "gb_upper_mm",
                    "pred_tft_mm",
                    "tft_lower_mm",
                    "tft_upper_mm",
                    "pred_ens_mm",
                    "ens_lower_mm",
                    "ens_upper_mm",
                    "oni",
                    "roni",
                    "nino12_anom",
                ]
            ]
        )

    backtest_df = pd.concat(backtest_parts, ignore_index=True).sort_values(
        ["event_name", "station_id", "target_date", "horizon"]
    )
    op_forecasts_df = pd.concat(op_parts, ignore_index=True).sort_values(["station_id", "horizon"])

    backtest_df.to_parquet(paths.backtest_predictions_parquet, index=False)
    op_forecasts_df.to_parquet(paths.operational_forecasts_parquet, index=False)

    metrics_df = _summarize_metrics(backtest_df)
    metrics_df.to_parquet(paths.reports / "event_validation_metrics.parquet", index=False)
    metrics_df.to_csv(paths.reports / "event_validation_metrics.csv", index=False)

    summary_payload: dict[str, Any] = {
        "device_used": str(tft_model.device),
        "test_events": list(TEST_EVENT_WINDOWS.keys()),
        "horizons": list(FORECAST_HORIZONS),
        "train_sequences": int(seq_data["train_mask"].any(axis=1).sum()),
        "val_sequences": int(seq_data["val_mask"].any(axis=1).sum()),
        "latest_origin_date": op_forecasts_df["origin_date"].max().strftime("%Y-%m-%d"),
        "tft_history": tft_model.history,
        "gb_top_features_h1": gb_model.feature_importances.get(1, {}),
        "gb_top_features_h3": gb_model.feature_importances.get(3, {}),
        "overall_metrics": metrics_df[metrics_df["slice_type"] == "overall"].to_dict(
            orient="records"
        ),
        "costa_metrics": metrics_df[metrics_df["slice_type"] == "costa_overall"].to_dict(
            orient="records"
        ),
    }
    (paths.reports / "event_validation_metrics.json").write_text(
        json.dumps(summary_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    logger.info(
        "Event validation complete -> %s (operational origin=%s)",
        paths.reports / "event_validation_metrics.csv",
        summary_payload["latest_origin_date"],
    )
    return summary_payload
