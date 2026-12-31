"""Command-line interface orchestrating Alerta Niño EC pipelines."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd

from alerta_nino_ec.benchmarks.pandas_vs_polars import run_and_save_benchmarks
from alerta_nino_ec.config import DEFAULT_PATHS
from alerta_nino_ec.data.boundaries import fetch_and_process_boundaries
from alerta_nino_ec.data.chirps_v3_ingest import ingest_chirps_v3_staging
from alerta_nino_ec.data.chirps_v3_migration import (
    compare_backtest_skill_v2_vs_v3,
    compare_chirps_v2_vs_v3,
    evaluate_cutover_readiness,
    evaluate_data_freshness,
    preserve_chirps_v2_snapshot,
    run_parallel_v3_backtest_and_preview,
    standardize_chirps_v3_table,
)
from alerta_nino_ec.data.exposure import fetch_and_process_exposure
from alerta_nino_ec.data.manifest import sha256_file
from alerta_nino_ec.data.noaa_enso import fetch_and_process_enso
from alerta_nino_ec.data.precipitation import fetch_and_process_precipitation
from alerta_nino_ec.models.evaluation import train_and_evaluate_all
from alerta_nino_ec.pages.build_site import build_github_pages
from alerta_nino_ec.reports.pdf_generator import generate_canton_pdf_report
from alerta_nino_ec.risk.composite_index import compute_and_save_cantonal_risk


def _generate_sample_pdf(canton_pcode: str = "EC0901") -> None:
    """Write a sample executive PDF bulletin (defaults to Guayaquil EC0901)."""
    risk_df = pd.read_parquet(DEFAULT_PATHS.canton_risk_parquet)
    op_fc = pd.read_parquet(DEFAULT_PATHS.operational_forecasts_parquet)
    enso_df = pd.read_parquet(DEFAULT_PATHS.enso_parquet)

    sub = risk_df[
        (risk_df["pcode"] == canton_pcode)
        & (risk_df["model"] == "Ensemble (GB + TFT)")
        & (risk_df["period_key"] == "peak_1_3m")
    ]
    if sub.empty:
        sub = risk_df[
            (risk_df["model"] == "Ensemble (GB + TFT)") & (risk_df["period_key"] == "peak_1_3m")
        ].sort_values("risk_index", ascending=False)
    row = sub.iloc[0]
    prov_fc = op_fc[op_fc["station_id"] == row["prov_pcode"]].copy()
    pdf_bytes = generate_canton_pdf_report(row, prov_fc, enso_df, model_col="pred_ens_mm")
    out_path = DEFAULT_PATHS.reports / "sample_canton_report_guayaquil.pdf"
    out_path.write_bytes(pdf_bytes)
    logging.getLogger(__name__).info(
        "Generated sample PDF (%d bytes) -> %s", len(pdf_bytes), out_path
    )


def _verify_staging_checksums(staging_dir: Path) -> bool:
    """Verify SHA-256 digests recorded in ``staging_manifest.json``."""
    manifest_file = staging_dir / "staging_manifest.json"
    if not manifest_file.exists():
        return False
    saved = json.loads(manifest_file.read_text(encoding="utf-8"))
    hashes: dict[str, str] = saved.get("files_sha256", {})
    if not hashes:
        return False
    for fname, expected in hashes.items():
        fpath = staging_dir / fname
        if not fpath.exists() or sha256_file(fpath) != expected:
            return False
    return True


def build_parser() -> argparse.ArgumentParser:
    """Build top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="alerta-nino",
        description="Alerta Niño EC — El Niño early warning pipeline for Ecuador.",
    )
    parser.add_argument(
        "command",
        choices=[
            "fetch-all",
            "update-live",
            "benchmark",
            "train",
            "risk",
            "sample-pdf",
            "build-pages",
            "validate-chirps-v3",
            "ingest-chirps-v3",
            "run-all",
        ],
        help="Pipeline stage to execute.",
    )
    parser.add_argument("--force", action="store_true", help="Force re-download of raw files.")
    parser.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    parser.add_argument("--epochs", type=int, default=60, help="Max epochs for TFT-LSTM.")
    parser.add_argument("--repeats", type=int, default=5, help="Benchmark repetitions.")
    parser.add_argument(
        "--preserve-timestamp",
        action="store_true",
        help="Keep existing meta.generated_at_utc when rebuilding docs/data/site_data.json.",
    )
    parser.add_argument(
        "--snapshot-only",
        action="store_true",
        help="Only preserve/verify the CHIRPS v2 baseline snapshot (no v3 comparison).",
    )
    parser.add_argument(
        "--snapshot-tag",
        default="pre_v3_baseline",
        help="Snapshot tag under data/snapshots/chirps_v2_baseline/.",
    )
    parser.add_argument("--source", default="cog", choices=["cog", "latam"])
    parser.add_argument("--pilot", action="store_true", help="Run pilot subset of months only.")
    parser.add_argument("--max-workers", type=int, default=6, help="Parallel HTTP workers.")
    parser.add_argument("--no-verify-parity", action="store_true")
    parser.add_argument("--skip-backtest", action="store_true")
    parser.add_argument("--no-preview", action="store_true")
    parser.add_argument("--v3-prov-parquet", type=Path, default=None)
    parser.add_argument("--v3-cant-parquet", type=Path, default=None)
    parser.add_argument("--v3-metrics-parquet", type=Path, default=None)
    parser.add_argument("--out-report", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    args = build_parser().parse_args(argv)
    DEFAULT_PATHS.ensure_dirs()

    if args.command == "ingest-chirps-v3":
        snap_dir = DEFAULT_PATHS.chirps_v2_snapshot_dir / args.snapshot_tag
        snap_info = preserve_chirps_v2_snapshot(
            DEFAULT_PATHS,
            snapshot_tag=args.snapshot_tag,
            verify_only=snap_dir.exists(),
        )
        staging_manifest = ingest_chirps_v3_staging(
            DEFAULT_PATHS,
            source=args.source,
            pilot=args.pilot,
            max_workers=args.max_workers,
            verify_parity=not args.no_verify_parity,
            check_prelim=True,
            fetch_diagnostics=True,
        )
        bt_result: dict[str, Any] | None = None
        v3_metrics_path: Path | None = None
        if not args.pilot and not args.skip_backtest:
            dev = "cpu" if args.device == "auto" else args.device
            bt_result = run_parallel_v3_backtest_and_preview(
                DEFAULT_PATHS,
                max_epochs=args.epochs,
                device=dev,
                build_preview=not args.no_preview,
            )
            v3_metrics_path = Path(bt_result["v3_metrics_parquet"])

        v2_prov = pd.read_parquet(DEFAULT_PATHS.precip_provincial_parquet)
        v3_prov = standardize_chirps_v3_table(
            pd.read_parquet(DEFAULT_PATHS.chirps_v3_provincial_parquet), adm_level=1
        )
        v2_cant = pd.read_parquet(DEFAULT_PATHS.precip_cantonal_parquet)
        v3_cant = standardize_chirps_v3_table(
            pd.read_parquet(DEFAULT_PATHS.chirps_v3_cantonal_parquet), adm_level=2
        )
        stations = (
            pd.read_parquet(DEFAULT_PATHS.inamhi_ghcn_parquet)
            if DEFAULT_PATHS.inamhi_ghcn_parquet.exists()
            else None
        )
        comparison = compare_chirps_v2_vs_v3(
            v2_prov, v3_prov, v2_cant=v2_cant, v3_cant=v3_cant, stations_monthly=stations
        )
        v2_metrics_path = DEFAULT_PATHS.reports / "event_validation_metrics.parquet"
        bt_delta = (
            compare_backtest_skill_v2_vs_v3(
                pd.read_parquet(v2_metrics_path), pd.read_parquet(v3_metrics_path)
            )
            if v3_metrics_path is not None and v3_metrics_path.exists()
            else {}
        )
        v3_max = v3_prov["date"].max().strftime("%Y-%m-%d")
        fresh = evaluate_data_freshness(
            enso_obs_date=None,
            chirps_obs_date=v3_max,
            forecast_origin_date=None,
            generated_at_utc=None,
            chirps_is_preliminary=bool(staging_manifest.get("latest_is_preliminary")),
        )
        checksums_ok = _verify_staging_checksums(DEFAULT_PATHS.chirps_v3_staging_dir)
        report = evaluate_cutover_readiness(
            comparison,
            bt_delta,
            snap_info,
            fresh.feeds["chirps"],
            checksum_verified=checksums_ok,
        )
        full_payload = report.to_dict()
        full_payload["staging_manifest"] = staging_manifest
        full_payload["interval_diagnostics"] = (
            {
                "v2": bt_result["intervals_v2"],
                "v3": bt_result["intervals_v3"],
            }
            if bt_result is not None
            else None
        )
        full_payload["preview_dir"] = bt_result["preview_dir"] if bt_result else None
        full_payload["v3_train_summary"] = (
            {
                k: v
                for k, v in bt_result["train_summary"].items()
                if k not in ("overall_metrics", "costa_metrics")
            }
            if bt_result is not None
            else None
        )
        out_path = args.out_report or DEFAULT_PATHS.chirps_v3_validation_report
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(full_payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        logging.getLogger(__name__).info(
            "CHIRPS v3.0 staging run finished -> %s (months=%d, ready=%s, blockers=%s)",
            out_path,
            staging_manifest["months_processed"],
            report.ready_for_cutover,
            list(report.blocking_failures),
        )
        return 0 if (args.pilot or report.ready_for_cutover) else 2

    if args.command == "validate-chirps-v3":
        snap_dir = DEFAULT_PATHS.chirps_v2_snapshot_dir / args.snapshot_tag
        snap_info = preserve_chirps_v2_snapshot(
            DEFAULT_PATHS,
            snapshot_tag=args.snapshot_tag,
            verify_only=snap_dir.exists(),
        )
        if args.snapshot_only:
            logging.getLogger(__name__).info(
                "CHIRPS v2 snapshot verified (%s): %s",
                args.snapshot_tag,
                snap_info["snapshot_sha256"][:12],
            )
            return 0

        v3_prov_path = args.v3_prov_parquet or DEFAULT_PATHS.chirps_v3_provincial_parquet
        v3_cant_path = args.v3_cant_parquet or DEFAULT_PATHS.chirps_v3_cantonal_parquet
        v2_prov = pd.read_parquet(DEFAULT_PATHS.precip_provincial_parquet)
        v3_prov = standardize_chirps_v3_table(pd.read_parquet(v3_prov_path), adm_level=1)
        v2_cant = (
            pd.read_parquet(DEFAULT_PATHS.precip_cantonal_parquet)
            if DEFAULT_PATHS.precip_cantonal_parquet.exists()
            else None
        )
        v3_cant = (
            standardize_chirps_v3_table(pd.read_parquet(v3_cant_path), adm_level=2)
            if v3_cant_path.exists()
            else None
        )
        stations = (
            pd.read_parquet(DEFAULT_PATHS.inamhi_ghcn_parquet)
            if DEFAULT_PATHS.inamhi_ghcn_parquet.exists()
            else None
        )
        comparison = compare_chirps_v2_vs_v3(
            v2_prov, v3_prov, v2_cant=v2_cant, v3_cant=v3_cant, stations_monthly=stations
        )
        v2_metrics_path = DEFAULT_PATHS.reports / "event_validation_metrics.parquet"
        bt_delta = (
            compare_backtest_skill_v2_vs_v3(
                pd.read_parquet(v2_metrics_path), pd.read_parquet(args.v3_metrics_parquet)
            )
            if args.v3_metrics_parquet and args.v3_metrics_parquet.exists()
            else {}
        )
        v3_max = v3_prov["date"].max().strftime("%Y-%m-%d")
        fresh = evaluate_data_freshness(
            enso_obs_date=None,
            chirps_obs_date=v3_max,
            forecast_origin_date=None,
            generated_at_utc=None,
            chirps_is_preliminary=bool((v3_prov["version"] == "prelim").any()),
        )
        checksums_ok = _verify_staging_checksums(v3_prov_path.parent)
        report = evaluate_cutover_readiness(
            comparison,
            bt_delta,
            snap_info,
            fresh.feeds["chirps"],
            checksum_verified=checksums_ok,
        )
        out_path = args.out_report or DEFAULT_PATHS.chirps_v3_validation_report
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
        logging.getLogger(__name__).info(
            "CHIRPS v3 validation report written -> %s (ready=%s, blockers=%s)",
            out_path,
            report.ready_for_cutover,
            list(report.blocking_failures),
        )
        return 0 if report.ready_for_cutover else 1

    if args.command == "update-live":
        # Scheduled refresh: force dynamic climate feeds; reuse static boundaries/DEM when cached
        fetch_and_process_enso(DEFAULT_PATHS, force_download=True)
        if not DEFAULT_PATHS.cantons_geojson.exists():
            fetch_and_process_boundaries(DEFAULT_PATHS, force_download=False)
        fetch_and_process_precipitation(DEFAULT_PATHS, force_download=True)
        if not DEFAULT_PATHS.canton_exposure_parquet.exists():
            fetch_and_process_exposure(DEFAULT_PATHS, force_download=False)
        train_and_evaluate_all(DEFAULT_PATHS, max_epochs=args.epochs, device=args.device)
        compute_and_save_cantonal_risk(DEFAULT_PATHS)
        _generate_sample_pdf("EC0901")
        build_github_pages(DEFAULT_PATHS)
        return 0

    if args.command in ("fetch-all", "run-all"):
        fetch_and_process_enso(DEFAULT_PATHS, force_download=args.force)
        fetch_and_process_boundaries(DEFAULT_PATHS, force_download=args.force)
        fetch_and_process_precipitation(DEFAULT_PATHS, force_download=args.force)
        fetch_and_process_exposure(DEFAULT_PATHS, force_download=args.force)

    if args.command in ("benchmark", "run-all"):
        run_and_save_benchmarks(DEFAULT_PATHS, warmup=1, repeats=args.repeats)

    if args.command in ("train", "run-all"):
        train_and_evaluate_all(DEFAULT_PATHS, max_epochs=args.epochs, device=args.device)

    if args.command in ("risk", "run-all"):
        compute_and_save_cantonal_risk(DEFAULT_PATHS)

    if args.command in ("sample-pdf", "run-all"):
        _generate_sample_pdf("EC0901")

    if args.command in ("build-pages", "run-all"):
        build_github_pages(DEFAULT_PATHS, preserve_timestamp=args.preserve_timestamp)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
