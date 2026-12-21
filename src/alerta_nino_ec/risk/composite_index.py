"""Composite cantonal El Niño risk index: rainfall hazard + lowland + population exposure."""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from alerta_nino_ec.config import (
    DEFAULT_PATHS,
    OPERATIONAL_START_DATE,
    RISK_COLORS,
    RISK_TIERS,
    ProjectPaths,
)
from alerta_nino_ec.features.engineering import is_test_event_mask

logger = logging.getLogger(__name__)

MODEL_COL_MAP: dict[str, str] = {
    "Ensemble (GB + TFT)": "pred_ens_mm",
    "Gradient Boosting": "pred_gb_mm",
    "TFT-LSTM (PyTorch)": "pred_tft_mm",
    "Persistencia": "pred_pers_mm",
    "Climatología": "pred_clim_mm",
}


def classify_risk_tier(score: float) -> str:
    """Map composite risk index ``[0, 100]`` to 4-tier SNGR-aligned semaphore label."""
    val = float(np.clip(score, 0.0, 100.0))
    for upper, label, _ in RISK_TIERS:
        if val < upper:
            return label
    return "Rojo"


def compute_hazard_score(anom_mm: pd.Series, clim_std_mm: pd.Series) -> pd.Series:
    """Convert forecasted positive rainfall anomaly to hazard score ``[0, 100]``.

    Combines standardized positive excess rainfall (``z = anom / std``) and
    absolute surplus (mm/month) so both arid coastal provinces (Santa Elena,
    Manabí) and wet basins (Los Ríos, Guayas, Esmeraldas) reflect real flood danger.
    """
    anom_pos = anom_mm.fillna(0.0).clip(lower=0.0)
    z_pos = (anom_pos / clim_std_mm.clip(lower=5.0)).clip(lower=0.0)
    z_component = 100.0 * (1.0 - np.exp(-z_pos / 1.45))
    mm_component = 100.0 * (1.0 - np.exp(-anom_pos / 140.0))
    return (0.60 * z_component + 0.40 * mm_component).clip(0.0, 100.0)


def compute_canton_sensitivity(
    canton_monthly: pd.DataFrame,
    prov_monthly: pd.DataFrame,
    enso_df: pd.DataFrame,
) -> pd.DataFrame:
    """Estimate leak-free canton-to-province rainfall sensitivity during historical warm phases.

    Excludes all 3 held-out El Niño test events and operational dates.
    """
    c_df = canton_monthly[["station_id", "prov_pcode", "date", "month", "precip_mm"]].copy()
    c_df["date"] = pd.to_datetime(c_df["date"])
    p_df = prov_monthly[["station_id", "date", "month", "precip_mm"]].rename(
        columns={"station_id": "prov_pcode", "precip_mm": "prov_precip_mm"}
    )
    p_df["date"] = pd.to_datetime(p_df["date"])
    e_df = enso_df[["date", "oni"]].copy()
    e_df["date"] = pd.to_datetime(e_df["date"])

    exclude = is_test_event_mask(c_df["date"]) | (
        c_df["date"] >= pd.Timestamp(OPERATIONAL_START_DATE)
    )
    c_ref = c_df.loc[~exclude].copy()

    merged = c_ref.merge(p_df, on=["prov_pcode", "date", "month"], how="inner").merge(
        e_df, on="date", how="left"
    )
    # Ratio of canton mean monthly rainfall to province mean monthly rainfall during warm/wet months
    warm = merged[merged["oni"].fillna(0.0) >= 0.4]
    if len(warm) < 100:
        warm = merged

    agg = warm.groupby(["station_id", "prov_pcode"], as_index=False).agg(
        canton_warm_mean=("precip_mm", "mean"),
        prov_warm_mean=("prov_precip_mm", "mean"),
    )
    agg["canton_wet_ratio"] = (
        agg["canton_warm_mean"] / agg["prov_warm_mean"].clip(lower=10.0)
    ).clip(0.55, 1.65)
    return agg[["station_id", "canton_wet_ratio"]].rename(columns={"station_id": "pcode"})


