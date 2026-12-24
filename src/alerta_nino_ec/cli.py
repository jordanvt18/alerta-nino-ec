"""Command-line interface orchestrating Alerta Niño EC pipelines."""

from __future__ import annotations

import argparse
import logging

import pandas as pd

from alerta_nino_ec.benchmarks.pandas_vs_polars import run_and_save_benchmarks
from alerta_nino_ec.config import DEFAULT_PATHS
from alerta_nino_ec.data.boundaries import fetch_and_process_boundaries
from alerta_nino_ec.data.exposure import fetch_and_process_exposure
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
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    args = build_parser().parse_args(argv)
    DEFAULT_PATHS.ensure_dirs()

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
