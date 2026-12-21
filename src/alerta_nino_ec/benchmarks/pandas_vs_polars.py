"""Controlled Pandas vs Polars benchmark on real Ecuador CHIRPS v2 + NOAA ENSO data.

Mirrors the methodology of ``python-data-processing-benchmark``: warmup run,
multiple repetitions, wall-clock timing (``perf_counter``), peak Python heap
memory (``tracemalloc``), process RSS snapshot, speedup ratio, and numerical
equivalence checks between Pandas and Polars outputs.
"""

from __future__ import annotations

import gc
import json
import logging
import os
import tempfile
import tracemalloc
from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
import pandas as pd
import polars as pl
import psutil

from alerta_nino_ec.config import DEFAULT_PATHS, ProjectPaths

logger = logging.getLogger(__name__)


def _measure(
    fn: Callable[[], Any],
    warmup: int = 1,
    repeats: int = 5,
) -> tuple[float, float, float, float, Any]:
    """Run ``fn`` with warmup and repetitions, capturing timing and peak memory.

    Returns:
        Tuple ``(mean_sec, std_sec, peak_alloc_mb, rss_delta_mb, last_result)``.
    """
    proc = psutil.Process(os.getpid())
    for _ in range(warmup):
        _ = fn()
        gc.collect()

    times: list[float] = []
    peaks_mb: list[float] = []
    rss_deltas_mb: list[float] = []
    last_result: Any = None

    for _ in range(repeats):
        gc.collect()
        rss_before = proc.memory_info().rss / (1024 * 1024)
        tracemalloc.start()
        t0 = perf_counter()
        last_result = fn()
        elapsed = perf_counter() - t0
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rss_after = proc.memory_info().rss / (1024 * 1024)
        times.append(elapsed)
        peaks_mb.append(peak_bytes / (1024 * 1024))
        rss_deltas_mb.append(max(0.0, rss_after - rss_before))

    return (
        float(np.mean(times)),
        float(np.std(times)),
        float(np.max(peaks_mb)),
        float(np.max(rss_deltas_mb)),
        last_result,
    )


def generate_synthetic_dekads(n_units: int = 240, n_years: int = 45) -> tuple[Path, Path]:
    """Generate synthetic CHIRPS-like dekadal CSV and ENSO Parquet in a temp dir for tests."""
    rng = np.random.default_rng(42)
    tmp_dir = Path(tempfile.mkdtemp(prefix="alerta_bench_"))
    dates = pd.date_range("1981-01-01", periods=n_years * 36, freq="10D")
    units = [f"EC{i // 10 + 1:02d}{i % 10 + 1:02d}" for i in range(n_units)]
    grid_dates = np.tile(dates.strftime("%Y-%m-%d").to_numpy(), n_units)
    grid_units = np.repeat(units, len(dates))
    n = len(grid_dates)
    df = pd.DataFrame(
        {
            "date": grid_dates,
            "adm_level": np.full(n, 2, dtype=np.int32),
            "adm_id": np.arange(n, dtype=np.int64),
            "PCODE": grid_units,
            "n_pixels": np.full(n, 25.0),
            "rfh": rng.gamma(2.0, 20.0, size=n),
            "rfh_avg": np.full(n, 40.0),
            "version": np.full(n, "final"),
        }
    )
    csv_path = tmp_dir / "chirps_synth.csv"
    df.to_csv(csv_path, index=False)

    enso_dates = pd.date_range("1981-01-01", periods=n_years * 12, freq="MS")
    enso_df = pd.DataFrame(
        {
            "date": enso_dates,
            "oni": rng.normal(0.0, 0.8, size=len(enso_dates)),
            "nino12_anom": rng.normal(0.0, 1.0, size=len(enso_dates)),
        }
    )
    enso_path = tmp_dir / "enso_synth.parquet"
    enso_df.to_parquet(enso_path, index=False)
    return csv_path, enso_path


