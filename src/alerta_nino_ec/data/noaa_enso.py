"""Download, parse, version, and merge NOAA CPC ENSO indices (ONI, RONI, Niño 1+2, 3, 4, 3.4)."""

from __future__ import annotations

import logging
from io import StringIO
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from alerta_nino_ec.config import (
    DEFAULT_HTTP_HEADERS,
    DEFAULT_PATHS,
    ENSO_COLD_THRESHOLD,
    ENSO_INTENSITY_THRESHOLDS,
    ENSO_MIN_CONSECUTIVE_SEASONS,
    ENSO_WARM_THRESHOLD,
    NOAA_URLS,
    ProjectPaths,
)
from alerta_nino_ec.data.manifest import update_manifest

logger = logging.getLogger(__name__)

# Official CPC 3-month overlapping season -> center calendar month
SEASON_TO_MONTH: dict[str, int] = {
    "DJF": 1,
    "JFM": 2,
    "FMA": 3,
    "MAM": 4,
    "AMJ": 5,
    "MJJ": 6,
    "JJA": 7,
    "JAS": 8,
    "ASO": 9,
    "SON": 10,
    "OND": 11,
    "NDJ": 12,
}

# Explicit column names because NOAA files repeat the "ANOM" header four times
NINO_MONTHLY_COLUMNS: list[str] = [
    "year",
    "month",
    "nino12",
    "nino12_anom",
    "nino3",
    "nino3_anom",
    "nino4",
    "nino4_anom",
    "nino34",
    "nino34_anom",
]

RELATIVE_MONTHLY_COLUMNS: list[str] = [
    "year",
    "month",
    "r_nino12",
    "r_nino3",
    "r_nino4",
    "r_nino34",
]


def parse_oni_ascii(text: str, value_col: str = "oni", include_total: bool = True) -> pd.DataFrame:
    """Parse NOAA CPC ``oni.ascii.txt`` or ``RONI.ascii.txt`` content.

    Args:
        text: Raw ASCII response body from NOAA CPC.
        value_col: Name for the parsed anomaly column.
        include_total: Whether the source file includes a ``TOTAL`` SST column.

    Returns:
        Tidy DataFrame indexed by monthly center date with columns
        ``date``, ``year``, ``month``, and ``value_col`` (plus ``oni_total`` if present).
    """
    names = (
        ["season", "year", "oni_total", value_col]
        if include_total
        else [
            "season",
            "year",
            value_col,
        ]
    )
    df = pd.read_csv(StringIO(text.strip()), sep=r"\s+", skiprows=1, names=names)
    df["season"] = df["season"].astype(str).str.strip().str.upper()
    df["month"] = df["season"].map(SEASON_TO_MONTH)
    df = df.dropna(subset=["year", "month", value_col]).copy()
    df["year"] = df["year"].astype(int)
    df["month"] = df["month"].astype(int)
    df["date"] = pd.to_datetime(dict(year=df["year"], month=df["month"], day=1))
    cols = ["date", "year", "month", value_col]
    if include_total and "oni_total" in df.columns:
        cols.append("oni_total")
    return df[cols].sort_values("date").drop_duplicates("date").reset_index(drop=True)


def parse_nino_monthly_ascii(text: str) -> pd.DataFrame:
    """Parse NOAA CPC ``sstoi.indices`` or ``ersst5.nino.mth.91-20.ascii``.

    Handles repeated ``ANOM`` headers by assigning explicit column names.

    Args:
        text: Raw ASCII text from NOAA CPC.

    Returns:
        Monthly DataFrame with ``date``, ``year``, ``month``, and Niño 1+2/3/4/3.4 columns.
    """
    df = pd.read_csv(
        StringIO(text.strip()),
        sep=r"\s+",
        skiprows=1,
        names=NINO_MONTHLY_COLUMNS,
    )
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df["month"] = pd.to_numeric(df["month"], errors="coerce")
    df = df.dropna(subset=["year", "month"]).copy()
    df["year"] = df["year"].astype(int)
    df["month"] = df["month"].astype(int)
    for col in NINO_MONTHLY_COLUMNS[2:]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["date"] = pd.to_datetime(dict(year=df["year"], month=df["month"], day=1))
    return (
        df[["date", *NINO_MONTHLY_COLUMNS]]
        .sort_values("date")
        .drop_duplicates("date")
        .reset_index(drop=True)
    )


