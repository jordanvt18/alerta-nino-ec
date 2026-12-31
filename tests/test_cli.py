from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from alerta_nino_ec import cli
from alerta_nino_ec.config import ProjectPaths


def test_cli_parser_and_dispatch(monkeypatch: Any) -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["train", "--device", "cpu", "--epochs", "5"])
    assert args.command == "train"
    assert args.device == "cpu"
    assert args.epochs == 5

    called: list[str] = []
    monkeypatch.setattr(cli, "fetch_and_process_enso", lambda *_a, **_k: called.append("enso"))
    monkeypatch.setattr(
        cli, "fetch_and_process_boundaries", lambda *_a, **_k: called.append("boundaries")
    )
    monkeypatch.setattr(
        cli, "fetch_and_process_precipitation", lambda *_a, **_k: called.append("precip")
    )
    monkeypatch.setattr(
        cli, "fetch_and_process_exposure", lambda *_a, **_k: called.append("exposure")
    )
    monkeypatch.setattr(cli, "run_and_save_benchmarks", lambda *_a, **_k: called.append("bench"))
    monkeypatch.setattr(cli, "train_and_evaluate_all", lambda *_a, **_k: called.append("train"))
    monkeypatch.setattr(
        cli, "compute_and_save_cantonal_risk", lambda *_a, **_k: called.append("risk")
    )
    monkeypatch.setattr(cli, "_generate_sample_pdf", lambda *_a, **_k: called.append("pdf"))
    monkeypatch.setattr(cli, "build_github_pages", lambda *_a, **_k: called.append("pages"))

    assert cli.main(["fetch-all"]) == 0
    assert called == ["enso", "boundaries", "precip", "exposure"]

    called.clear()
    assert cli.main(["run-all", "--epochs", "2", "--repeats", "1"]) == 0
    assert called == [
        "enso",
        "boundaries",
        "precip",
        "exposure",
        "bench",
        "train",
        "risk",
        "pdf",
        "pages",
    ]


def test_generate_sample_pdf_temp_paths(tmp_path: Path, monkeypatch: Any) -> None:
    paths = ProjectPaths(
        root=tmp_path,
        data_raw=tmp_path / "data" / "raw",
        data_processed=tmp_path / "data" / "processed",
        data_manifests=tmp_path / "data" / "manifests",
        models=tmp_path / "models",
        reports=tmp_path / "reports",
    )
    paths.ensure_dirs()
    monkeypatch.setattr(cli, "DEFAULT_PATHS", paths)

    pd.DataFrame(
        [
            {
                "pcode": "EC0901",
                "canton": "Guayaquil",
                "prov_pcode": "EC09",
                "provincia": "Guayas",
                "region": "Costa",
                "period_key": "peak_1_3m",
                "target_label": "Pico 1–3m",
                "model": "Ensemble (GB + TFT)",
                "risk_index": 70.0,
                "alert_level": "Naranja",
                "population_2022": 2_746_403.0,
                "pop_density_hab_km2": 620.0,
                "elevation_mean_m": 18.0,
                "forecast_anom_mm": 110.0,
                "forecast_anom_pct": 50.0,
                "forecast_precip_mm": 330.0,
                "clim_mean_mm": 220.0,
                "oni": 2.5,
                "roni": 2.0,
                "nino12_anom": 4.2,
                "canton_wet_ratio": 1.0,
                "hazard_score": 72.0,
                "lowland_score": 92.0,
                "density_score": 75.0,
                "exposure_score": 84.0,
            }
        ]
    ).to_parquet(paths.canton_risk_parquet, index=False)

    pd.DataFrame(
        {
            "station_id": ["EC09"] * 6,
            "horizon": [1, 2, 3, 4, 5, 6],
            "target_date": pd.date_range("2026-12-01", periods=6, freq="MS"),
            "y_clim_mean_mm": [80.0, 200.0, 240.0, 220.0, 140.0, 40.0],
            "pred_ens_mm": [30.0, 80.0, 100.0, 80.0, 30.0, 10.0],
        }
    ).to_parquet(paths.operational_forecasts_parquet, index=False)

    pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=36, freq="MS"),
            "oni": [0.5] * 36,
            "roni": [0.4] * 36,
            "nino12_anom": [1.0] * 36,
        }
    ).to_parquet(paths.enso_parquet, index=False)

    cli._generate_sample_pdf("EC0901")
    out_pdf = paths.reports / "sample_canton_report_guayaquil.pdf"
    assert out_pdf.exists()
    assert out_pdf.read_bytes().startswith(b"%PDF-")


