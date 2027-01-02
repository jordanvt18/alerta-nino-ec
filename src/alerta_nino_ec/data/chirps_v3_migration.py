"""Parallel, non-destructive CHIRPS v2-to-v3 migration, freshness, and gating toolkit.

CHIRPS v2.0 ends after December 2026 (UCSB CHC). This module preserves the
operational CHIRPS v2 baseline snapshot, monitors dataset freshness, validates
staged CHIRPS v3.0 series across Ecuador's four natural regions (Costa, Sierra,
Amazonía, Insular), and evaluates objective cutover gates without mutating
operational CHIRPS v2 artifacts.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import re
import shutil
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import httpx
import numpy as np
import pandas as pd
import polars as pl
from scipy.stats import spearmanr

from alerta_nino_ec.config import (
    CHIRPS_V2_EOL_DATE,
    CHIRPS_V3_URLS,
    ECUADOR_PROVINCES,
    FRESHNESS_THRESHOLDS_DAYS,
    TEST_EVENT_WINDOWS,
    ProjectPaths,
)
from alerta_nino_ec.data.manifest import sha256_file
from alerta_nino_ec.data.precipitation import compute_inamhi_chirps_validation
from alerta_nino_ec.features.engineering import fit_climatology, is_test_event_mask

FeedStatus = Literal["fresh", "stale", "missing"]
GateSeverity = Literal["blocker", "warning"]


@dataclass(frozen=True)
class DatasetVersionMetadata:
    """Explicit versioning metadata for a precipitation dataset snapshot."""

    dataset_version: str
    schema_version: str
    source_product: str
    snapshot_sha256: str | None
    is_preliminary: bool | None
    start_date: str | None
    end_date: str | None
    row_count: int
    spatial_units: int


@dataclass(frozen=True)
class FreshnessResult:
    """Freshness status for a single climate or operational data feed."""

    feed: str
    status: FeedStatus
    observation_date: str | None
    age_days: int | None
    threshold_days: int
    is_preliminary: bool | None = None
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize freshness result into a JSON-compatible dictionary."""
        return asdict(self)


@dataclass(frozen=True)
class FreshnessReport:
    """Aggregated freshness and CHIRPS v2 EOL status across all platform feeds."""

    evaluated_at_utc: str
    overall_status: FeedStatus
    feeds: dict[str, FreshnessResult]
    stale_feeds: tuple[str, ...]
    missing_feeds: tuple[str, ...]
    chirps_v2_eol_date: str
    days_to_chirps_v2_eol: int
    eol_warning_active: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize freshness report into a JSON-compatible dictionary."""
        return {
            "evaluated_at_utc": self.evaluated_at_utc,
            "overall_status": self.overall_status,
            "feeds": {k: v.to_dict() for k, v in self.feeds.items()},
            "stale_feeds": list(self.stale_feeds),
            "missing_feeds": list(self.missing_feeds),
            "chirps_v2_eol_date": self.chirps_v2_eol_date,
            "days_to_chirps_v2_eol": self.days_to_chirps_v2_eol,
            "eol_warning_active": self.eol_warning_active,
        }


@dataclass(frozen=True)
class GateCheck:
    """Outcome of a single objective CHIRPS v3 cutover readiness gate."""

    gate_id: str
    description: str
    passed: bool
    observed: str
    threshold: str
    severity: GateSeverity = "blocker"

    def to_dict(self) -> dict[str, Any]:
        """Serialize gate outcome into a JSON-compatible dictionary."""
        return asdict(self)


@dataclass(frozen=True)
class CutoverReadinessReport:
    """Full CHIRPS v2-to-v3 parallel validation and cutover gate decision."""

    ready_for_cutover: bool
    dataset_v2_version: str
    dataset_v3_version: str
    snapshot_preserved: bool
    snapshot_sha256: str
    coverage: dict[str, Any]
    climatology_shift: dict[str, Any]
    anomaly_agreement: dict[str, Any]
    regional_bias: dict[str, Any]
    inamhi_xval_delta: dict[str, Any] | None
    backtest_skill_delta: dict[str, Any]
    gates: tuple[GateCheck, ...]
    blocking_failures: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Serialize readiness report into a JSON-compatible dictionary."""
        return {
            "ready_for_cutover": self.ready_for_cutover,
            "dataset_v2_version": self.dataset_v2_version,
            "dataset_v3_version": self.dataset_v3_version,
            "snapshot_preserved": self.snapshot_preserved,
            "snapshot_sha256": self.snapshot_sha256,
            "coverage": self.coverage,
            "climatology_shift": self.climatology_shift,
            "anomaly_agreement": self.anomaly_agreement,
            "regional_bias": self.regional_bias,
            "inamhi_xval_delta": self.inamhi_xval_delta,
            "backtest_skill_delta": self.backtest_skill_delta,
            "gates": [g.to_dict() for g in self.gates],
            "blocking_failures": list(self.blocking_failures),
        }


def _composite_sha256(file_digests: dict[str, str]) -> str:
    """Compute a deterministic composite SHA-256 across snapshot files."""
    digest = hashlib.sha256()
    for name in sorted(file_digests):
        digest.update(f"{name}:{file_digests[name]}\n".encode())
    return digest.hexdigest()


def _parse_utc_timestamp(value: str | None) -> datetime | None:
    """Parse ISO or ``YYYY-MM-DD HH:MM UTC`` strings into timezone-aware UTC datetimes."""
    if not value or not str(value).strip():
        return None
    raw = str(value).strip()
    if raw.endswith(" UTC"):
        raw = raw[:-4].strip() + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        try:
            ts = pd.to_datetime(raw, utc=True)
            if pd.isna(ts):
                return None
            return datetime.fromtimestamp(float(ts.timestamp()), tz=UTC)
        except (ValueError, TypeError):
            return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _month_period_end_utc(value: str | None, extra_months: int = 0) -> datetime | None:
    """Convert a monthly observation date string to the UTC end of its reference period."""
    if not value or not str(value).strip():
        return None
    try:
        ts = pd.to_datetime(str(value).strip())
        if pd.isna(ts):
            return None
        target = ts + pd.DateOffset(months=extra_months)
        last_day = calendar.monthrange(int(target.year), int(target.month))[1]
        return datetime(int(target.year), int(target.month), last_day, 23, 59, 59, tzinfo=UTC)
    except (ValueError, TypeError):
        return None