def parse_relative_monthly_ascii(text: str) -> pd.DataFrame:
    """Parse NOAA CPC ``rel_mthsst9120.txt`` relative monthly SST anomalies.

    Args:
        text: Raw ASCII text from NOAA CPC.

    Returns:
        Monthly DataFrame with ``date``, ``year``, ``month``, and ``r_nino*`` columns.
    """
    df = pd.read_csv(
        StringIO(text.strip()),
        sep=r"\s+",
        skiprows=1,
        names=RELATIVE_MONTHLY_COLUMNS,
    )
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df["month"] = pd.to_numeric(df["month"], errors="coerce")
    df = df.dropna(subset=["year", "month"]).copy()
    df["year"] = df["year"].astype(int)
    df["month"] = df["month"].astype(int)
    for col in RELATIVE_MONTHLY_COLUMNS[2:]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["date"] = pd.to_datetime(dict(year=df["year"], month=df["month"], day=1))
    return (
        df[["date", *RELATIVE_MONTHLY_COLUMNS]]
        .sort_values("date")
        .drop_duplicates("date")
        .reset_index(drop=True)
    )


def _flag_sustained_runs(mask: pd.Series, min_length: int) -> pd.Series:
    """Return True for elements belonging to contiguous True runs of length >= min_length."""
    values = mask.fillna(False).to_numpy(dtype=bool)
    result = np.zeros(len(values), dtype=bool)
    run_start = -1
    for i, flag in enumerate(values):
        if flag and run_start == -1:
            run_start = i
        elif not flag and run_start != -1:
            if i - run_start >= min_length:
                result[run_start:i] = True
            run_start = -1
    if run_start != -1 and len(values) - run_start >= min_length:
        result[run_start:] = True
    return pd.Series(result, index=mask.index)


def classify_enso_phases(
    df: pd.DataFrame,
    warm_threshold: float = ENSO_WARM_THRESHOLD,
    cold_threshold: float = ENSO_COLD_THRESHOLD,
    min_seasons: int = ENSO_MIN_CONSECUTIVE_SEASONS,
) -> pd.DataFrame:
    """Add official NOAA CPC sustained ENSO phase and intensity labels.

    Args:
        df: Chronologically sorted monthly ENSO DataFrame.
        warm_threshold: Threshold (°C) for El Niño (default ``+0.5``).
        cold_threshold: Threshold (°C) for La Niña (default ``-0.5``).
        min_seasons: Minimum consecutive overlapping 3-month seasons (default ``5``).

    Returns:
        Copy of ``df`` with ``oni_phase``, ``roni_phase``, ``oni_intensity``,
        and ``coastal_nino_alert`` columns.
    """
    out = df.sort_values("date").reset_index(drop=True).copy()

    for idx_col, phase_col in (("oni", "oni_phase"), ("roni", "roni_phase")):
        if idx_col not in out.columns:
            continue
        warm = _flag_sustained_runs(out[idx_col] >= warm_threshold, min_seasons)
        cold = _flag_sustained_runs(out[idx_col] <= cold_threshold, min_seasons)
        out[phase_col] = np.select(
            [warm, cold],
            ["El Niño", "La Niña"],
            default="Neutral",
        )

    def _intensity(val: float) -> str:
        if pd.isna(val):
            return "Sin datos"
        abs_v = abs(val)
        if abs_v >= ENSO_INTENSITY_THRESHOLDS["very_strong"]:
            label = "Muy fuerte"
        elif abs_v >= ENSO_INTENSITY_THRESHOLDS["strong"]:
            label = "Fuerte"
        elif abs_v >= ENSO_INTENSITY_THRESHOLDS["moderate"]:
            label = "Moderado"
        elif abs_v >= ENSO_INTENSITY_THRESHOLDS["weak"]:
            label = "Débil"
        else:
            return "Neutral"
        direction = "El Niño" if val > 0 else "La Niña"
        return f"{direction} {label}"

    out["oni_intensity"] = out["oni"].apply(_intensity)
    out["coastal_nino_alert"] = (
        out["nino12_anom"].fillna(0.0) >= 1.0 if "nino12_anom" in out.columns else False
    )
    return out


