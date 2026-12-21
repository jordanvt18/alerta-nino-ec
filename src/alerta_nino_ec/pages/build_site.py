"""Build self-contained static GitHub Pages site under ``docs/``."""

from __future__ import annotations

import json
import logging
import math
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

from alerta_nino_ec.config import DEFAULT_PATHS, RISK_COLORS, TEST_EVENT_WINDOWS, ProjectPaths

logger = logging.getLogger(__name__)

REPO_URL = "https://github.com/jordanvt18/alerta-nino-ec"
TEMPLATE_PATH = Path(__file__).with_name("template.html")


def _clean_num(val: Any, digits: int = 2) -> float | None:
    """Convert numeric value to rounded finite float or ``None`` for compact JSON."""
    if val is None or pd.isna(val):
        return None
    f = float(val)
    if not math.isfinite(f):
        return None
    return round(f, digits)


def _round_coords(obj: Any, digits: int = 4) -> Any:
    """Recursively round GeoJSON coordinate lists to keep payload compact."""
    if isinstance(obj, float):
        return round(obj, digits)
    if isinstance(obj, list):
        return [_round_coords(item, digits) for item in obj]
    return obj


def _export_compact_geojson(src_path: Path, dst_path: Path) -> int:
    """Export simplified cantons GeoJSON with minimal properties and rounded coords."""
    gdf = gpd.read_file(src_path).to_crs("EPSG:4326")
    keep = [c for c in ("pcode", "canton", "provincia", "region", "geometry") if c in gdf.columns]
    raw_gj: dict[str, Any] = json.loads(gdf[keep].to_json())
    for feat in raw_gj.get("features", []):
        geom = feat.get("geometry")
        if geom and "coordinates" in geom:
            geom["coordinates"] = _round_coords(geom["coordinates"], digits=4)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_text(
        json.dumps(raw_gj, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    return len(raw_gj.get("features", []))


def _build_site_payload(paths: ProjectPaths) -> dict[str, Any]:
    """Assemble compact JSON payload powering the interactive GitHub Pages dashboard."""
    enso_df = pd.read_parquet(paths.enso_parquet).dropna(subset=["date"]).sort_values("date")
    prov_df = pd.read_parquet(paths.precip_provincial_parquet).sort_values(["station_id", "date"])
    op_fc = pd.read_parquet(paths.operational_forecasts_parquet).sort_values(
        ["station_id", "horizon"]
    )
    bt_fc = pd.read_parquet(paths.backtest_predictions_parquet).sort_values(
        ["event_name", "station_id", "horizon", "target_date"]
    )
    risk_op = pd.read_parquet(paths.canton_risk_parquet)
    risk_ev = pd.read_parquet(paths.canton_risk_events_parquet)

    latest_enso = enso_df.dropna(subset=["oni"]).iloc[-1]
    latest_n12 = (
        enso_df.dropna(subset=["nino12_anom"]).iloc[-1]
        if "nino12_anom" in enso_df.columns and enso_df["nino12_anom"].notna().any()
        else latest_enso
    )

    meta: dict[str, Any] = {
        "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "latest_enso_date": pd.to_datetime(latest_enso["date"]).strftime("%Y-%m"),
        "latest_oni": _clean_num(latest_enso.get("oni"), 2),
        "latest_roni": _clean_num(latest_enso.get("roni"), 2),
        "latest_nino12": _clean_num(latest_n12.get("nino12_anom"), 2),
        "oni_phase": str(latest_enso.get("oni_phase", "Neutral")),
        "oni_intensity": str(latest_enso.get("oni_intensity", "Neutral")),
        "origin_date": pd.to_datetime(op_fc["origin_date"]).max().strftime("%Y-%m-%d")
        if not op_fc.empty
        else None,
        "repo_url": REPO_URL,
        "risk_colors": RISK_COLORS,
    }

    enso_payload: dict[str, Any] = {
        "dates": [pd.to_datetime(d).strftime("%Y-%m") for d in enso_df["date"]],
        "oni": [_clean_num(v, 2) for v in enso_df["oni"]],
        "roni": (
            [_clean_num(v, 2) for v in enso_df["roni"]]
            if "roni" in enso_df.columns
            else [None] * len(enso_df)
        ),
        "nino12_anom": (
            [_clean_num(v, 2) for v in enso_df["nino12_anom"]]
            if "nino12_anom" in enso_df.columns
            else [None] * len(enso_df)
        ),
        "nino34_anom": (
            [_clean_num(v, 2) for v in enso_df["nino34_anom"]]
            if "nino34_anom" in enso_df.columns
            else [None] * len(enso_df)
        ),
        "recent_table": [
            {
                "date": pd.to_datetime(r["date"]).strftime("%Y-%m"),
                "oni": _clean_num(r.get("oni"), 2),
                "roni": _clean_num(r.get("roni"), 2),
                "nino12_anom": _clean_num(r.get("nino12_anom"), 2),
                "nino34_anom": _clean_num(r.get("nino34_anom"), 2),
                "oni_phase": str(r.get("oni_phase", "Neutral")),
                "oni_intensity": str(r.get("oni_intensity", "Neutral")),
            }
            for _, r in enso_df.dropna(subset=["oni"]).tail(12).iloc[::-1].iterrows()
        ],
        "test_events": [
            {"name": name, "start": start_s, "end": end_s}
            for name, (start_s, end_s) in TEST_EVENT_WINDOWS.items()
        ],
    }

    # Provinces payload (observed recent 18m + operational 1-6m + historical event backtest)
    provinces_payload: dict[str, Any] = {}
    for pcode, fc_grp in op_fc.groupby("station_id"):
        fc_grp = fc_grp.sort_values("horizon")
        prov_name = str(fc_grp["provincia"].iloc[0])
        region_name = str(fc_grp["region"].iloc[0])
        hist_grp = prov_df[prov_df["station_id"] == pcode].sort_values("date").tail(18)

        bt_dict: dict[str, dict[str, Any]] = {}
        bt_prov = bt_fc[bt_fc["station_id"] == pcode]
        for (ev_name, h_val), sub in bt_prov.groupby(["event_name", "horizon"]):
            sub = sub.sort_values("target_date")
            ev_map = bt_dict.setdefault(str(ev_name), {})
            ev_map[str(int(h_val))] = {
                "dates": [pd.to_datetime(d).strftime("%Y-%m") for d in sub["target_date"]],
                "obs": [_clean_num(v, 1) for v in sub["y_anom_mm"]],
                "ens": [_clean_num(v, 1) for v in sub["pred_ens_mm"]],
                "gb": [_clean_num(v, 1) for v in sub["pred_gb_mm"]],
                "tft": [_clean_num(v, 1) for v in sub["pred_tft_mm"]],
                "pers": [_clean_num(v, 1) for v in sub["pred_pers_mm"]],
            }

        provinces_payload[str(pcode)] = {
            "pcode": str(pcode),
            "provincia": prov_name,
            "region": region_name,
            "obs_dates": [pd.to_datetime(d).strftime("%Y-%m") for d in hist_grp["date"]],
            "obs_mm": [_clean_num(v, 1) for v in hist_grp["precip_mm"]],
            "fc_dates": [pd.to_datetime(d).strftime("%Y-%m") for d in fc_grp["target_date"]],
            "fc_horizons": [int(h) for h in fc_grp["horizon"]],
            "fc_clim": [_clean_num(v, 1) for v in fc_grp["y_clim_mean_mm"]],
            "fc_ens": [_clean_num(v, 1) for v in fc_grp["pred_ens_mm"]],
            "fc_ens_lo": [_clean_num(v, 1) for v in fc_grp["ens_lower_mm"]],
            "fc_ens_hi": [_clean_num(v, 1) for v in fc_grp["ens_upper_mm"]],
            "fc_gb": [_clean_num(v, 1) for v in fc_grp["pred_gb_mm"]],
            "fc_tft": [_clean_num(v, 1) for v in fc_grp["pred_tft_mm"]],
            "fc_pers": [_clean_num(v, 1) for v in fc_grp["pred_pers_mm"]],
            "backtest": bt_dict,
        }

    # Static cantonal metadata
    base_cantons = risk_op.drop_duplicates("pcode").sort_values("pcode")
    cantons_payload: dict[str, dict[str, Any]] = {}
    for _, r in base_cantons.iterrows():
        cantons_payload[str(r["pcode"])] = {
            "pcode": str(r["pcode"]),
            "canton": str(r["canton"]),
            "prov_pcode": str(r["prov_pcode"]),
            "provincia": str(r["provincia"]),
            "region": str(r["region"]),
            "population_2022": int(round(float(r["population_2022"]))),
            "pop_density_hab_km2": _clean_num(r["pop_density_hab_km2"], 1),
            "elevation_mean_m": _clean_num(r["elevation_mean_m"], 0),
            "lowland_score": _clean_num(r["lowland_score"], 1),
            "density_score": _clean_num(r["density_score"], 1),
            "exposure_score": _clean_num(r["exposure_score"], 1),
            "canton_wet_ratio": _clean_num(r["canton_wet_ratio"], 3),
        }

    def _pack_risk_record(row: pd.Series) -> list[Any]:
        # Compact positional array: [risk, level, hazard, anom_mm, anom_pct, fc_mm, clim_mm, lbl]
        return [
            _clean_num(row["risk_index"], 1),
            str(row["alert_level"]),
            _clean_num(row["hazard_score"], 1),
            _clean_num(row["forecast_anom_mm"], 1),
            _clean_num(row["forecast_anom_pct"], 1),
            _clean_num(row["forecast_precip_mm"], 1),
            _clean_num(row["clim_mean_mm"], 1),
            str(row["target_label"]),
        ]

    risk_operational: dict[str, dict[str, dict[str, list[Any]]]] = {}
    for (model_name, period_key), grp in risk_op.groupby(["model", "period_key"]):
        m_dict = risk_operational.setdefault(str(model_name), {})
        m_dict[str(period_key)] = {str(r["pcode"]): _pack_risk_record(r) for _, r in grp.iterrows()}

    risk_events: dict[str, dict[str, dict[str, list[Any]]]] = {}
    for (ev_name, model_name), grp in risk_ev.groupby(["period_key", "model"]):
        e_dict = risk_events.setdefault(str(ev_name), {})
        e_dict[str(model_name)] = {str(r["pcode"]): _pack_risk_record(r) for _, r in grp.iterrows()}

    metrics_path = paths.reports / "event_validation_metrics.parquet"
    metrics_payload: dict[str, list[dict[str, Any]]] = {}
    if metrics_path.exists():
        m_df = pd.read_parquet(metrics_path)
        for slice_type, grp in m_df.groupby("slice_type"):
            metrics_payload[str(slice_type)] = [
                {
                    "slice_value": str(r["slice_value"]),
                    "model": str(r["model"]),
                    "n_samples": int(r["n_samples"]),
                    "mae_mm": _clean_num(r["mae_mm"], 2),
                    "rmse_mm": _clean_num(r["rmse_mm"], 2),
                    "skill_score_mae": _clean_num(r["skill_score_mae"], 4),
                    "skill_score_rmse": _clean_num(r["skill_score_rmse"], 4),
                    "pearson_r": _clean_num(r["pearson_r"], 4),
                    "wet_extreme_hit_rate": _clean_num(r["wet_extreme_hit_rate"], 4),
                }
                for _, r in grp.iterrows()
            ]

    bench_path = paths.reports / "benchmark_pandas_vs_polars.json"
    benchmark_payload = (
        json.loads(bench_path.read_text(encoding="utf-8")) if bench_path.exists() else {}
    )
    xval_path = paths.reports / "inamhi_vs_chirps_validation.json"
    xval_payload = json.loads(xval_path.read_text(encoding="utf-8")) if xval_path.exists() else {}

    manifest_rows: list[dict[str, Any]] = []
    if paths.manifest_file.exists():
        manifest_raw = json.loads(paths.manifest_file.read_text(encoding="utf-8"))
        for key, entry in manifest_raw.get("datasets", {}).items():
            manifest_rows.append(
                {
                    "dataset": str(key),
                    "provider": str(entry.get("provider", "")),
                    "downloaded_at_utc": str(entry.get("downloaded_at_utc", ""))[:19],
                    "size_kb": round(float(entry.get("size_bytes", 0)) / 1024.0, 1),
                    "sha256_prefix": str(entry.get("sha256") or "")[:12],
                }
            )

    return {
        "meta": meta,
        "enso": enso_payload,
        "provinces": provinces_payload,
        "cantons": cantons_payload,
        "risk_operational": risk_operational,
        "risk_events": risk_events,
        "metrics": metrics_payload,
        "benchmark": benchmark_payload,
        "xval": xval_payload,
        "manifest": manifest_rows,
    }


def build_github_pages(
    paths: ProjectPaths = DEFAULT_PATHS,
    output_dir: Path | None = None,
) -> Path:
    """Generate static GitHub Pages bundle (HTML, GeoJSON, JSON data, sample PDF).

    Args:
        paths: Project filesystem paths container containing processed artifacts.
        output_dir: Optional override directory (defaults to ``paths.root / "docs"``).

    Returns:
        Path to generated ``index.html``.
    """
    docs_dir = output_dir or (paths.root / "docs")
    data_dir = docs_dir / "data"
    reports_dir = docs_dir / "reports"
    data_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")

    geojson_dst = data_dir / "ecuador_cantons.geojson"
    n_features = _export_compact_geojson(paths.cantons_geojson, geojson_dst)

    payload = _build_site_payload(paths)
    site_json_path = data_dir / "site_data.json"
    site_json_path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    sample_pdf_src = paths.reports / "sample_canton_report_guayaquil.pdf"
    if sample_pdf_src.exists():
        shutil.copy2(sample_pdf_src, reports_dir / "alerta_nino_guayaquil.pdf")

    index_html = TEMPLATE_PATH.read_text(encoding="utf-8")
    index_path = docs_dir / "index.html"
    index_path.write_text(index_html, encoding="utf-8")

    logger.info(
        "Built GitHub Pages site at %s (%d GeoJSON features, site_data=%.1f KB, geojson=%.1f KB)",
        docs_dir,
        n_features,
        site_json_path.stat().st_size / 1024.0,
        geojson_dst.stat().st_size / 1024.0,
    )
    return index_path