def preserve_chirps_v2_snapshot(
    paths: ProjectPaths,
    snapshot_tag: str = "pre_v3_baseline",
    *,
    verify_only: bool = False,
) -> dict[str, Any]:
    """Copy or verify an immutable SHA-256 baseline snapshot of operational CHIRPS v2 files.

    Never moves, overwrites, or deletes operational files. Refuses to overwrite
    an existing snapshot tag when ``verify_only`` is False.

    Args:
        paths: Project filesystem paths container.
        snapshot_tag: Subdirectory tag under ``data/snapshots/chirps_v2_baseline/``.
        verify_only: When True, verify SHA-256 digests of an existing snapshot instead of copying.

    Returns:
        Snapshot verification summary dictionary containing ``snapshot_sha256``.
    """
    snap_dir = paths.chirps_v2_snapshot_dir / snapshot_tag
    manifest_file = snap_dir / "snapshot_manifest.json"

    if verify_only:
        if not manifest_file.exists():
            raise FileNotFoundError(f"Snapshot manifest not found: {manifest_file}")
        saved = json.loads(manifest_file.read_text(encoding="utf-8"))
        files_map: dict[str, str] = saved.get("files", {})
        for fname, expected in files_map.items():
            fpath = snap_dir / fname
            if not fpath.exists():
                raise ValueError(f"Snapshot file missing: {fname}")
            actual = sha256_file(fpath)
            if actual != expected:
                raise ValueError(f"SHA-256 mismatch for {fname}: expected {expected}, got {actual}")
        recomputed = _composite_sha256(files_map)
        if recomputed != saved.get("snapshot_sha256"):
            raise ValueError("Composite snapshot SHA-256 mismatch.")
        return {
            "snapshot_preserved": True,
            "snapshot_tag": snapshot_tag,
            "snapshot_dir": str(snap_dir),
            "snapshot_sha256": recomputed,
            "file_count": len(files_map),
            "files": files_map,
        }

    if snap_dir.exists():
        raise FileExistsError(f"Snapshot tag already exists and is immutable: {snap_dir}")

    candidates: list[tuple[str, Path]] = [
        (
            "ecu-rainfall-subnat-full.csv",
            paths.data_raw / "chirps" / "ecu-rainfall-subnat-full.csv",
        ),
        ("precipitation_provincial_monthly.parquet", paths.precip_provincial_parquet),
        ("precipitation_cantonal_monthly.parquet", paths.precip_cantonal_parquet),
        ("provincial_climatology.parquet", paths.climatology_parquet),
        ("event_validation_metrics.parquet", paths.reports / "event_validation_metrics.parquet"),
        ("data_manifest.json", paths.manifest_file),
    ]
    existing = [(name, src) for name, src in candidates if src.exists()]
    if not existing:
        raise FileNotFoundError("No operational CHIRPS v2 artifacts found to snapshot.")

    snap_dir.mkdir(parents=True, exist_ok=False)
    digests: dict[str, str] = {}
    for name, src in existing:
        before_sha = sha256_file(src)
        dst = snap_dir / name
        shutil.copy2(src, dst)
        after_sha = sha256_file(dst)
        if before_sha != after_sha:
            shutil.rmtree(snap_dir, ignore_errors=True)
            raise ValueError(f"SHA-256 mismatch while copying snapshot file {name}.")
        digests[name] = after_sha

    composite = _composite_sha256(digests)
    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "dataset_version": "chirps-v2.0",
        "snapshot_tag": snapshot_tag,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "snapshot_sha256": composite,
        "files": digests,
    }
    manifest_file.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return {
        "snapshot_preserved": True,
        "snapshot_tag": snapshot_tag,
        "snapshot_dir": str(snap_dir),
        "snapshot_sha256": composite,
        "file_count": len(digests),
        "files": digests,
    }


def evaluate_data_freshness(
    enso_obs_date: str | None,
    chirps_obs_date: str | None,
    forecast_origin_date: str | None,
    generated_at_utc: str | None,
    official_alerts_checked_at_utc: str | None = None,
    chirps_is_preliminary: bool | None = None,
    reference_utc: datetime | None = None,
    thresholds: dict[str, int] = FRESHNESS_THRESHOLDS_DAYS,
) -> FreshnessReport:
    """Evaluate freshness for all observation, generation, and official-alert feeds.

    Climate monthly dates are measured from the end of their reference period
    (with +1 month for centered 3-month ONI seasons) so normal publication lag
    does not emit false stale warnings.

    Args:
        enso_obs_date: Latest ONI observation date string (e.g. ``2026-10-01``).
        chirps_obs_date: Latest complete CHIRPS monthly date string.
        forecast_origin_date: Forecast issuance month string.
        generated_at_utc: Static site generation timestamp string.
        official_alerts_checked_at_utc: Last verified official alert check timestamp, or ``None``.
        chirps_is_preliminary: True if latest CHIRPS month includes ``prelim`` dekads.
        reference_utc: Deterministic reference UTC timestamp (defaults to current UTC time).
        thresholds: Per-feed maximum allowed age in days.

    Returns:
        Structured :class:`FreshnessReport` including CHIRPS v2 EOL countdown.
    """
    ref = reference_utc.astimezone(UTC) if reference_utc else datetime.now(UTC)

    def _eval_period(
        feed: str,
        raw_date: str | None,
        end_dt: datetime | None,
        is_prelim: bool | None = None,
        detail_note: str = "",
    ) -> FreshnessResult:
        th = int(thresholds.get(feed, 45))
        if end_dt is None:
            return FreshnessResult(
                feed=feed,
                status="missing",
                observation_date=None,
                age_days=None,
                threshold_days=th,
                is_preliminary=is_prelim,
                detail=detail_note or "Sin fecha registrada.",
            )
        age = max(0, (ref - end_dt).days)
        status: FeedStatus = "fresh" if age <= th else "stale"
        return FreshnessResult(
            feed=feed,
            status=status,
            observation_date=raw_date,
            age_days=age,
            threshold_days=th,
            is_preliminary=is_prelim,
            detail=detail_note,
        )

    feeds: dict[str, FreshnessResult] = {
        "enso": _eval_period(
            "enso",
            enso_obs_date,
            _month_period_end_utc(enso_obs_date, extra_months=1),
            detail_note="Estación trimestral centrada ONI (NOAA CPC).",
        ),
        "chirps": _eval_period(
            "chirps",
            chirps_obs_date,
            _month_period_end_utc(chirps_obs_date),
            is_prelim=chirps_is_preliminary,
            detail_note="Mes completo preliminar." if chirps_is_preliminary else "Mes consolidado.",
        ),
        "forecast_origin": _eval_period(
            "forecast_origin",
            forecast_origin_date,
            _month_period_end_utc(forecast_origin_date),
            detail_note="Mes base del pronóstico estacional.",
        ),
        "site_generation": _eval_period(
            "site_generation",
            generated_at_utc,
            _parse_utc_timestamp(generated_at_utc),
            detail_note="Última generación del sitio estático.",
        ),
        "official_alerts": _eval_period(
            "official_alerts",
            official_alerts_checked_at_utc,
            _parse_utc_timestamp(official_alerts_checked_at_utc),
            detail_note="Sin verificación automática de alertas oficiales.",
        ),
    }

    stale_feeds = tuple(k for k, v in feeds.items() if v.status == "stale")
    missing_feeds = tuple(k for k, v in feeds.items() if v.status == "missing")
    # Missing official_alerts is expected on static Pages and surfaced separately.
    core_missing = [k for k in missing_feeds if k != "official_alerts"]
    if stale_feeds:
        overall: FeedStatus = "stale"
    elif core_missing:
        overall = "missing"
    else:
        overall = "fresh"

    eol_dt = datetime.fromisoformat(f"{CHIRPS_V2_EOL_DATE}T00:00:00+00:00")
    days_to_eol = (eol_dt.date() - ref.date()).days
    return FreshnessReport(
        evaluated_at_utc=ref.isoformat(),
        overall_status=overall,
        feeds=feeds,
        stale_feeds=stale_feeds,
        missing_feeds=missing_feeds,
        chirps_v2_eol_date=CHIRPS_V2_EOL_DATE,
        days_to_chirps_v2_eol=days_to_eol,
        eol_warning_active=days_to_eol <= 180,
    )