class ClimateBenchmarkRunner:
    """Benchmark Pandas vs Polars across real Alerta Niño EC data engineering workloads."""

    def __init__(
        self,
        chirps_csv_path: Path,
        enso_parquet_path: Path,
        warmup: int = 1,
        repeats: int = 5,
    ) -> None:
        """Initialize benchmark runner with input dataset paths.

        Args:
            chirps_csv_path: Path to raw dekadal CHIRPS v2 CSV.
            enso_parquet_path: Path to processed monthly ENSO Parquet.
            warmup: Warmup iterations per library and task.
            repeats: Timed repetitions per library and task.
        """
        self.chirps_csv_path = chirps_csv_path
        self.enso_parquet_path = enso_parquet_path
        self.warmup = warmup
        self.repeats = repeats

        # Preload once for in-memory compute benchmarks
        self._raw_pd = pd.read_csv(chirps_csv_path, low_memory=False)
        self._raw_pl = pl.read_csv(
            chirps_csv_path,
            schema_overrides={"PCODE": pl.Utf8, "rfh": pl.Float64, "version": pl.Utf8},
            null_values=["", "NA", "null", "NaN"],
        )
        self._enso_pd = pd.read_parquet(enso_parquet_path)[["date", "oni", "nino12_anom"]]
        self._enso_pd["date"] = pd.to_datetime(self._enso_pd["date"])
        self._enso_pl = pl.from_pandas(self._enso_pd).with_columns(
            pl.col("date").cast(pl.Datetime("us"))
        )
        self.row_count = len(self._raw_pd)

    def _groupby_climatology_pd(self) -> pd.DataFrame:
        df = self._raw_pd[
            self._raw_pd["version"].isin(["final", "prelim"]) & self._raw_pd["rfh"].notna()
        ].copy()
        dt = pd.to_datetime(df["date"])
        df["year"] = dt.dt.year
        df["month"] = dt.dt.month
        monthly = (
            df.groupby(["PCODE", "year", "month"], as_index=False)
            .agg(precip_mm=("rfh", "sum"), n=("rfh", "count"))
            .query("n == 3")
        )
        clim = monthly.groupby(["PCODE", "month"], as_index=False).agg(
            clim_mean=("precip_mm", "mean"), clim_std=("precip_mm", "std")
        )
        out = monthly.merge(clim, on=["PCODE", "month"], how="left")
        out["anom_mm"] = out["precip_mm"] - out["clim_mean"]
        return out.sort_values(["PCODE", "year", "month"]).reset_index(drop=True)

    def _groupby_climatology_pl(self) -> pl.DataFrame:
        monthly = (
            self._raw_pl.filter(
                pl.col("version").is_in(["final", "prelim"]) & pl.col("rfh").is_not_null()
            )
            .with_columns(pl.col("date").str.to_date("%Y-%m-%d").alias("dt"))
            .with_columns(
                pl.col("dt").dt.year().alias("year"),
                pl.col("dt").dt.month().alias("month"),
            )
            .group_by(["PCODE", "year", "month"])
            .agg(pl.col("rfh").sum().alias("precip_mm"), pl.len().alias("n"))
            .filter(pl.col("n") == 3)
        )
        out = (
            monthly.with_columns(
                pl.col("precip_mm").mean().over(["PCODE", "month"]).alias("clim_mean"),
                pl.col("precip_mm").std().over(["PCODE", "month"]).alias("clim_std"),
            )
            .with_columns((pl.col("precip_mm") - pl.col("clim_mean")).alias("anom_mm"))
            .sort(["PCODE", "year", "month"])
        )
        return out

    def _join_and_lags_pd(self, monthly_pd: pd.DataFrame) -> pd.DataFrame:
        out = monthly_pd.copy()
        out["date"] = pd.to_datetime(dict(year=out["year"], month=out["month"], day=1))
        out = out.merge(self._enso_pd, on="date", how="left").sort_values(["PCODE", "date"])
        grp = out.groupby("PCODE")
        for lag in (1, 2, 3, 6):
            out[f"oni_lag{lag}"] = grp["oni"].shift(lag)
            out[f"nino12_lag{lag}"] = grp["nino12_anom"].shift(lag)
        out["anom_roll3"] = grp["anom_mm"].transform(lambda s: s.rolling(3, min_periods=1).mean())
        return out

    def _join_and_lags_pl(self, monthly_pl: pl.DataFrame) -> pl.DataFrame:
        exprs = [
            pl.col("oni").shift(lag).over("PCODE").alias(f"oni_lag{lag}") for lag in (1, 2, 3, 6)
        ] + [
            pl.col("nino12_anom").shift(lag).over("PCODE").alias(f"nino12_lag{lag}")
            for lag in (1, 2, 3, 6)
        ]
        return (
            monthly_pl.with_columns(
                pl.date(pl.col("year"), pl.col("month"), 1).cast(pl.Datetime("us")).alias("date")
            )
            .join(self._enso_pl, on="date", how="left")
            .sort(["PCODE", "date"])
            .with_columns(exprs)
            .with_columns(
                pl.col("anom_mm")
                .rolling_mean(window_size=3, min_samples=1)
                .over("PCODE")
                .alias("anom_roll3")
            )
        )

    def run(self) -> dict[str, Any]:
        """Execute all 4 benchmark workloads and return structured results + equivalence check."""
        results: list[dict[str, Any]] = []

        with tempfile.TemporaryDirectory(prefix="alerta_io_bench_") as tmp_dir:
            pq_pd_path = Path(tmp_dir) / "pd.parquet"
            pq_pl_path = Path(tmp_dir) / "pl.parquet"

            # 1) CSV read + Parquet write/read IO
            def io_pd() -> int:
                df = pd.read_csv(self.chirps_csv_path, low_memory=False)
                df.to_parquet(pq_pd_path, index=False, compression="zstd")
                return len(pd.read_parquet(pq_pd_path))

            def io_pl() -> int:
                df = pl.read_csv(
                    self.chirps_csv_path,
                    schema_overrides={"PCODE": pl.Utf8, "rfh": pl.Float64, "version": pl.Utf8},
                    null_values=["", "NA", "null", "NaN"],
                )
                df.write_parquet(pq_pl_path, compression="zstd")
                return len(pl.read_parquet(pq_pl_path))

            t_pd, s_pd, m_pd, r_pd, n_pd = _measure(io_pd, self.warmup, self.repeats)
            t_pl, s_pl, m_pl, r_pl, n_pl = _measure(io_pl, self.warmup, self.repeats)
            results.append(
                {
                    "operation": "io_csv_to_parquet",
                    "label": "Lectura CSV + Escritura/Lectura Parquet (zstd)",
                    "pandas_sec": round(t_pd, 4),
                    "pandas_std": round(s_pd, 4),
                    "pandas_peak_mb": round(m_pd, 2),
                    "pandas_rss_delta_mb": round(r_pd, 2),
                    "polars_sec": round(t_pl, 4),
                    "polars_std": round(s_pl, 4),
                    "polars_peak_mb": round(m_pl, 2),
                    "polars_rss_delta_mb": round(r_pl, 2),
                    "speedup_polars_vs_pandas": round(t_pd / max(t_pl, 1e-9), 2),
                    "equivalent": bool(n_pd == n_pl),
                }
            )

        # 2) GroupBy dekadal -> monthly + climatology + anomalies
        t_pd, s_pd, m_pd, r_pd, monthly_pd = _measure(
            self._groupby_climatology_pd, self.warmup, self.repeats
        )
        t_pl, s_pl, m_pl, r_pl, monthly_pl = _measure(
            self._groupby_climatology_pl, self.warmup, self.repeats
        )
        equiv_grp = bool(
            len(monthly_pd) == len(monthly_pl)
            and np.allclose(
                monthly_pd["anom_mm"].to_numpy(),
                monthly_pl["anom_mm"].to_numpy(),
                atol=1e-4,
                equal_nan=True,
            )
        )
        results.append(
            {
                "operation": "groupby_climatology",
                "label": "Agregación mensual + Climatología + Anomalía",
                "pandas_sec": round(t_pd, 4),
                "pandas_std": round(s_pd, 4),
                "pandas_peak_mb": round(m_pd, 2),
                "pandas_rss_delta_mb": round(r_pd, 2),
                "polars_sec": round(t_pl, 4),
                "polars_std": round(s_pl, 4),
                "polars_peak_mb": round(m_pl, 2),
                "polars_rss_delta_mb": round(r_pl, 2),
                "speedup_polars_vs_pandas": round(t_pd / max(t_pl, 1e-9), 2),
                "equivalent": equiv_grp,
            }
        )

        # 3) Join NOAA ENSO + lags 1..6 + rolling 3m anomaly
        t_pd, s_pd, m_pd, r_pd, joined_pd = _measure(
            lambda: self._join_and_lags_pd(monthly_pd), self.warmup, self.repeats
        )
        t_pl, s_pl, m_pl, r_pl, joined_pl = _measure(
            lambda: self._join_and_lags_pl(monthly_pl), self.warmup, self.repeats
        )
        equiv_join = bool(
            len(joined_pd) == len(joined_pl)
            and np.allclose(
                joined_pd["anom_roll3"].to_numpy(),
                joined_pl["anom_roll3"].to_numpy(),
                atol=1e-4,
                equal_nan=True,
            )
        )
        results.append(
            {
                "operation": "join_and_lags",
                "label": "Join temporal ENSO + Lags (1-6m) + Rolling 3m",
                "pandas_sec": round(t_pd, 4),
                "pandas_std": round(s_pd, 4),
                "pandas_peak_mb": round(m_pd, 2),
                "pandas_rss_delta_mb": round(r_pd, 2),
                "polars_sec": round(t_pl, 4),
                "polars_std": round(s_pl, 4),
                "polars_peak_mb": round(m_pl, 2),
                "polars_rss_delta_mb": round(r_pl, 2),
                "speedup_polars_vs_pandas": round(t_pd / max(t_pl, 1e-9), 2),
                "equivalent": equiv_join,
            }
        )

        # 4) End-to-end feature pipeline
        t_pd, s_pd, m_pd, r_pd, _ = _measure(
            lambda: self._join_and_lags_pd(self._groupby_climatology_pd()),
            self.warmup,
            self.repeats,
        )
        t_pl, s_pl, m_pl, r_pl, _ = _measure(
            lambda: self._join_and_lags_pl(self._groupby_climatology_pl()),
            self.warmup,
            self.repeats,
        )
        results.append(
            {
                "operation": "full_pipeline",
                "label": "Pipeline completo (agregación + join + lags)",
                "pandas_sec": round(t_pd, 4),
                "pandas_std": round(s_pd, 4),
                "pandas_peak_mb": round(m_pd, 2),
                "pandas_rss_delta_mb": round(r_pd, 2),
                "polars_sec": round(t_pl, 4),
                "polars_std": round(s_pl, 4),
                "polars_peak_mb": round(m_pl, 2),
                "polars_rss_delta_mb": round(r_pl, 2),
                "speedup_polars_vs_pandas": round(t_pd / max(t_pl, 1e-9), 2),
                "equivalent": bool(equiv_grp and equiv_join),
            }
        )

        return {
            "dataset_rows": int(self.row_count),
            "dataset_file": str(self.chirps_csv_path.name),
            "pandas_version": pd.__version__,
            "polars_version": pl.__version__,
            "cpu_count": os.cpu_count(),
            "warmup_runs": self.warmup,
            "timed_repeats": self.repeats,
            "all_equivalent": all(item["equivalent"] for item in results),
            "benchmarks": results,
        }


def run_and_save_benchmarks(
    paths: ProjectPaths = DEFAULT_PATHS,
    warmup: int = 1,
    repeats: int = 5,
) -> dict[str, Any]:
    """Execute real-data Pandas vs Polars benchmark and save JSON/CSV reports."""
    paths.ensure_dirs()
    chirps_csv = paths.data_raw / "chirps" / "ecu-rainfall-subnat-full.csv"
    if not chirps_csv.exists():
        raise FileNotFoundError(
            f"Missing raw CHIRPS CSV at {chirps_csv}. Run `alerta-nino fetch-all` first."
        )
    runner = ClimateBenchmarkRunner(
        chirps_csv_path=chirps_csv,
        enso_parquet_path=paths.enso_parquet,
        warmup=warmup,
        repeats=repeats,
    )
    summary = runner.run()
    json_path = paths.reports / "benchmark_pandas_vs_polars.json"
    csv_path = paths.reports / "benchmark_pandas_vs_polars.csv"
    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    pd.DataFrame(summary["benchmarks"]).to_csv(csv_path, index=False)
    logger.info("Saved Pandas vs Polars benchmark -> %s", json_path)
    return summary