def test_cli_update_live_command(tmp_path: Path, monkeypatch: Any) -> None:
    paths = ProjectPaths(
        root=tmp_path,
        data_raw=tmp_path / "data" / "raw",
        data_processed=tmp_path / "data" / "processed",
        data_manifests=tmp_path / "data" / "manifests",
        models=tmp_path / "models",
        reports=tmp_path / "reports",
    )
    paths.ensure_dirs()
    monkeypatch.setattr(cli, "DEFAULT_PATHS", paths)

    calls: list[tuple[str, bool | None]] = []
    monkeypatch.setattr(
        cli,
        "fetch_and_process_enso",
        lambda _p, force_download=False: calls.append(("enso", force_download)),
    )
    monkeypatch.setattr(
        cli,
        "fetch_and_process_boundaries",
        lambda _p, force_download=False: calls.append(("boundaries", force_download)),
    )
    monkeypatch.setattr(
        cli,
        "fetch_and_process_precipitation",
        lambda _p, force_download=False: calls.append(("precip", force_download)),
    )
    monkeypatch.setattr(
        cli,
        "fetch_and_process_exposure",
        lambda _p, force_download=False: calls.append(("exposure", force_download)),
    )
    monkeypatch.setattr(
        cli,
        "train_and_evaluate_all",
        lambda *_a, **_k: calls.append(("train", None)),
    )
    monkeypatch.setattr(
        cli,
        "compute_and_save_cantonal_risk",
        lambda *_a, **_k: calls.append(("risk", None)),
    )
    monkeypatch.setattr(
        cli,
        "_generate_sample_pdf",
        lambda *_a, **_k: calls.append(("pdf", None)),
    )
    monkeypatch.setattr(
        cli,
        "build_github_pages",
        lambda *_a, **_k: calls.append(("pages", None)),
    )

    # First run with no cached static files downloads boundaries and exposure
    assert cli.main(["update-live", "--epochs", "2"]) == 0
    assert calls == [
        ("enso", True),
        ("boundaries", False),
        ("precip", True),
        ("exposure", False),
        ("train", None),
        ("risk", None),
        ("pdf", None),
        ("pages", None),
    ]

    # Second run with cached static files skips boundaries and exposure
    paths.cantons_geojson.write_text("{}", encoding="utf-8")
    paths.canton_exposure_parquet.write_bytes(b"cached")
    calls.clear()
    assert cli.main(["update-live", "--epochs", "2"]) == 0
    assert calls == [
        ("enso", True),
        ("precip", True),
        ("train", None),
        ("risk", None),
        ("pdf", None),
        ("pages", None),
    ]


def test_cli_validate_chirps_v3_non_destructive(tmp_path: Path, monkeypatch: Any) -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["validate-chirps-v3", "--snapshot-only", "--snapshot-tag", "t1"])
    assert args.command == "validate-chirps-v3"
    assert args.snapshot_only is True
    assert args.snapshot_tag == "t1"

    paths = ProjectPaths(
        root=tmp_path,
        data_raw=tmp_path / "data" / "raw",
        data_processed=tmp_path / "data" / "processed",
        data_manifests=tmp_path / "data" / "manifests",
        models=tmp_path / "models",
        reports=tmp_path / "reports",
    )
    paths.ensure_dirs()
    (paths.data_raw / "chirps").mkdir(parents=True, exist_ok=True)
    (paths.data_raw / "chirps" / "ecu-rainfall-subnat-full.csv").write_text("a,b\n1,2\n")
    df = pd.DataFrame({"station_id": ["EC09"], "precip_mm": [10.0]})
    df.to_parquet(paths.precip_provincial_parquet, index=False)
    df.to_parquet(paths.precip_cantonal_parquet, index=False)
    df.to_parquet(paths.climatology_parquet, index=False)
    df.to_parquet(paths.reports / "event_validation_metrics.parquet", index=False)
    paths.manifest_file.write_text('{"schema_version":"1.0","datasets":{}}', encoding="utf-8")
    monkeypatch.setattr(cli, "DEFAULT_PATHS", paths)

    before_bytes = paths.precip_provincial_parquet.read_bytes()
    assert cli.main(["validate-chirps-v3", "--snapshot-only", "--snapshot-tag", "t1"]) == 0
    assert paths.precip_provincial_parquet.read_bytes() == before_bytes
    assert (paths.chirps_v2_snapshot_dir / "t1" / "snapshot_manifest.json").exists()


def test_cli_ingest_chirps_v3_parser() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(
        [
            "ingest-chirps-v3",
            "--source",
            "cog",
            "--pilot",
            "--max-workers",
            "4",
            "--no-verify-parity",
            "--skip-backtest",
            "--snapshot-tag",
            "pre_v3_baseline_18b8a43",
        ]
    )
    assert args.command == "ingest-chirps-v3"
    assert args.source == "cog"
    assert args.pilot is True
    assert args.max_workers == 4
    assert args.no_verify_parity is True
    assert args.skip_backtest is True
    assert args.snapshot_tag == "pre_v3_baseline_18b8a43"