def standardize_chirps_v3_table(
    df: pd.DataFrame | pl.DataFrame,
    adm_level: int,
    source_product: str = "CHIRPS-v3.0-UCSB-CHC-monthly",
) -> pd.DataFrame:
    """Normalize a staged CHIRPS v3 table into the pipeline's canonical monthly schema.

    Args:
        df: Staged Pandas or Polars DataFrame containing ``station_id``, ``date``,
            and ``precip_mm``.
        adm_level: ``1`` for provinces (EC01–EC24) or ``2`` for cantons.
        source_product: Explicit provenance product identifier.

    Returns:
        Validated, sorted Pandas DataFrame tagged with ``dataset_version="chirps-v3.0"``.
    """
    out = df.to_pandas().copy() if isinstance(df, pl.DataFrame) else df.copy()
    required = {"station_id", "date", "precip_mm"}
    missing = required - set(out.columns)
    if missing:
        raise ValueError(f"CHIRPS v3 table missing required columns: {sorted(missing)}")

    out["station_id"] = out["station_id"].astype(str)
    out["date"] = pd.to_datetime(out["date"])
    out["year"] = out["date"].dt.year.astype(int)
    out["month"] = out["date"].dt.month.astype(int)
    out["precip_mm"] = pd.to_numeric(out["precip_mm"], errors="coerce")

    if out["precip_mm"].isna().any() or not np.isfinite(out["precip_mm"].to_numpy()).all():
        raise ValueError("CHIRPS v3 precipitation contains NaN or infinite values.")
    if (out["precip_mm"] < 0.0).any():
        raise ValueError("CHIRPS v3 precipitation contains negative values.")

    if "version" not in out.columns:
        out["version"] = "final"
    out["source"] = source_product
    out["dataset_version"] = "chirps-v3.0"

    if adm_level == 1:
        out["provincia"] = out["station_id"].map(lambda p: ECUADOR_PROVINCES.get(p, (p, ""))[0])
        out["region"] = out["station_id"].map(lambda p: ECUADOR_PROVINCES.get(p, ("", "Otro"))[1])
    elif adm_level == 2:
        out["prov_pcode"] = out["station_id"].str.slice(0, 4)

    return out.sort_values(["station_id", "date"]).reset_index(drop=True)


def discover_ucsb_chirps_v3_files(
    client: httpx.Client,
    product: Literal["monthly", "dekads"] = "monthly",
) -> list[str]:
    """List available CHIRPS v3.0 GeoTIFF filenames from UCSB CHC's public HTTP directory.

    Read-only discovery requiring zero credentials or API keys.

    Args:
        client: Configured ``httpx.Client`` instance.
        product: Either ``"monthly"`` or ``"dekads"``.

    Returns:
        Sorted list of discovered ``.tif`` / ``.tif.gz`` filenames.
    """
    url = CHIRPS_V3_URLS["monthly_tifs"] if product == "monthly" else CHIRPS_V3_URLS["dekads_tifs"]
    resp = client.get(url, timeout=30.0)
    resp.raise_for_status()
    matches = re.findall(r'href="(chirps-v3\.0[^"]+\.tif(?:\.gz)?)"', resp.text)
    return sorted(set(matches))


def _safe_corr(a: np.ndarray[Any, Any], b: np.ndarray[Any, Any]) -> tuple[float, float]:
    """Return ``(pearson_r, spearman_r)`` safely for constant or tiny arrays."""
    if len(a) < 3 or float(np.std(a)) == 0.0 or float(np.std(b)) == 0.0:
        return 0.0, 0.0
    p_r = float(np.corrcoef(a, b)[0, 1])
    s_res = spearmanr(a, b)
    s_r = float(s_res.statistic) if np.isfinite(s_res.statistic) else 0.0
    return round(p_r, 4), round(s_r, 4)