def merge_enso_tables(
    oni_df: pd.DataFrame,
    roni_df: pd.DataFrame,
    sstoi_df: pd.DataFrame,
    ersst5_df: pd.DataFrame,
    rel_mth_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Merge seasonal ONI/RONI and monthly Niño region SST anomalies cleanly.

    Uses ``sstoi.indices`` as primary monthly SST series (1982–present) and
    backfills 1950–1981 from ``ersst5.nino.mth.91-20.ascii``.

    Args:
        oni_df: Parsed ONI seasonal table.
        roni_df: Parsed RONI seasonal table.
        sstoi_df: Parsed ``sstoi.indices`` monthly table (1982–present).
        ersst5_df: Parsed ``ersst5.nino.mth.91-20.ascii`` historical table.
        rel_mth_df: Optional parsed ``rel_mthsst9120.txt`` relative monthly SST table.

    Returns:
        Unified monthly ENSO DataFrame sorted chronologically with phase labels.
    """
    nino_combined = (
        pd.concat([ersst5_df, sstoi_df], ignore_index=True)
        .sort_values("date")
        .drop_duplicates(subset=["date"], keep="last")
        .reset_index(drop=True)
    )

    merged = oni_df.merge(
        roni_df[["date", "roni"]],
        on="date",
        how="outer",
    ).merge(
        nino_combined[
            [
                "date",
                "nino12",
                "nino12_anom",
                "nino3",
                "nino3_anom",
                "nino4",
                "nino4_anom",
                "nino34",
                "nino34_anom",
            ]
        ],
        on="date",
        how="outer",
    )

    if rel_mth_df is not None and not rel_mth_df.empty:
        merged = merged.merge(
            rel_mth_df[["date", "r_nino12", "r_nino3", "r_nino4", "r_nino34"]],
            on="date",
            how="left",
        )

    merged["year"] = merged["date"].dt.year.astype(int)
    merged["month"] = merged["date"].dt.month.astype(int)
    merged = merged.sort_values("date").drop_duplicates("date").reset_index(drop=True)
    return classify_enso_phases(merged)


def _download_text(client: httpx.Client, url: str, dest: Path) -> str:
    """Download a text file from ``url`` and persist it to ``dest``."""
    response = client.get(url)
    response.raise_for_status()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(response.text, encoding="utf-8")
    return response.text


def fetch_and_process_enso(
    paths: ProjectPaths = DEFAULT_PATHS,
    force_download: bool = False,
    timeout: float = 30.0,
) -> pd.DataFrame:
    """Download, version, parse, merge, and save all NOAA CPC ENSO indices.

    Args:
        paths: Project filesystem paths container.
        force_download: If True, re-download raw files even if cached locally.
        timeout: HTTP timeout in seconds.

    Returns:
        Unified monthly ENSO DataFrame saved to ``paths.enso_parquet``.
    """
    paths.ensure_dirs()
    raw_dir = paths.data_raw / "noaa"
    raw_dir.mkdir(parents=True, exist_ok=True)

    file_map = {
        "oni": raw_dir / "oni.ascii.txt",
        "roni": raw_dir / "RONI.ascii.txt",
        "sstoi": raw_dir / "sstoi.indices",
        "ersst5_nino": raw_dir / "ersst5.nino.mth.91-20.ascii",
        "rel_mthsst": raw_dir / "rel_mthsst9120.txt",
    }

    texts: dict[str, str] = {}
    with httpx.Client(headers=DEFAULT_HTTP_HEADERS, timeout=timeout, follow_redirects=True) as cli:
        for key, url in NOAA_URLS.items():
            dest = file_map[key]
            if force_download or not dest.exists():
                logger.info("Downloading NOAA CPC %s from %s", key, url)
                texts[key] = _download_text(cli, url, dest)
            else:
                logger.info("Using cached NOAA CPC %s at %s", key, dest)
                texts[key] = dest.read_text(encoding="utf-8")
            update_manifest(
                dataset_key=f"noaa_{key}",
                source_url=url,
                local_path=dest,
                extra_meta={"provider": "NOAA CPC"},
                manifest_path=paths.manifest_file,
            )

    oni_df = parse_oni_ascii(texts["oni"], value_col="oni", include_total=True)
    roni_df = parse_oni_ascii(texts["roni"], value_col="roni", include_total=False)
    sstoi_df = parse_nino_monthly_ascii(texts["sstoi"])
    ersst5_df = parse_nino_monthly_ascii(texts["ersst5_nino"])
    rel_mth_df = parse_relative_monthly_ascii(texts["rel_mthsst"])

    merged = merge_enso_tables(oni_df, roni_df, sstoi_df, ersst5_df, rel_mth_df)
    merged.to_parquet(paths.enso_parquet, index=False)

    update_manifest(
        dataset_key="enso_processed",
        source_url="https://www.cpc.ncep.noaa.gov/data/indices/",
        local_path=paths.enso_parquet,
        extra_meta={
            "rows": int(len(merged)),
            "start_date": merged["date"].min().strftime("%Y-%m-%d"),
            "end_date": merged["date"].max().strftime("%Y-%m-%d"),
            "latest_oni": float(merged["oni"].dropna().iloc[-1]),
            "latest_roni": float(merged["roni"].dropna().iloc[-1]),
        },
        manifest_path=paths.manifest_file,
    )
    logger.info(
        "Saved %d monthly ENSO rows (%s to %s) -> %s",
        len(merged),
        merged["date"].min().strftime("%Y-%m"),
        merged["date"].max().strftime("%Y-%m"),
        paths.enso_parquet,
    )
    return merged
