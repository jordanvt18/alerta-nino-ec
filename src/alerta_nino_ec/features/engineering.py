"""Leak-free climatology, anomaly computation, ENSO lag features, and event splits."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from alerta_nino_ec.config import (
    DEFAULT_PATHS,
    ECUADOR_PROVINCES,
    FORECAST_HORIZONS,
    OPERATIONAL_START_DATE,
    TEST_EVENT_WINDOWS,
    VALIDATION_WINDOWS,
    ProjectPaths,
)

logger = logging.getLogger(__name__)

ENSO_BASE_COLS: tuple[str, ...] = (
    "oni",
    "roni",
    "nino12_anom",
    "nino34_anom",
    "nino3_anom",
    "nino4_anom",
)

REGION_CODE_MAP: dict[str, int] = {
    "Costa": 0,
    "Sierra": 1,
    "Amazonía": 2,
    "Insular": 3,
}

# Ordered sequence feature columns consumed by the PyTorch Temporal Fusion LSTM
SEQUENCE_FEATURE_COLS: tuple[str, ...] = (
    "precip_anom_mm",
    "precip_anom_z",
    "oni",
    "roni",
    "nino12_anom",
    "nino34_anom",
    "nino12_minus_34",
    "nino12_pos",
    "oni_pos",
    "nino12_anom_diff1",
    "oni_diff1",
    "sin_m1",
    "cos_m1",
    "sin_m2",
    "cos_m2",
)


def assign_split(date_series: pd.Series) -> pd.Series:
    """Assign each timestamp to train, val, operational, or held-out El Niño test event.

    Args:
        date_series: Series of monthly timestamps.

    Returns:
        Series of string labels: ``test_1997_98``, ``test_2015_16``, ``test_2023_24``,
        ``val``, ``operational``, or ``train``.
    """
    dates = pd.to_datetime(date_series)
    splits = pd.Series("train", index=date_series.index, dtype="object")

    for start_s, end_s in VALIDATION_WINDOWS:
        mask = (dates >= pd.Timestamp(start_s)) & (dates <= pd.Timestamp(end_s))
        splits.loc[mask] = "val"

    for event_name, (start_s, end_s) in TEST_EVENT_WINDOWS.items():
        mask = (dates >= pd.Timestamp(start_s)) & (dates <= pd.Timestamp(end_s))
        label = "test_" + event_name.replace("-", "_")
        splits.loc[mask] = label

    op_mask = dates >= pd.Timestamp(OPERATIONAL_START_DATE)
    splits.loc[op_mask] = "operational"
    return splits


def is_test_event_mask(date_series: pd.Series) -> pd.Series:
    """Return True for dates falling inside any held-out El Niño test event window."""
    dates = pd.to_datetime(date_series)
    mask = pd.Series(False, index=date_series.index)
    for start_s, end_s in TEST_EVENT_WINDOWS.values():
        mask = mask | ((dates >= pd.Timestamp(start_s)) & (dates <= pd.Timestamp(end_s)))
    return mask


def fit_climatology(prov_monthly: pd.DataFrame) -> pd.DataFrame:
    """Fit leak-free monthly precipitation climatology per province.

    Strictly excludes the 3 held-out El Niño test events (1997-98, 2015-16, 2023-24)
    and operational dates (``>= 2025-01-01``).

    Args:
        prov_monthly: Provincial monthly precipitation table with ``station_id``,
            ``date``, ``month``, and ``precip_mm``.

    Returns:
        DataFrame with ``station_id``, ``month``, ``clim_mean_mm``, ``clim_std_mm``.
    """
    df = prov_monthly.copy()
    df["date"] = pd.to_datetime(df["date"])
    exclude = is_test_event_mask(df["date"]) | (df["date"] >= pd.Timestamp(OPERATIONAL_START_DATE))
    ref = df.loc[~exclude].copy()
    if ref.empty:
        raise ValueError("Climatology reference subset is empty after excluding test windows.")
    clim = ref.groupby(["station_id", "month"], as_index=False).agg(
        clim_mean_mm=("precip_mm", "mean"),
        clim_std_mm=("precip_mm", "std"),
        clim_n_years=("precip_mm", "count"),
    )
    clim["clim_std_mm"] = clim["clim_std_mm"].fillna(1.0).clip(lower=1.0)
    return clim


def compute_province_static_meta(
    provinces_geojson: Path | None = None,
    exposure_parquet: Path | None = None,
) -> pd.DataFrame:
    """Build static provincial attributes (region code, lat/lon, mean elevation)."""
    rows: list[dict[str, object]] = []
    for pcode, (name, region) in ECUADOR_PROVINCES.items():
        rows.append(
            {
                "station_id": pcode,
                "provincia": name,
                "region": region,
                "region_code": REGION_CODE_MAP.get(region, 0),
                "is_coastal": int(region == "Costa"),
                "is_insular": int(region == "Insular"),
                "lat": -1.5,
                "lon": -78.5,
                "elevation_mean_m": 500.0,
            }
        )
    meta = pd.DataFrame(rows)

    if provinces_geojson is not None and provinces_geojson.exists():
        import geopandas as gpd

        gdf = gpd.read_file(provinces_geojson)
        if {"pcode", "centroid_lat", "centroid_lon"}.issubset(gdf.columns):
            coords = gdf[["pcode", "centroid_lat", "centroid_lon"]].rename(
                columns={"pcode": "station_id", "centroid_lat": "lat_g", "centroid_lon": "lon_g"}
            )
            meta = meta.merge(coords, on="station_id", how="left")
            meta["lat"] = meta["lat_g"].fillna(meta["lat"])
            meta["lon"] = meta["lon_g"].fillna(meta["lon"])
            meta = meta.drop(columns=["lat_g", "lon_g"])

    if exposure_parquet is not None and exposure_parquet.exists():
        exp = pd.read_parquet(exposure_parquet)
        if {"prov_pcode", "elevation_mean_m"}.issubset(exp.columns):
            prov_el = (
                exp.groupby("prov_pcode", as_index=False)["elevation_mean_m"]
                .mean()
                .rename(columns={"prov_pcode": "station_id", "elevation_mean_m": "elev_g"})
            )
            meta = meta.merge(prov_el, on="station_id", how="left")
            meta["elevation_mean_m"] = meta["elev_g"].fillna(meta["elevation_mean_m"])
            meta = meta.drop(columns=["elev_g"])

    meta["prov_idx"] = np.arange(len(meta), dtype=int)
    return meta


def build_base_panel(
    prov_monthly: pd.DataFrame,
    enso_df: pd.DataFrame,
    climatology: pd.DataFrame,
    static_meta: pd.DataFrame,
) -> pd.DataFrame:
    """Create aligned monthly province × ENSO panel with leak-free lags & cyclical features.

    All lag/rolling features at row ``t`` strictly use information from ``<= t``.
    """
    precip = prov_monthly.copy()
    precip["date"] = pd.to_datetime(precip["date"])
    precip["month"] = precip["date"].dt.month.astype(int)
    precip["year"] = precip["date"].dt.year.astype(int)

    enso = enso_df.copy()
    enso["date"] = pd.to_datetime(enso["date"])
    available_enso = [c for c in ENSO_BASE_COLS if c in enso.columns]
    enso = enso[["date", *available_enso]].sort_values("date").drop_duplicates("date")
    # Forward-fill occasional 1-month publication lag in ONI/RONI strictly causally
    enso[available_enso] = enso[available_enso].ffill()

    panel = (
        precip[["station_id", "date", "year", "month", "precip_mm", "version"]]
        .merge(
            climatology[["station_id", "month", "clim_mean_mm", "clim_std_mm"]],
            on=["station_id", "month"],
            how="left",
        )
        .merge(enso, on="date", how="left")
        .merge(static_meta, on="station_id", how="left")
        .sort_values(["station_id", "date"])
        .reset_index(drop=True)
    )

    panel["precip_anom_mm"] = panel["precip_mm"] - panel["clim_mean_mm"]
    panel["precip_anom_z"] = panel["precip_anom_mm"] / panel["clim_std_mm"].clip(lower=1.0)
    panel["split"] = assign_split(panel["date"])

    # Fill any missing ENSO column gently with 0 only at very start if needed
    for col in ENSO_BASE_COLS:
        if col not in panel.columns:
            panel[col] = 0.0
        else:
            panel[col] = panel[col].fillna(0.0)

    # Physical asymmetric & gradient terms
    panel["nino12_minus_34"] = panel["nino12_anom"] - panel["nino34_anom"]
    panel["nino12_pos"] = panel["nino12_anom"].clip(lower=0.0)
    panel["oni_pos"] = panel["oni"].clip(lower=0.0)
    panel["sin_m1"] = np.sin(2.0 * np.pi * panel["month"] / 12.0)
    panel["cos_m1"] = np.cos(2.0 * np.pi * panel["month"] / 12.0)
    panel["sin_m2"] = np.sin(4.0 * np.pi * panel["month"] / 12.0)
    panel["cos_m2"] = np.cos(4.0 * np.pi * panel["month"] / 12.0)

    grp = panel.groupby("station_id", sort=False)
    for col in ("oni", "roni", "nino12_anom", "nino34_anom"):
        panel[f"{col}_diff1"] = grp[col].diff(1).fillna(0.0)
        panel[f"{col}_diff3"] = grp[col].diff(3).fillna(0.0)
        for lag in range(1, 7):
            panel[f"{col}_lag{lag}"] = grp[col].shift(lag)

    for lag in range(1, 4):
        panel[f"precip_anom_lag{lag}"] = grp["precip_anom_mm"].shift(lag)
        panel[f"precip_z_lag{lag}"] = grp["precip_anom_z"].shift(lag)

    panel["precip_anom_roll3"] = grp["precip_anom_mm"].transform(
        lambda s: s.rolling(3, min_periods=1).mean()
    )
    panel["precip_anom_roll6"] = grp["precip_anom_mm"].transform(
        lambda s: s.rolling(6, min_periods=1).mean()
    )
    panel["nino12_roll3"] = grp["nino12_anom"].transform(
        lambda s: s.rolling(3, min_periods=1).mean()
    )
    panel["oni_roll3"] = grp["oni"].transform(lambda s: s.rolling(3, min_periods=1).mean())
    panel["nino12_coastal_x"] = panel["nino12_anom"] * panel["is_coastal"].fillna(0)
    panel["oni_coastal_x"] = panel["oni"] * panel["is_coastal"].fillna(0)
    return panel


def build_horizon_dataset(
    panel: pd.DataFrame,
    horizon: int,
    climatology: pd.DataFrame,
) -> tuple[pd.DataFrame, list[str]]:
    """Build supervised ``(origin_t -> target_{t+h})`` dataset for one forecast horizon.

    Strictly prevents leakage:
    - Origin features come exclusively from row ``t``.
    - Target anomaly ``y_anom_mm`` comes from ``t + horizon``.
    - Sample ``sample_split`` marks a row as test if ``target_date`` falls in a test event,
      and marks rows whose ``origin_date`` OR ``target_date`` falls in any test event as
      ``is_excluded_from_train = True``.
    """
    if horizon < 1 or horizon > 12:
        raise ValueError(f"Unsupported horizon {horizon}")

    df = panel.sort_values(["station_id", "date"]).copy()
    grp = df.groupby("station_id", sort=False)

    df["origin_date"] = df["date"]
    df["target_date"] = grp["date"].shift(-horizon)
    df["y_precip_mm"] = grp["precip_mm"].shift(-horizon)
    df["y_anom_mm"] = grp["precip_anom_mm"].shift(-horizon)
    df["y_anom_z"] = grp["precip_anom_z"].shift(-horizon)
    df["y_clim_mean_mm"] = grp["clim_mean_mm"].shift(-horizon)
    df["y_clim_std_mm"] = grp["clim_std_mm"].shift(-horizon)
    df["horizon"] = int(horizon)

    # For future operational rows where target_date is NaT, compute exact target calendar month
    computed_target_date = df["origin_date"] + pd.DateOffset(months=horizon)
    df["target_date_filled"] = df["target_date"].fillna(computed_target_date)
    df["target_month"] = df["target_date_filled"].dt.month.astype(int)

    # Lookup target-month climatology even for operational future horizons
    clim_tgt = climatology[["station_id", "month", "clim_mean_mm", "clim_std_mm"]].rename(
        columns={
            "month": "target_month",
            "clim_mean_mm": "tgt_clim_mean_lookup",
            "clim_std_mm": "tgt_clim_std_lookup",
        }
    )
    df = df.merge(clim_tgt, on=["station_id", "target_month"], how="left")
    df["y_clim_mean_mm"] = df["y_clim_mean_mm"].fillna(df["tgt_clim_mean_lookup"])
    df["y_clim_std_mm"] = df["y_clim_std_mm"].fillna(df["tgt_clim_std_lookup"])
    df = df.drop(columns=["tgt_clim_mean_lookup", "tgt_clim_std_lookup"])

    # Target-month cyclical seasonality & ENSO × wet-season interactions
    df["tgt_sin_m1"] = np.sin(2.0 * np.pi * df["target_month"] / 12.0)
    df["tgt_cos_m1"] = np.cos(2.0 * np.pi * df["target_month"] / 12.0)
    df["tgt_sin_m2"] = np.sin(4.0 * np.pi * df["target_month"] / 12.0)
    df["tgt_cos_m2"] = np.cos(4.0 * np.pi * df["target_month"] / 12.0)
    # Ecuador Costa rainy season peaks Jan–Apr (high cos_m1 / sin_m1)
    df["nino12_x_tgt_sin"] = df["nino12_anom"] * df["tgt_sin_m1"]
    df["nino12_x_tgt_cos"] = df["nino12_anom"] * df["tgt_cos_m1"]
    df["oni_x_tgt_sin"] = df["oni"] * df["tgt_sin_m1"]
    df["oni_x_tgt_cos"] = df["oni"] * df["tgt_cos_m1"]
    df["nino12_x_coastal_x_tgt_sin"] = df["nino12_x_tgt_sin"] * df["is_coastal"].fillna(0)
    df["nino12_x_coastal_x_tgt_cos"] = df["nino12_x_tgt_cos"] * df["is_coastal"].fillna(0)
    df["clim_scale_x_nino12"] = df["y_clim_std_mm"] * df["nino12_anom"] * 0.01

    df["origin_split"] = assign_split(df["origin_date"])
    df["target_split"] = assign_split(df["target_date_filled"])
    df["is_test_origin"] = is_test_event_mask(df["origin_date"])
    df["is_test_target"] = is_test_event_mask(df["target_date_filled"])
    df["is_operational_target"] = df["target_date_filled"] >= pd.Timestamp(OPERATIONAL_START_DATE)
    df["is_train_eligible"] = (
        df["y_anom_mm"].notna()
        & (~df["is_test_origin"])
        & (~df["is_test_target"])
        & (~df["is_operational_target"])
        & (df["origin_split"] == "train")
        & (df["target_split"] == "train")
    )
    df["is_val_eligible"] = (
        df["y_anom_mm"].notna()
        & (~df["is_test_origin"])
        & (~df["is_test_target"])
        & (~df["is_operational_target"])
        & (df["target_split"] == "val")
    )

    feature_cols = [
        "oni",
        "roni",
        "nino12_anom",
        "nino34_anom",
        "nino3_anom",
        "nino4_anom",
        "nino12_minus_34",
        "nino12_pos",
        "oni_pos",
        "nino12_roll3",
        "oni_roll3",
        "oni_diff1",
        "oni_diff3",
        "roni_diff1",
        "roni_diff3",
        "nino12_anom_diff1",
        "nino12_anom_diff3",
        "nino34_anom_diff1",
        "nino34_anom_diff3",
        *[
            f"{c}_lag{lag}"
            for c in ("oni", "roni", "nino12_anom", "nino34_anom")
            for lag in range(1, 7)
        ],
        "precip_anom_mm",
        "precip_anom_z",
        "precip_anom_lag1",
        "precip_anom_lag2",
        "precip_anom_lag3",
        "precip_z_lag1",
        "precip_z_lag2",
        "precip_z_lag3",
        "precip_anom_roll3",
        "precip_anom_roll6",
        "sin_m1",
        "cos_m1",
        "sin_m2",
        "cos_m2",
        "tgt_sin_m1",
        "tgt_cos_m1",
        "tgt_sin_m2",
        "tgt_cos_m2",
        "nino12_x_tgt_sin",
        "nino12_x_tgt_cos",
        "oni_x_tgt_sin",
        "oni_x_tgt_cos",
        "nino12_coastal_x",
        "oni_coastal_x",
        "nino12_x_coastal_x_tgt_sin",
        "nino12_x_coastal_x_tgt_cos",
        "clim_scale_x_nino12",
        "region_code",
        "is_coastal",
        "is_insular",
        "lat",
        "lon",
        "elevation_mean_m",
        "y_clim_mean_mm",
        "y_clim_std_mm",
    ]
    return df, feature_cols


def build_sequence_samples(
    panel: pd.DataFrame,
    seq_len: int = 12,
    horizons: tuple[int, ...] = FORECAST_HORIZONS,
) -> dict[str, np.ndarray]:
    """Construct causal sliding-window sequences for PyTorch TFT-LSTM training/eval.

    For each province and origin index ``t >= seq_len - 1``, packs input sequence
    ``[t - seq_len + 1 .. t]`` and target vector ``[t+1 .. t+H]``.
    """
    max_h = max(horizons)
    x_seq_list: list[np.ndarray] = []
    prov_idx_list: list[int] = []
    static_list: list[np.ndarray] = []
    y_list: list[np.ndarray] = []
    y_std_list: list[np.ndarray] = []
    y_mean_list: list[np.ndarray] = []
    valid_mask_list: list[np.ndarray] = []
    train_mask_list: list[np.ndarray] = []
    val_mask_list: list[np.ndarray] = []
    test_labels_list: list[list[str]] = []
    origin_dates_list: list[str] = []
    station_ids_list: list[str] = []
    target_dates_list: list[list[str]] = []
    target_splits_list: list[list[str]] = []

    feat_cols = list(SEQUENCE_FEATURE_COLS)
    # Build (station_id, month) -> (clim_mean_mm, clim_std_mm) lookup for future operational rows
    clim_lookup: dict[tuple[str, int], tuple[float, float]] = {}
    for _, cr in (
        panel[["station_id", "month", "clim_mean_mm", "clim_std_mm"]]
        .dropna()
        .drop_duplicates(["station_id", "month"])
        .iterrows()
    ):
        clim_lookup[(str(cr["station_id"]), int(cr["month"]))] = (
            float(cr["clim_mean_mm"]),
            max(1.0, float(cr["clim_std_mm"])),
        )

    for station_id, grp in panel.sort_values(["station_id", "date"]).groupby(
        "station_id", sort=True
    ):
        grp = grp.reset_index(drop=True)
        n = len(grp)
        if n < seq_len:
            continue

        feats = grp[feat_cols].fillna(0.0).to_numpy(dtype=np.float32)
        anoms = grp["precip_anom_mm"].to_numpy(dtype=np.float32)
        clim_means = grp["clim_mean_mm"].to_numpy(dtype=np.float32)
        clim_stds = grp["clim_std_mm"].clip(lower=1.0).to_numpy(dtype=np.float32)
        dates = pd.to_datetime(grp["date"]).to_numpy()
        splits = grp["split"].to_numpy()
        test_flags = is_test_event_mask(grp["date"]).to_numpy(dtype=bool)
        op_flags = (pd.to_datetime(grp["date"]) >= pd.Timestamp(OPERATIONAL_START_DATE)).to_numpy(
            dtype=bool
        )
        p_idx = int(grp["prov_idx"].iloc[0])
        static_vec = np.array(
            [
                float(grp["is_coastal"].iloc[0]),
                float(grp["is_insular"].iloc[0]),
                float(grp["region_code"].iloc[0]) / 3.0,
                float(grp["lat"].iloc[0]) / 5.0,
                (float(grp["lon"].iloc[0]) + 80.0) / 10.0,
                np.log1p(max(0.0, float(grp["elevation_mean_m"].iloc[0]))) / 8.5,
            ],
            dtype=np.float32,
        )

        for t in range(seq_len - 1, n):
            window = feats[t - seq_len + 1 : t + 1]
            y_vec = np.full(max_h, np.nan, dtype=np.float32)
            ym_vec = np.zeros(max_h, dtype=np.float32)
            ys_vec = np.ones(max_h, dtype=np.float32)
            v_mask = np.zeros(max_h, dtype=bool)
            tr_mask = np.zeros(max_h, dtype=bool)
            va_mask = np.zeros(max_h, dtype=bool)
            t_dates: list[str] = []
            t_splits: list[str] = []
            win_has_test = bool(test_flags[t - seq_len + 1 : t + 1].any())

            for hi, h in enumerate(horizons):
                ti = t + h
                if ti < n:
                    y_vec[hi] = anoms[ti]
                    ym_vec[hi] = clim_means[ti]
                    ys_vec[hi] = clim_stds[ti]
                    v_mask[hi] = not np.isnan(anoms[ti])
                    is_tgt_test = bool(test_flags[ti])
                    is_tgt_op = bool(op_flags[ti])
                    tr_mask[hi] = (
                        v_mask[hi]
                        and not win_has_test
                        and not is_tgt_test
                        and not is_tgt_op
                        and splits[ti] == "train"
                    )
                    va_mask[hi] = (
                        v_mask[hi]
                        and not win_has_test
                        and not is_tgt_test
                        and not is_tgt_op
                        and splits[ti] == "val"
                    )
                    t_dates.append(pd.Timestamp(dates[ti]).strftime("%Y-%m-%d"))
                    t_splits.append(str(splits[ti]))
                else:
                    fut_dt = pd.Timestamp(dates[t]) + pd.DateOffset(months=h)
                    cm, cs = clim_lookup.get((str(station_id), int(fut_dt.month)), (0.0, 1.0))
                    ym_vec[hi] = cm
                    ys_vec[hi] = cs
                    t_dates.append(fut_dt.strftime("%Y-%m-%d"))
                    t_splits.append("operational")

            x_seq_list.append(window)
            prov_idx_list.append(p_idx)
            static_list.append(static_vec)
            y_list.append(y_vec)
            y_mean_list.append(ym_vec)
            y_std_list.append(ys_vec)
            valid_mask_list.append(v_mask)
            train_mask_list.append(tr_mask)
            val_mask_list.append(va_mask)
            test_labels_list.append(t_splits)
            origin_dates_list.append(pd.Timestamp(dates[t]).strftime("%Y-%m-%d"))
            station_ids_list.append(str(station_id))
            target_dates_list.append(t_dates)
            target_splits_list.append(t_splits)

    return {
        "x_seq": np.stack(x_seq_list),
        "prov_idx": np.asarray(prov_idx_list, dtype=np.int64),
        "static": np.stack(static_list),
        "y_anom_mm": np.stack(y_list),
        "y_clim_mean_mm": np.stack(y_mean_list),
        "y_clim_std_mm": np.stack(y_std_list),
        "valid_mask": np.stack(valid_mask_list),
        "train_mask": np.stack(train_mask_list),
        "val_mask": np.stack(val_mask_list),
        "origin_dates": np.asarray(origin_dates_list, dtype=object),
        "station_ids": np.asarray(station_ids_list, dtype=object),
        "target_dates": np.asarray(target_dates_list, dtype=object),
        "target_splits": np.asarray(target_splits_list, dtype=object),
    }


def prepare_and_save_climatology(paths: ProjectPaths = DEFAULT_PATHS) -> pd.DataFrame:
    """Compute and persist leak-free provincial climatology from processed Parquet."""
    prov = pd.read_parquet(paths.precip_provincial_parquet)
    clim = fit_climatology(prov)
    clim.to_parquet(paths.climatology_parquet, index=False)
    return clim