def compare_chirps_v2_vs_v3(
    v2_prov: pd.DataFrame,
    v3_prov: pd.DataFrame,
    v2_cant: pd.DataFrame | None = None,
    v3_cant: pd.DataFrame | None = None,
    stations_monthly: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Compare CHIRPS v2 vs staged CHIRPS v3 across coverage, climatology, anomalies, and bias.

    Separates multiplicative rainfall bias (expected from Legates-Willmott gauge
    undercatch correction in CHIRPS v3) from standardized anomaly coherence
    across Costa, Sierra, Amazonía, and Insular.

    Args:
        v2_prov: Operational CHIRPS v2 monthly provincial DataFrame.
        v3_prov: Staged CHIRPS v3 monthly provincial DataFrame.
        v2_cant: Optional CHIRPS v2 monthly cantonal DataFrame.
        v3_cant: Optional CHIRPS v3 monthly cantonal DataFrame.
        stations_monthly: Optional INAMHI/WMO GHCN station DataFrame for cross-validation.

    Returns:
        Structured comparison dictionary ready for JSON serialization and gate checks.
    """
    v2 = v2_prov.copy()
    v3 = v3_prov.copy()
    v2["date"] = pd.to_datetime(v2["date"])
    v3["date"] = pd.to_datetime(v3["date"])
    v2["region"] = v2["station_id"].map(lambda p: ECUADOR_PROVINCES.get(str(p), ("", "Otro"))[1])
    v3["region"] = v3["station_id"].map(lambda p: ECUADOR_PROVINCES.get(str(p), ("", "Otro"))[1])

    merged = v2[["station_id", "region", "date", "month", "precip_mm"]].merge(
        v3[["station_id", "date", "precip_mm"]],
        on=["station_id", "date"],
        suffixes=("_v2", "_v3"),
        how="inner",
    )
    n_non_neg_ok = bool(
        (v3["precip_mm"].notna().all())
        and np.isfinite(v3["precip_mm"].to_numpy()).all()
        and (v3["precip_mm"] >= 0.0).all()
    )

    v2_keys = set(zip(v2["station_id"].astype(str), v2["date"], strict=False))
    v3_keys = set(zip(v3["station_id"].astype(str), v3["date"], strict=False))
    missing_overlap = len(v2_keys - v3_keys)

    coverage: dict[str, Any] = {
        "v2_provinces": int(v2["station_id"].nunique()),
        "v3_provinces": int(v3["station_id"].nunique()),
        "v2_start_date": v2["date"].min().strftime("%Y-%m-%d"),
        "v2_end_date": v2["date"].max().strftime("%Y-%m-%d"),
        "v3_start_date": v3["date"].min().strftime("%Y-%m-%d"),
        "v3_end_date": v3["date"].max().strftime("%Y-%m-%d"),
        "overlap_rows": int(len(merged)),
        "missing_overlap_months": int(missing_overlap),
        "values_valid_non_negative": n_non_neg_ok,
        "v3_cantons": int(v3_cant["station_id"].nunique()) if v3_cant is not None else None,
    }

    # Leak-free climatology comparison
    clim_v2 = fit_climatology(v2)
    clim_v3 = fit_climatology(v3)
    clim_cmp = clim_v2.merge(clim_v3, on=["station_id", "month"], suffixes=("_v2", "_v3"))
    clim_cmp["mean_diff_mm"] = clim_cmp["clim_mean_mm_v3"] - clim_cmp["clim_mean_mm_v2"]
    clim_cmp["mean_rel_pct"] = (
        clim_cmp["mean_diff_mm"] / clim_cmp["clim_mean_mm_v2"].clip(lower=1.0)
    ) * 100.0
    clim_cmp["std_ratio"] = clim_cmp["clim_std_mm_v3"] / clim_cmp["clim_std_mm_v2"].clip(lower=1.0)

    climatology_shift: dict[str, Any] = {
        "excluded_events": list(TEST_EVENT_WINDOWS.keys()),
        "mean_diff_mm": round(float(clim_cmp["mean_diff_mm"].mean()), 2),
        "mean_rel_pct": round(float(clim_cmp["mean_rel_pct"].mean()), 2),
        "min_std_ratio": round(float(clim_cmp["std_ratio"].min()), 3),
        "max_std_ratio": round(float(clim_cmp["std_ratio"].max()), 3),
        "max_abs_regional_mean_pct": 0.0,
    }

    # Standardized anomalies on overlapping series
    z_df = merged.merge(
        clim_v2[["station_id", "month", "clim_mean_mm", "clim_std_mm"]].rename(
            columns={"clim_mean_mm": "mu_v2", "clim_std_mm": "sd_v2"}
        ),
        on=["station_id", "month"],
    ).merge(
        clim_v3[["station_id", "month", "clim_mean_mm", "clim_std_mm"]].rename(
            columns={"clim_mean_mm": "mu_v3", "clim_std_mm": "sd_v3"}
        ),
        on=["station_id", "month"],
    )
    z_df["z_v2"] = (z_df["precip_mm_v2"] - z_df["mu_v2"]) / z_df["sd_v2"]
    z_df["z_v3"] = (z_df["precip_mm_v3"] - z_df["mu_v3"]) / z_df["sd_v3"]

    nat_pr, nat_sr = _safe_corr(z_df["z_v2"].to_numpy(), z_df["z_v3"].to_numpy())
    nat_mae_z = float(np.mean(np.abs(z_df["z_v3"] - z_df["z_v2"])))
    wet_v2 = z_df["z_v2"] > 1.0
    wet_agree = float((z_df.loc[wet_v2, "z_v3"] > 1.0).mean()) if bool(wet_v2.any()) else 1.0

    by_region_anom: dict[str, Any] = {}
    regional_bias: dict[str, Any] = {}
    max_reg_pct = 0.0
    for region_name in ("Costa", "Sierra", "Amazonía", "Insular"):
        sub = z_df[z_df["region"] == region_name]
        if sub.empty:
            continue
        r_p, r_s = _safe_corr(sub["z_v2"].to_numpy(), sub["z_v3"].to_numpy())
        by_region_anom[region_name] = {
            "pearson_r": r_p,
            "spearman_r": r_s,
            "mae_z": round(float(np.mean(np.abs(sub["z_v3"] - sub["z_v2"]))), 4),
        }
        v2_mean = float(sub["precip_mm_v2"].mean())
        v3_mean = float(sub["precip_mm_v3"].mean())
        bias_mm = v3_mean - v2_mean
        bias_pct = (bias_mm / max(v2_mean, 1.0)) * 100.0
        max_reg_pct = max(max_reg_pct, abs(bias_pct))
        p95_v2 = float(np.percentile(sub["precip_mm_v2"], 95))
        p95_v3 = float(np.percentile(sub["precip_mm_v3"], 95))
        p99_v2 = float(np.percentile(sub["precip_mm_v2"], 99))
        p99_v3 = float(np.percentile(sub["precip_mm_v3"], 99))
        regional_bias[region_name] = {
            "bias_mm": round(bias_mm, 2),
            "bias_pct": round(bias_pct, 2),
            "p95_ratio": round(p95_v3 / max(p95_v2, 1.0), 3),
            "p99_ratio": round(p99_v3 / max(p99_v2, 1.0), 3),
        }
    climatology_shift["max_abs_regional_mean_pct"] = round(max_reg_pct, 2)

    ev_mask = is_test_event_mask(z_df["date"])
    ev_sub = z_df.loc[ev_mask]
    ev_pr, ev_sr = (
        _safe_corr(ev_sub["z_v2"].to_numpy(), ev_sub["z_v3"].to_numpy())
        if not ev_sub.empty
        else (0.0, 0.0)
    )

    xval_delta: dict[str, Any] | None = None
    if stations_monthly is not None and not stations_monthly.empty:
        xv2 = compute_inamhi_chirps_validation(stations_monthly, v2)
        xv3 = compute_inamhi_chirps_validation(stations_monthly, v3)
        if xv2.get("stations_compared", 0) > 0 and xv3.get("stations_compared", 0) > 0:
            xval_delta = {
                "v2_pooled_r": xv2["pooled_pearson_r"],
                "v3_pooled_r": xv3["pooled_pearson_r"],
                "delta_pooled_r": round(xv3["pooled_pearson_r"] - xv2["pooled_pearson_r"], 4),
                "v2_pooled_mae_mm": xv2["pooled_mae_mm"],
                "v3_pooled_mae_mm": xv3["pooled_mae_mm"],
                "v2_pooled_bias_mm": xv2["pooled_bias_mm"],
                "v3_pooled_bias_mm": xv3["pooled_bias_mm"],
            }

    # Per-province leak-free climatology summary
    prov_clim_rows: list[dict[str, Any]] = []
    for pid, grp in clim_cmp.groupby("station_id"):
        pname, preg = ECUADOR_PROVINCES.get(str(pid), (str(pid), "Otro"))
        prov_clim_rows.append(
            {
                "station_id": str(pid),
                "provincia": pname,
                "region": preg,
                "v2_annual_mean_mm": round(float(grp["clim_mean_mm_v2"].sum()), 1),
                "v3_annual_mean_mm": round(float(grp["clim_mean_mm_v3"].sum()), 1),
                "bias_mm_per_month": round(float(grp["mean_diff_mm"].mean()), 2),
                "bias_pct": round(float(grp["mean_rel_pct"].mean()), 2),
                "mean_std_ratio": round(float(grp["std_ratio"].mean()), 3),
            }
        )
    climatology_shift["by_province"] = sorted(prov_clim_rows, key=lambda r: r["station_id"])

    cantonal_drift: dict[str, Any] | None = None
    galapagos_diag: dict[str, Any] = {}
    if v2_cant is not None and v3_cant is not None and not v2_cant.empty and not v3_cant.empty:
        c2 = v2_cant.copy()
        c3 = v3_cant.copy()
        c2["date"] = pd.to_datetime(c2["date"])
        c3["date"] = pd.to_datetime(c3["date"])
        c_merged = c2[["station_id", "date", "precip_mm"]].merge(
            c3[["station_id", "date", "precip_mm"]],
            on=["station_id", "date"],
            suffixes=("_v2", "_v3"),
            how="inner",
        )
        c2_means = c2.groupby("station_id")["precip_mm"].mean().rename("v2_mean")
        c3_means = c3.groupby("station_id")["precip_mm"].mean().rename("v3_mean")
        cc = pd.concat([c2_means, c3_means], axis=1).dropna()
        v2_ids = set(c2["station_id"].astype(str).unique())
        v3_ids = set(c3["station_id"].astype(str).unique())
        new_in_v3 = sorted(v3_ids - v2_ids)
        missing_in_v3 = sorted(v2_ids - v3_ids)

        if len(cc) >= 3 and not c_merged.empty:
            c_pr, c_sr = _safe_corr(cc["v2_mean"].to_numpy(), cc["v3_mean"].to_numpy())
            m_pr, m_sr = _safe_corr(
                c_merged["precip_mm_v2"].to_numpy(), c_merged["precip_mm_v3"].to_numpy()
            )
            diff_c = c_merged["precip_mm_v3"] - c_merged["precip_mm_v2"]
            cantonal_drift = {
                "cantons_v2": len(v2_ids),
                "cantons_v3": len(v3_ids),
                "cantons_compared": int(len(cc)),
                "paired_canton_months": int(len(c_merged)),
                "spatial_mean_pearson_r": c_pr,
                "spatial_mean_spearman_r": c_sr,
                "paired_monthly_pearson_r": m_pr,
                "paired_monthly_spearman_r": m_sr,
                "paired_bias_mm": round(float(diff_c.mean()), 2),
                "paired_mae_mm": round(float(diff_c.abs().mean()), 2),
                "newly_covered_in_v3": new_in_v3,
                "missing_from_v3": missing_in_v3,
            }
        # Galápagos cantonal breakdown
        gal_cant_rows: list[dict[str, Any]] = []
        for gcode in sorted(x for x in v3_ids if x.startswith("EC20")):
            sub_g3 = c3[c3["station_id"] == gcode]
            sub_gm = c_merged[c_merged["station_id"] == gcode]
            g_pr, g_sr = (
                _safe_corr(sub_gm["precip_mm_v2"].to_numpy(), sub_gm["precip_mm_v3"].to_numpy())
                if not sub_gm.empty
                else (0.0, 0.0)
            )
            gal_cant_rows.append(
                {
                    "station_id": gcode,
                    "v2_mean_mm": (
                        round(float(sub_gm["precip_mm_v2"].mean()), 2) if not sub_gm.empty else None
                    ),
                    "v3_mean_mm": round(float(sub_g3["precip_mm"].mean()), 2),
                    "pearson_r": g_pr,
                    "spearman_r": g_sr,
                    "nodata_fraction": (
                        round(float(sub_g3["nodata_fraction"].mean()), 4)
                        if "nodata_fraction" in sub_g3.columns
                        else None
                    ),
                    "n_valid_cells": (
                        int(sub_g3["n_valid_cells"].median())
                        if "n_valid_cells" in sub_g3.columns
                        else None
                    ),
                }
            )
        galapagos_diag["cantons"] = gal_cant_rows

    # Galápagos provincial summary
    gal_p = merged[merged["station_id"] == "EC20"]
    gal_p3 = v3[v3["station_id"] == "EC20"]
    if not gal_p.empty:
        gp_pr, gp_sr = _safe_corr(
            gal_p["precip_mm_v2"].to_numpy(), gal_p["precip_mm_v3"].to_numpy()
        )
        galapagos_diag["province_EC20"] = {
            "v2_mean_mm": round(float(gal_p["precip_mm_v2"].mean()), 2),
            "v3_mean_mm": round(float(gal_p["precip_mm_v3"].mean()), 2),
            "bias_mm": round(float((gal_p["precip_mm_v3"] - gal_p["precip_mm_v2"]).mean()), 2),
            "paired_monthly_pearson_r": gp_pr,
            "paired_monthly_spearman_r": gp_sr,
            "anomaly_pearson_r": by_region_anom.get("Insular", {}).get("pearson_r"),
            "nodata_fraction": (
                round(float(gal_p3["nodata_fraction"].mean()), 4)
                if "nodata_fraction" in gal_p3.columns
                else None
            ),
            "n_valid_cells": (
                int(gal_p3["n_valid_cells"].median()) if "n_valid_cells" in gal_p3.columns else None
            ),
        }

    return {
        "coverage": coverage,
        "climatology_shift": climatology_shift,
        "anomaly_agreement": {
            "national": {
                "pearson_r": nat_pr,
                "spearman_r": nat_sr,
                "mae_z": round(nat_mae_z, 4),
                "wet_extreme_agreement": round(wet_agree, 4),
            },
            "held_out_events": {"pearson_r": ev_pr, "spearman_r": ev_sr},
            "by_region": by_region_anom,
        },
        "regional_bias": regional_bias,
        "galapagos_diagnostics": galapagos_diag,
        "inamhi_xval_delta": xval_delta,
        "cantonal_drift": cantonal_drift,
    }


def _extract_metric_row(
    metrics_df: pd.DataFrame,
    slice_type: str,
    slice_value: str,
    model_name: str = "Ensemble (GB + TFT)",
) -> dict[str, float]:
    """Extract evaluation metrics for one slice and model row."""
    sub = metrics_df[
        (metrics_df["slice_type"] == slice_type)
        & (metrics_df["slice_value"] == slice_value)
        & (metrics_df["model"] == model_name)
    ]
    if sub.empty:
        return {}
    row = sub.iloc[0]
    return {
        "n_samples": float(row.get("n_samples", 0.0)),
        "mae_mm": float(row.get("mae_mm", 0.0)),
        "rmse_mm": float(row.get("rmse_mm", 0.0)),
        "skill_score_mae": float(row.get("skill_score_mae", 0.0)),
        "skill_score_rmse": float(row.get("skill_score_rmse", 0.0)),
        "pearson_r": float(row.get("pearson_r", 0.0)),
        "wet_extreme_hit_rate": float(row.get("wet_extreme_hit_rate", 0.0)),
    }


def compare_backtest_skill_v2_vs_v3(
    v2_metrics: pd.DataFrame,
    v3_metrics: pd.DataFrame,
) -> dict[str, Any]:
    """Compare parallel CHIRPS v2 vs v3 Ensemble & Climatology metrics across all slices."""
    overall_label = (
        "Todos los eventos El Niño"
        if "Todos los eventos El Niño" in set(v2_metrics["slice_value"].astype(str))
        and "Todos los eventos El Niño" in set(v3_metrics["slice_value"].astype(str))
        else "Todos"
    )
    targets: list[tuple[str, str]] = [
        ("overall", overall_label),
        ("costa_overall", "Costa (todos los eventos)"),
        ("region", "Costa"),
        ("region", "Sierra"),
        ("region", "Amazonía"),
        ("region", "Insular"),
        ("event", "1997-98"),
        ("event", "2015-16"),
        ("event", "2023-24"),
        ("costa_event", "Costa 1997-98"),
        ("costa_event", "Costa 2015-16"),
        ("costa_event", "Costa 2023-24"),
    ] + [("horizon", f"h={h}") for h in range(1, 7)]

    out: dict[str, Any] = {}
    for stype, sval in targets:
        m2 = _extract_metric_row(v2_metrics, stype, sval, "Ensemble (GB + TFT)")
        m3 = _extract_metric_row(v3_metrics, stype, sval, "Ensemble (GB + TFT)")
        if not (m2 and m3):
            continue
        c2 = _extract_metric_row(v2_metrics, stype, sval, "Climatología")
        c3 = _extract_metric_row(v3_metrics, stype, sval, "Climatología")
        p2 = _extract_metric_row(v2_metrics, stype, sval, "Persistencia")
        p3 = _extract_metric_row(v3_metrics, stype, sval, "Persistencia")
        entry: dict[str, Any] = {
            "v2": m2,
            "v3": m3,
            "delta_mae_mm": round(m3["mae_mm"] - m2["mae_mm"], 2),
            "delta_skill_mae": round(m3["skill_score_mae"] - m2["skill_score_mae"], 4),
            "delta_skill_rmse": round(m3["skill_score_rmse"] - m2["skill_score_rmse"], 4),
            "delta_pearson_r": round(m3["pearson_r"] - m2["pearson_r"], 4),
            "delta_hit_rate": round(m3["wet_extreme_hit_rate"] - m2["wet_extreme_hit_rate"], 4),
        }
        if c2 and c3:
            entry["climatology_v2_mae_mm"] = c2["mae_mm"]
            entry["climatology_v3_mae_mm"] = c3["mae_mm"]
        if p2 and p3:
            entry["persistence_v2_skill_mae"] = p2["skill_score_mae"]
            entry["persistence_v3_skill_mae"] = p3["skill_score_mae"]
        out[f"{stype}:{sval}"] = entry
    return out


def compute_interval_diagnostics(backtest_df: pd.DataFrame) -> dict[str, Any]:
    """Compute empirical prediction interval coverage and mean width across slices."""
    if backtest_df.empty:
        return {"overall": {}, "by_event": {}, "by_region": {}, "by_horizon": {}}

    df = backtest_df.copy()
    df["ens_lower_mm"] = 0.5 * (df["gb_lower_mm"] + df["tft_lower_mm"])
    df["ens_upper_mm"] = 0.5 * (df["gb_upper_mm"] + df["tft_upper_mm"])

    def _stats(sub: pd.DataFrame) -> dict[str, float]:
        yt = sub["y_anom_mm"].to_numpy(dtype=float)
        res: dict[str, float] = {"n_samples": float(len(yt))}
        for key, lo_c, hi_c in (
            ("gb", "gb_lower_mm", "gb_upper_mm"),
            ("tft", "tft_lower_mm", "tft_upper_mm"),
            ("ens", "ens_lower_mm", "ens_upper_mm"),
        ):
            lo = sub[lo_c].to_numpy(dtype=float)
            hi = sub[hi_c].to_numpy(dtype=float)
            res[f"{key}_coverage"] = round(float(np.mean((yt >= lo) & (yt <= hi))), 4)
            res[f"{key}_mean_width_mm"] = round(float(np.mean(hi - lo)), 2)
        return res

    by_event = (
        {str(ev): _stats(g) for ev, g in df.groupby("event_name")}
        if "event_name" in df.columns
        else {}
    )
    by_region = (
        {str(rg): _stats(g) for rg, g in df.groupby("region")} if "region" in df.columns else {}
    )
    by_horizon = (
        {f"h={int(h)}": _stats(g) for h, g in df.groupby("horizon")}
        if "horizon" in df.columns
        else {}
    )
    return {
        "overall": _stats(df),
        "by_event": by_event,
        "by_region": by_region,
        "by_horizon": by_horizon,
    }


def evaluate_cutover_readiness(
    comparison: dict[str, Any],
    backtest_delta: dict[str, Any],
    snapshot_info: dict[str, Any],
    v3_freshness: FreshnessResult,
    checksum_verified: bool = True,
) -> CutoverReadinessReport:
    """Evaluate all 8 objective, strictly fail-closed CHIRPS v2-to-v3 cutover gates."""
    cov = comparison.get("coverage", {})
    clim = comparison.get("climatology_shift", {})
    anom = comparison.get("anomaly_agreement", {})
    nat_anom = anom.get("national", {})
    reg_anom = anom.get("by_region", {})
    xval = comparison.get("inamhi_xval_delta")

    snap_ok = (
        bool(snapshot_info.get("snapshot_preserved"))
        and len(str(snapshot_info.get("snapshot_sha256") or "")) == 64
    )

    v3_cants = cov.get("v3_cantons")
    cant_ok = v3_cants is not None and int(v3_cants) >= 219
    cov_ok = (
        int(cov.get("v3_provinces", 0)) == 24
        and str(cov.get("v3_start_date", "9999")) <= "1981-01-01"
        and int(cov.get("missing_overlap_months", 1)) == 0
        and bool(cov.get("values_valid_non_negative", False))
        and str(cov.get("v3_end_date", "")) >= str(cov.get("v2_end_date", ""))
        and cant_ok
    )

    fresh_ok = v3_freshness.status == "fresh"

    required_regions = ("Costa", "Sierra", "Amazonía", "Insular")
    missing_regions = [r for r in required_regions if r not in reg_anom]
    costa_r = float(reg_anom.get("Costa", {}).get("pearson_r", 0.0))
    other_ok = (not missing_regions) and all(
        float(reg_anom[reg].get("pearson_r", 0.0)) >= 0.80
        for reg in ("Sierra", "Amazonía", "Insular")
    )
    anom_ok = (
        float(nat_anom.get("pearson_r", 0.0)) >= 0.85
        and costa_r >= 0.90
        and other_ok
        and float(nat_anom.get("mae_z", 9.0)) <= 0.45
    )

    min_sd = float(clim.get("min_std_ratio", 0.0))
    max_sd = float(clim.get("max_std_ratio", 9.0))
    max_reg_pct = float(clim.get("max_abs_regional_mean_pct", 0.0))
    clim_blocker_ok = (min_sd >= 0.50) and (max_sd <= 2.00) and (max_reg_pct <= 60.0)
    clim_warn_ok = max_reg_pct <= 25.0

    # G6 is ALWAYS evaluated as a blocker (fail-closed when gauge cross-validation is absent)
    if xval is not None:
        v3_abs_bias = abs(float(xval["v3_pooled_bias_mm"]))
        v2_abs_bias = abs(float(xval["v2_pooled_bias_mm"]))
        xv_ok = (
            float(xval["v3_pooled_r"]) >= float(xval["v2_pooled_r"]) - 0.03
            and v3_abs_bias <= v2_abs_bias + 15.0
        )
        xv_obs = (
            f"v3_r={xval['v3_pooled_r']} (v2={xval['v2_pooled_r']}), "
            f"v3_bias={xval['v3_pooled_bias_mm']} (v2={xval['v2_pooled_bias_mm']})"
        )
    else:
        xv_ok = False
        xv_obs = "missing INAMHI/GHCN gauge cross-validation"

    ov = backtest_delta.get("overall:Todos los eventos El Niño") or backtest_delta.get(
        "overall:Todos"
    )
    co = backtest_delta.get("region:Costa")
    c97 = backtest_delta.get("costa_event:Costa 1997-98")
    bt_ok = False
    bt_obs = "missing parallel backtest"
    if ov and co and c97:
        bt_ok = (
            ov["v3"]["skill_score_mae"] > 0.0
            and ov["delta_skill_mae"] >= -0.02
            and co["v3"]["skill_score_mae"] > 0.0
            and co["delta_skill_mae"] >= -0.03
            and c97["v3"]["pearson_r"] >= 0.65
            and ov["v3"]["wet_extreme_hit_rate"] >= 0.78
        )
        bt_obs = (
            f"ov_skill={ov['v3']['skill_score_mae']:.3f} (d={ov['delta_skill_mae']:+.3f}), "
            f"costa_skill={co['v3']['skill_score_mae']:.3f} (d={co['delta_skill_mae']:+.3f}), "
            f"c97_r={c97['v3']['pearson_r']:.3f}, "
            f"hit={ov['v3']['wet_extreme_hit_rate']:.3f}"
        )

    gates: list[GateCheck] = [
        GateCheck(
            "G1_SNAPSHOT_PRESERVED",
            "CHIRPS v2 baseline snapshot preserved with valid SHA-256",
            snap_ok,
            "verified" if snap_ok else "missing",
            "SHA-256 verified",
        ),
        GateCheck(
            "G2_SPATIAL_TEMPORAL_COVERAGE",
            "24/24 provs, >=219 cantons, start<=1981-01-01, 0 missing overlap, valid>=0",
            cov_ok,
            (
                f"provs={cov.get('v3_provinces')}, cantons={v3_cants}, "
                f"missing={cov.get('missing_overlap_months')}"
            ),
            "provs=24, cantons>=219, missing=0, valid>=0",
        ),
        GateCheck(
            "G3_FRESHNESS_ACTIVE",
            "Staged CHIRPS v3 feed is actively updated (<= 45 days lag)",
            fresh_ok,
            f"status={v3_freshness.status}, age={v3_freshness.age_days}",
            "status=fresh",
        ),
        GateCheck(
            "G4_ANOMALY_AGREEMENT",
            "National/Costa/Sierra/Amazonía/Insular standardized anomaly coherence",
            anom_ok,
            (
                f"nat_r={nat_anom.get('pearson_r')}, costa_r={costa_r}, "
                f"mae_z={nat_anom.get('mae_z')}, missing_regions={missing_regions}"
            ),
            "nat_r>=0.85, costa_r>=0.90, all_reg_r>=0.80, mae_z<=0.45",
        ),
        GateCheck(
            "G5_CLIMATOLOGY_VARIANCE",
            "Climatology std ratio bounds protecting hazard score scaling",
            clim_blocker_ok,
            f"std=[{min_sd}, {max_sd}], max_reg_pct={max_reg_pct}%",
            "std in [0.50, 2.00], max_reg_pct<=60%",
        ),
        GateCheck(
            "G5W_REGIONAL_MEAN_BIAS",
            "Regional mean bias warning for Legates-Willmott undercatch uplift",
            clim_warn_ok,
            f"max_reg_pct={max_reg_pct}%",
            "<=25%",
            severity="warning",
        ),
        GateCheck(
            "G6_INAMHI_GAUGE_XVAL",
            "INAMHI/GHCN rain-gauge cross-validation non-regression (fail-closed)",
            xv_ok,
            xv_obs,
            "r >= v2-0.03, |bias| <= |v2|+15mm",
        ),
        GateCheck(
            "G7_BACKTEST_SKILL",
            "End-to-end holdout-event Ensemble skill non-regression",
            bt_ok,
            bt_obs,
            "ov>0 (d>=-0.02), costa>0 (d>=-0.03), c97_r>=0.65, hit>=0.78",
        ),
        GateCheck(
            "G8_REPRODUCIBILITY",
            "Deterministic SHA-256 and schema verification on staged v3",
            checksum_verified,
            "verified" if checksum_verified else "failed",
            "verified",
        ),
    ]

    blocking_failures = tuple(g.gate_id for g in gates if g.severity == "blocker" and not g.passed)
    return CutoverReadinessReport(
        ready_for_cutover=len(blocking_failures) == 0,
        dataset_v2_version="chirps-v2.0",
        dataset_v3_version="chirps-v3.0",
        snapshot_preserved=snap_ok,
        snapshot_sha256=str(snapshot_info.get("snapshot_sha256") or ""),
        coverage=cov,
        climatology_shift=clim,
        anomaly_agreement=anom,
        regional_bias=comparison.get("regional_bias", {}),
        inamhi_xval_delta=xval,
        backtest_skill_delta=backtest_delta,
        gates=tuple(gates),
        blocking_failures=blocking_failures,
    )


def run_parallel_v3_backtest_and_preview(
    paths: ProjectPaths,
    *,
    max_epochs: int = 60,
    device: str = "cpu",
    build_preview: bool = True,
) -> dict[str, Any]:
    """Train/backtest CHIRPS v3 in an isolated staging sandbox and build private preview.

    Copies immutable auxiliary inputs (ENSO, boundaries, exposure, GHCN) into
    ``data/staging/chirps_v3/sandbox_run/``, substitutes staged CHIRPS v3 Parquets,
    and executes the exact same holdout evaluation pipeline without touching
    ``data/processed/``, ``models/``, ``reports/event_validation_*``, or ``docs/``.
    """
    from alerta_nino_ec.models.evaluation import train_and_evaluate_all
    from alerta_nino_ec.pages.build_site import build_github_pages
    from alerta_nino_ec.risk.composite_index import compute_and_save_cantonal_risk

    sandbox_root = paths.chirps_v3_staging_dir / "sandbox_run"
    if sandbox_root.exists():
        shutil.rmtree(sandbox_root)
    sb_paths = ProjectPaths(
        root=sandbox_root,
        data_raw=sandbox_root / "data" / "raw",
        data_processed=sandbox_root / "data" / "processed",
        data_manifests=sandbox_root / "data" / "manifests",
        models=sandbox_root / "models",
        reports=sandbox_root / "reports",
    )
    sb_paths.ensure_dirs()

    # Copy read-only shared auxiliary inputs (ENSO, boundaries, exposure, GHCN)
    aux_copies = [
        (paths.enso_parquet, sb_paths.enso_parquet),
        (paths.provinces_geojson, sb_paths.provinces_geojson),
        (paths.cantons_geojson, sb_paths.cantons_geojson),
        (paths.canton_exposure_parquet, sb_paths.canton_exposure_parquet),
        (paths.inamhi_ghcn_parquet, sb_paths.inamhi_ghcn_parquet),
    ]
    for src, dst in aux_copies:
        if src.exists():
            shutil.copy2(src, dst)

    # Copy staged CHIRPS v3 precipitation tables as sandbox inputs
    shutil.copy2(paths.chirps_v3_provincial_parquet, sb_paths.precip_provincial_parquet)
    shutil.copy2(paths.chirps_v3_cantonal_parquet, sb_paths.precip_cantonal_parquet)

    for rep_name in ("benchmark_pandas_vs_polars.json", "inamhi_vs_chirps_validation.json"):
        src_rep = paths.reports / rep_name
        if src_rep.exists():
            shutil.copy2(src_rep, sb_paths.reports / rep_name)
    if paths.manifest_file.exists():
        shutil.copy2(paths.manifest_file, sb_paths.manifest_file)

    train_summary = train_and_evaluate_all(sb_paths, max_epochs=max_epochs, device=device)
    op_risk, ev_risk = compute_and_save_cantonal_risk(sb_paths)

    v3_metrics_path = sb_paths.reports / "event_validation_metrics.parquet"
    v3_bt_path = sb_paths.backtest_predictions_parquet
    v2_bt_path = paths.backtest_predictions_parquet

    v3_bt = pd.read_parquet(v3_bt_path)
    v2_bt = pd.read_parquet(v2_bt_path) if v2_bt_path.exists() else pd.DataFrame()
    intervals_v3 = compute_interval_diagnostics(v3_bt)
    intervals_v2 = compute_interval_diagnostics(v2_bt) if not v2_bt.empty else {}

    # Persist compact metrics copy right under staging root for easy notebook reuse
    shutil.copy2(
        v3_metrics_path, paths.chirps_v3_staging_dir / "event_validation_metrics_v3.parquet"
    )
    shutil.copy2(v3_bt_path, paths.chirps_v3_staging_dir / "event_backtest_predictions_v3.parquet")

    preview_dir: Path | None = None
    if build_preview:
        preview_dir = paths.chirps_v3_staging_dir / "preview_site"
        build_github_pages(sb_paths, output_dir=preview_dir)

    return {
        "train_summary": train_summary,
        "v3_metrics_parquet": str(v3_metrics_path),
        "v3_backtest_parquet": str(v3_bt_path),
        "v3_operational_risk_rows": int(len(op_risk)),
        "v3_event_risk_rows": int(len(ev_risk)),
        "intervals_v2": intervals_v2,
        "intervals_v3": intervals_v3,
        "preview_dir": str(preview_dir) if preview_dir else None,
    }