def _build_risk_rows(
    exposure_df: pd.DataFrame,
    prov_forecasts: pd.DataFrame,
    model_name: str,
    pred_col: str,
    period_key: str,
    target_label: str,
    mode: str,
) -> pd.DataFrame:
    """Join provincial forecasts to cantonal exposure and compute composite risk index."""
    df = exposure_df.merge(
        prov_forecasts,
        left_on="prov_pcode",
        right_on="station_id",
        how="left",
        suffixes=("", "_prov"),
    )
    ratio = df["canton_wet_ratio"].fillna(1.0)
    df["model"] = model_name
    df["period_key"] = period_key
    df["target_label"] = target_label
    df["mode"] = mode
    df["prov_anom_mm"] = df[pred_col].fillna(0.0)
    df["forecast_anom_mm"] = (df["prov_anom_mm"] * ratio).round(1)
    df["clim_mean_mm"] = (df["y_clim_mean_mm"].fillna(100.0) * ratio).round(1)
    df["clim_std_mm"] = (df["y_clim_std_mm"].fillna(50.0) * ratio).clip(lower=5.0).round(1)
    df["forecast_precip_mm"] = (
        (df["clim_mean_mm"] + df["forecast_anom_mm"]).clip(lower=0.0).round(1)
    )
    df["forecast_anom_pct"] = (
        100.0 * df["forecast_anom_mm"] / df["clim_mean_mm"].clip(lower=10.0)
    ).round(1)
    df["forecast_zscore"] = (df["forecast_anom_mm"] / df["clim_std_mm"]).round(2)

    df["hazard_score"] = compute_hazard_score(df["forecast_anom_mm"], df["clim_std_mm"]).round(2)
    df["lowland_score"] = df["lowland_score"].fillna(20.0).clip(0.0, 100.0).round(2)
    df["density_score"] = df["density_score"].fillna(20.0).clip(0.0, 100.0).round(2)
    df["exposure_score"] = (0.55 * df["lowland_score"] + 0.45 * df["density_score"]).round(2)

    # Composite: combines pure extreme-rainfall hazard with hazard×exposure amplification
    df["risk_index"] = (
        (0.55 * df["hazard_score"] + 0.45 * np.sqrt(df["hazard_score"] * df["exposure_score"]))
        .clip(0.0, 100.0)
        .round(2)
    )
    df["alert_level"] = df["risk_index"].apply(classify_risk_tier)
    df["alert_color"] = df["alert_level"].map(RISK_COLORS)

    keep_cols = [
        "pcode",
        "canton",
        "prov_pcode",
        "provincia",
        "region",
        "is_znd",
        "area_km2",
        "centroid_lat",
        "centroid_lon",
        "population_2022",
        "pop_density_hab_km2",
        "elevation_mean_m",
        "lowland_fraction_lt300m",
        "canton_wet_ratio",
        "model",
        "mode",
        "period_key",
        "target_label",
        "oni",
        "roni",
        "nino12_anom",
        "clim_mean_mm",
        "clim_std_mm",
        "prov_anom_mm",
        "forecast_anom_mm",
        "forecast_precip_mm",
        "forecast_anom_pct",
        "forecast_zscore",
        "hazard_score",
        "lowland_score",
        "density_score",
        "exposure_score",
        "risk_index",
        "alert_level",
        "alert_color",
    ]
    return df[keep_cols]


def compute_and_save_cantonal_risk(
    paths: ProjectPaths = DEFAULT_PATHS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute operational (h=1..6 + peak) and historical event replay cantonal risk tables."""
    exposure_df = pd.read_parquet(paths.canton_exposure_parquet)
    canton_monthly = pd.read_parquet(paths.precip_cantonal_parquet)
    prov_monthly = pd.read_parquet(paths.precip_provincial_parquet)
    enso_df = pd.read_parquet(paths.enso_parquet)
    op_fc = pd.read_parquet(paths.operational_forecasts_parquet)
    bt_fc = pd.read_parquet(paths.backtest_predictions_parquet)

    sens = compute_canton_sensitivity(canton_monthly, prov_monthly, enso_df)
    exposure_df = exposure_df.merge(sens, on="pcode", how="left")
    exposure_df["canton_wet_ratio"] = exposure_df["canton_wet_ratio"].fillna(1.0)

    op_parts: list[pd.DataFrame] = []
    for model_name, pred_col in MODEL_COL_MAP.items():
        # Individual horizons h=1..6
        for h in sorted(op_fc["horizon"].unique()):
            sub = op_fc[op_fc["horizon"] == h].copy()
            tgt_lbl = pd.to_datetime(sub["target_date"]).iloc[0].strftime("%Y-%m")
            op_parts.append(
                _build_risk_rows(
                    exposure_df,
                    sub,
                    model_name,
                    pred_col,
                    f"h={int(h)}",
                    tgt_lbl,
                    mode="operational",
                )
            )
        # Peak anomaly across 1-3 months and 1-6 months per province
        for key, max_h, label in (
            ("peak_1_3m", 3, "Pico 1–3m"),
            ("peak_1_6m", 6, "Pico 1–6m"),
        ):
            sub_win = op_fc[op_fc["horizon"] <= max_h].copy()
            idx_max = sub_win.groupby("station_id")[pred_col].idxmax()
            peak_rows = sub_win.loc[idx_max].copy()
            op_parts.append(
                _build_risk_rows(
                    exposure_df,
                    peak_rows,
                    model_name,
                    pred_col,
                    key,
                    label,
                    mode="operational",
                )
            )

    op_risk_df = pd.concat(op_parts, ignore_index=True)
    op_risk_df.to_parquet(paths.canton_risk_parquet, index=False)

    # Historical event replay using peak observed & predicted anomaly per province (h=1 lead)
    ev_parts: list[pd.DataFrame] = []
    bt_h1 = bt_fc[bt_fc["horizon"] == 1].copy()
    for ev_name, ev_grp in bt_h1.groupby("event_name"):
        for model_name, pred_col in (
            ("Observado (CHIRPS v2)", "y_anom_mm"),
            ("Ensemble (GB + TFT)", "pred_ens_mm"),
            ("Gradient Boosting", "pred_gb_mm"),
            ("TFT-LSTM (PyTorch)", "pred_tft_mm"),
        ):
            idx_max = ev_grp.groupby("station_id")[pred_col].idxmax()
            peak_ev = ev_grp.loc[idx_max].copy()
            ev_parts.append(
                _build_risk_rows(
                    exposure_df,
                    peak_ev,
                    model_name,
                    pred_col,
                    str(ev_name),
                    f"Pico El Niño {ev_name}",
                    mode="event_replay",
                )
            )

    ev_risk_df = pd.concat(ev_parts, ignore_index=True)
    ev_risk_df.to_parquet(paths.canton_risk_events_parquet, index=False)

    logger.info(
        "Saved cantonal risk tables: operational=%d rows, events=%d rows",
        len(op_risk_df),
        len(ev_risk_df),
    )
    return op_risk_df, ev_risk_df
