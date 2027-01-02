from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from alerta_nino_ec.config import ECUADOR_PROVINCES, ProjectPaths
from alerta_nino_ec.data.chirps_v3_migration import (
    compare_backtest_skill_v2_vs_v3,
    compare_chirps_v2_vs_v3,
    evaluate_cutover_readiness,
    evaluate_data_freshness,
    preserve_chirps_v2_snapshot,
    standardize_chirps_v3_table,
)
from alerta_nino_ec.data.manifest import load_manifest, sha256_file, update_manifest


def _make_tmp_paths(tmp_path: Path) -> ProjectPaths:
    paths = ProjectPaths(
        root=tmp_path,
        data_raw=tmp_path / "data" / "raw",
        data_processed=tmp_path / "data" / "processed",
        data_manifests=tmp_path / "data" / "manifests",
        models=tmp_path / "models",
        reports=tmp_path / "reports",
    )
    paths.ensure_dirs()
    return paths


def _build_24_prov_panel(
    start: str = "1981-01-01",
    end: str = "2026-11-01",
    scale_factor: float = 1.0,
    seed: int = 42,
    noise_std: float = 0.0,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start, end, freq="MS")
    rows: list[dict[str, object]] = []
    for pcode, (prov_name, region) in ECUADOR_PROVINCES.items():
        base = {"Costa": 120.0, "Sierra": 90.0, "Amazonía": 240.0, "Insular": 45.0}[region]
        for d in dates:
            seasonal = 1.0 + 0.45 * np.sin(2.0 * np.pi * (d.month - 1) / 12.0)
            enso_boost = (
                1.8
                if (
                    (pd.Timestamp("1997-11-01") <= d <= pd.Timestamp("1998-05-01"))
                    or (pd.Timestamp("2023-11-01") <= d <= pd.Timestamp("2024-04-01"))
                )
                else 1.0
            )
            val = max(
                0.0,
                base * seasonal * enso_boost * scale_factor + rng.normal(0.0, max(noise_std, 0.5)),
            )
            rows.append(
                {
                    "station_id": pcode,
                    "provincia": prov_name,
                    "region": region,
                    "date": d,
                    "year": int(d.year),
                    "month": int(d.month),
                    "precip_mm": float(val),
                    "version": "prelim" if d == dates[-1] else "final",
                    "source": "CHIRPS-v2-HDX",
                }
            )
    return pd.DataFrame(rows)


def _build_metrics_df(
    overall_skill: float = 0.063,
    costa_skill: float = 0.085,
    costa97_r: float = 0.701,
    hit_rate: float = 0.836,
) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "slice_type": "overall",
                "slice_value": "Todos",
                "model": "Ensemble (GB + TFT)",
                "skill_score_mae": overall_skill,
                "skill_score_rmse": 0.152,
                "pearson_r": 0.527,
                "wet_extreme_hit_rate": hit_rate,
            },
            {
                "slice_type": "region",
                "slice_value": "Costa",
                "model": "Ensemble (GB + TFT)",
                "skill_score_mae": costa_skill,
                "skill_score_rmse": 0.180,
                "pearson_r": 0.480,
                "wet_extreme_hit_rate": 0.826,
            },
            {
                "slice_type": "costa_event",
                "slice_value": "Costa 1997-98",
                "model": "Ensemble (GB + TFT)",
                "skill_score_mae": 0.461,
                "skill_score_rmse": 0.388,
                "pearson_r": costa97_r,
                "wet_extreme_hit_rate": 0.835,
            },
        ]
    )


def test_preserve_chirps_v2_snapshot_immutable_and_verified(tmp_path: Path) -> None:
    paths = _make_tmp_paths(tmp_path)
    raw_dir = paths.data_raw / "chirps"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_csv = raw_dir / "ecu-rainfall-subnat-full.csv"
    raw_csv.write_text("adm_level,PCODE,date,rfh,version\n1,EC09,2026-11-01,42.0,prelim\n")

    df = pd.DataFrame({"station_id": ["EC09"], "precip_mm": [42.0]})
    df.to_parquet(paths.precip_provincial_parquet, index=False)
    df.to_parquet(paths.precip_cantonal_parquet, index=False)
    df.to_parquet(paths.climatology_parquet, index=False)
    df.to_parquet(paths.reports / "event_validation_metrics.parquet", index=False)
    paths.manifest_file.write_text(
        json.dumps({"schema_version": "1.0", "datasets": {}}), encoding="utf-8"
    )

    orig_sha = sha256_file(paths.precip_provincial_parquet)
    snap = preserve_chirps_v2_snapshot(paths, snapshot_tag="pre_v3_baseline")

    assert snap["snapshot_preserved"] is True
    assert len(snap["snapshot_sha256"]) == 64
    snap_dir = paths.chirps_v2_snapshot_dir / "pre_v3_baseline"
    assert (snap_dir / "snapshot_manifest.json").exists()
    assert sha256_file(snap_dir / "precipitation_provincial_monthly.parquet") == orig_sha
    # Operational files remain intact
    assert sha256_file(paths.precip_provincial_parquet) == orig_sha

    # Duplicate tag must refuse overwrite
    with pytest.raises(FileExistsError):
        preserve_chirps_v2_snapshot(paths, snapshot_tag="pre_v3_baseline")

    # Corrupted snapshot raises when checksum verification fails
    (snap_dir / "precipitation_provincial_monthly.parquet").write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="SHA-256"):
        preserve_chirps_v2_snapshot(paths, snapshot_tag="pre_v3_baseline", verify_only=True)


def test_evaluate_data_freshness_fresh_stale_missing_and_eol() -> None:
    ref_fresh = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    rep = evaluate_data_freshness(
        enso_obs_date="2026-10-01",
        chirps_obs_date="2026-11-01",
        forecast_origin_date="2026-11-01",
        generated_at_utc="2026-12-24 03:16 UTC",
        official_alerts_checked_at_utc=None,
        chirps_is_preliminary=True,
        reference_utc=ref_fresh,
    )
    assert rep.feeds["enso"].status == "fresh"
    assert rep.feeds["chirps"].status == "fresh"
    assert rep.feeds["chirps"].is_preliminary is True
    assert rep.feeds["forecast_origin"].status == "fresh"
    assert rep.feeds["site_generation"].status == "fresh"
    assert rep.feeds["official_alerts"].status == "missing"
    assert rep.days_to_chirps_v2_eol == 7
    assert rep.eol_warning_active is True
    assert rep.overall_status == "fresh"

    ref_stale = datetime(2027, 2, 20, 12, 0, tzinfo=UTC)
    rep_stale = evaluate_data_freshness(
        enso_obs_date="2026-10-01",
        chirps_obs_date="2026-11-01",
        forecast_origin_date=None,
        generated_at_utc="2026-12-24 03:16 UTC",
        official_alerts_checked_at_utc=None,
        chirps_is_preliminary=False,
        reference_utc=ref_stale,
    )
    assert rep_stale.feeds["enso"].status == "stale"
    assert rep_stale.feeds["chirps"].status == "stale"
    assert rep_stale.feeds["site_generation"].status == "stale"
    assert rep_stale.feeds["forecast_origin"].status == "missing"
    assert "chirps" in rep_stale.stale_feeds
    assert "forecast_origin" in rep_stale.missing_feeds
    assert rep_stale.overall_status == "stale"
    assert rep_stale.days_to_chirps_v2_eol < 0
    assert rep_stale.eol_warning_active is True


def test_compare_chirps_v2_vs_v3_regional_bias_climatology_and_anomalies() -> None:
    v2_prov = _build_24_prov_panel(scale_factor=1.0, seed=10, noise_std=2.0)
    # Simulate Legates-Willmott +15% uplift with preserved temporal variability
    v3_prov = v2_prov.copy()
    v3_prov["precip_mm"] = v3_prov["precip_mm"] * 1.15
    v3_prov = standardize_chirps_v3_table(v3_prov, adm_level=1)
    assert (v3_prov["dataset_version"] == "chirps-v3.0").all()

    stations = pd.DataFrame(
        {
            "station_id": ["EC000000001"] * 24,
            "station_name": ["Estacion Guayas"] * 24,
            "prov_pcode": ["EC09"] * 24,
            "date": pd.date_range("2020-01-01", periods=24, freq="MS"),
            "precip_mm": v2_prov.loc[
                (v2_prov["station_id"] == "EC09")
                & (v2_prov["date"].between("2020-01-01", "2021-12-01")),
                "precip_mm",
            ].to_numpy()
            * 1.05,
        }
    )

    comp = compare_chirps_v2_vs_v3(v2_prov, v3_prov, stations_monthly=stations)
    assert comp["coverage"]["v3_provinces"] == 24
    assert comp["coverage"]["missing_overlap_months"] == 0
    assert comp["anomaly_agreement"]["national"]["pearson_r"] >= 0.99
    assert set(comp["regional_bias"].keys()) == {"Costa", "Sierra", "Amazonía", "Insular"}
    assert comp["regional_bias"]["Costa"]["bias_pct"] == pytest.approx(15.0, abs=0.5)
    assert comp["climatology_shift"]["excluded_events"] == ["1997-98", "2015-16", "2023-24"]
    assert comp["inamhi_xval_delta"] is not None
    assert comp["inamhi_xval_delta"]["v3_pooled_r"] >= 0.95


def test_cutover_gates_pass_and_individual_blocker_failures() -> None:
    v2_prov = _build_24_prov_panel(scale_factor=1.0, seed=7, noise_std=1.5)
    v3_prov = v2_prov.copy()
    v3_prov["precip_mm"] = v3_prov["precip_mm"] * 1.12
    v3_prov = standardize_chirps_v3_table(v3_prov, adm_level=1)

    base_comp = compare_chirps_v2_vs_v3(v2_prov, v3_prov)
    base_comp["coverage"]["v3_cantons"] = 224
    base_comp["inamhi_xval_delta"] = {
        "v2_pooled_r": 0.784,
        "v3_pooled_r": 0.790,
        "v2_pooled_bias_mm": -47.3,
        "v3_pooled_bias_mm": -41.0,
    }
    base_bt = compare_backtest_skill_v2_vs_v3(_build_metrics_df(), _build_metrics_df())
    base_snap = {"snapshot_preserved": True, "snapshot_sha256": "a" * 64}
    fresh_rep = evaluate_data_freshness(
        enso_obs_date="2026-10-01",
        chirps_obs_date="2026-11-01",
        forecast_origin_date="2026-11-01",
        generated_at_utc="2026-12-24 03:16 UTC",
        reference_utc=datetime(2026, 12, 24, 12, 0, tzinfo=UTC),
    )

    ok_report = evaluate_cutover_readiness(
        base_comp, base_bt, base_snap, fresh_rep.feeds["chirps"], checksum_verified=True
    )
    assert ok_report.ready_for_cutover is True
    assert ok_report.blocking_failures == ()

    # G1: missing snapshot
    r1 = evaluate_cutover_readiness(
        base_comp,
        base_bt,
        {"snapshot_preserved": False, "snapshot_sha256": ""},
        fresh_rep.feeds["chirps"],
    )
    assert r1.ready_for_cutover is False and "G1_SNAPSHOT_PRESERVED" in r1.blocking_failures

    # G2: missing province coverage
    c2 = json.loads(json.dumps(base_comp))
    c2["coverage"]["v3_provinces"] = 23
    r2 = evaluate_cutover_readiness(c2, base_bt, base_snap, fresh_rep.feeds["chirps"])
    assert r2.ready_for_cutover is False and "G2_SPATIAL_TEMPORAL_COVERAGE" in r2.blocking_failures

    # G3: stale v3 feed
    stale_chirps = evaluate_data_freshness(
        enso_obs_date="2026-10-01",
        chirps_obs_date="2026-08-01",
        forecast_origin_date="2026-11-01",
        generated_at_utc="2026-12-24 03:16 UTC",
        reference_utc=datetime(2026, 12, 24, 12, 0, tzinfo=UTC),
    ).feeds["chirps"]
    r3 = evaluate_cutover_readiness(base_comp, base_bt, base_snap, stale_chirps)
    assert r3.ready_for_cutover is False and "G3_FRESHNESS_ACTIVE" in r3.blocking_failures

    # G4: low anomaly agreement
    c4 = json.loads(json.dumps(base_comp))
    c4["anomaly_agreement"]["by_region"]["Amazonía"]["pearson_r"] = 0.62
    r4 = evaluate_cutover_readiness(c4, base_bt, base_snap, fresh_rep.feeds["chirps"])
    assert r4.ready_for_cutover is False and "G4_ANOMALY_AGREEMENT" in r4.blocking_failures

    # G5: excessive variance shift
    c5 = json.loads(json.dumps(base_comp))
    c5["climatology_shift"]["max_std_ratio"] = 2.4
    r5 = evaluate_cutover_readiness(c5, base_bt, base_snap, fresh_rep.feeds["chirps"])
    assert r5.ready_for_cutover is False and "G5_CLIMATOLOGY_VARIANCE" in r5.blocking_failures

    # G6: gauge cross-validation drop
    c6 = json.loads(json.dumps(base_comp))
    c6["inamhi_xval_delta"] = {
        "v2_pooled_r": 0.784,
        "v3_pooled_r": 0.700,
        "v2_pooled_bias_mm": -47.3,
        "v3_pooled_bias_mm": -40.0,
    }
    r6 = evaluate_cutover_readiness(c6, base_bt, base_snap, fresh_rep.feeds["chirps"])
    assert r6.ready_for_cutover is False and "G6_INAMHI_GAUGE_XVAL" in r6.blocking_failures

    # G7: backtest skill regression
    bad_bt = compare_backtest_skill_v2_vs_v3(
        _build_metrics_df(), _build_metrics_df(overall_skill=0.01, costa_skill=0.02)
    )
    r7 = evaluate_cutover_readiness(base_comp, bad_bt, base_snap, fresh_rep.feeds["chirps"])
    assert r7.ready_for_cutover is False and "G7_BACKTEST_SKILL" in r7.blocking_failures

    # G8: checksum mismatch
    r8 = evaluate_cutover_readiness(
        base_comp, base_bt, base_snap, fresh_rep.feeds["chirps"], checksum_verified=False
    )
    assert r8.ready_for_cutover is False and "G8_REPRODUCIBILITY" in r8.blocking_failures


def test_manifest_v1_1_backward_compat_and_versioning(tmp_path: Path) -> None:
    manifest_path = tmp_path / "data_manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "updated_at_utc": "2026-12-24T00:00:00+00:00",
                "datasets": {"legacy_ds": {"source_url": "https://example.org", "size_bytes": 1}},
            }
        ),
        encoding="utf-8",
    )
    sample_file = tmp_path / "sample.parquet"
    sample_file.write_bytes(b"parquet-bytes")

    loaded = load_manifest(manifest_path)
    assert loaded["schema_version"] == "1.0"
    assert "legacy_ds" in loaded["datasets"]

    updated = update_manifest(
        "chirps_prov",
        "https://data.humdata.org/example",
        sample_file,
        manifest_path=manifest_path,
        dataset_version="chirps-v2.0",
        source_product="CHIRPS-v2.0-WFP-HDX-dekadal",
        snapshot_sha256="b" * 64,
        is_preliminary=True,
        observation_end_date="2026-11-01",
    )
    assert updated["schema_version"] == "1.1"
    entry = updated["datasets"]["chirps_prov"]
    assert entry["dataset_version"] == "chirps-v2.0"
    assert entry["source_product"] == "CHIRPS-v2.0-WFP-HDX-dekadal"
    assert entry["snapshot_sha256"] == "b" * 64
    assert entry["is_preliminary"] is True
    assert entry["observation_end_date"] == "2026-11-01"
    assert "legacy_ds" in updated["datasets"]


def test_cutover_gates_fail_closed_on_missing_inputs_and_real_slice_name() -> None:
    from alerta_nino_ec.data.chirps_v3_migration import compute_interval_diagnostics

    v2_prov = _build_24_prov_panel(scale_factor=1.0, seed=11, noise_std=1.5)
    v3_prov = v2_prov.copy()
    v3_prov["precip_mm"] = v3_prov["precip_mm"] * 1.10
    v3_prov = standardize_chirps_v3_table(v3_prov, adm_level=1)

    base_comp = compare_chirps_v2_vs_v3(v2_prov, v3_prov)
    base_comp["coverage"]["v3_cantons"] = 224
    base_comp["inamhi_xval_delta"] = {
        "v2_pooled_r": 0.784,
        "v3_pooled_r": 0.790,
        "v2_pooled_bias_mm": -47.3,
        "v3_pooled_bias_mm": -42.0,
    }
    real_slice_df = _build_metrics_df().replace("Todos", "Todos los eventos El Niño")
    real_bt = compare_backtest_skill_v2_vs_v3(real_slice_df, real_slice_df)
    assert "overall:Todos los eventos El Niño" in real_bt

    base_snap = {"snapshot_preserved": True, "snapshot_sha256": "c" * 64}
    fresh_chirps = evaluate_data_freshness(
        enso_obs_date="2026-10-01",
        chirps_obs_date="2026-11-01",
        forecast_origin_date="2026-11-01",
        generated_at_utc="2026-12-31 20:00 UTC",
        reference_utc=datetime(2026, 12, 31, 20, 0, tzinfo=UTC),
    ).feeds["chirps"]

    # Passes only when EVERY gate input is genuinely present and valid
    ok = evaluate_cutover_readiness(
        base_comp, real_bt, base_snap, fresh_chirps, checksum_verified=True
    )
    assert ok.ready_for_cutover is True
    assert len([g for g in ok.gates if g.severity == "blocker"]) == 8

    # G2 fails when v3_cantons is None (missing cantonal output)
    c_nocant = json.loads(json.dumps(base_comp))
    c_nocant["coverage"]["v3_cantons"] = None
    r_nocant = evaluate_cutover_readiness(c_nocant, real_bt, base_snap, fresh_chirps)
    assert "G2_SPATIAL_TEMPORAL_COVERAGE" in r_nocant.blocking_failures

    # G4 fails when Insular region is missing
    c_noins = json.loads(json.dumps(base_comp))
    c_noins["anomaly_agreement"]["by_region"].pop("Insular")
    r_noins = evaluate_cutover_readiness(c_noins, real_bt, base_snap, fresh_chirps)
    assert "G4_ANOMALY_AGREEMENT" in r_noins.blocking_failures

    # G6 MUST fail (never be skipped!) when inamhi_xval_delta is None
    c_noxval = json.loads(json.dumps(base_comp))
    c_noxval["inamhi_xval_delta"] = None
    r_noxval = evaluate_cutover_readiness(c_noxval, real_bt, base_snap, fresh_chirps)
    assert "G6_INAMHI_GAUGE_XVAL" in r_noxval.blocking_failures

    # G7 MUST fail when backtest metrics are empty
    r_nobt = evaluate_cutover_readiness(base_comp, {}, base_snap, fresh_chirps)
    assert "G7_BACKTEST_SKILL" in r_nobt.blocking_failures

    # Interval diagnostics coverage & width
    bt_sample = pd.DataFrame(
        {
            "event_name": ["1997-98", "1997-98", "2015-16", "2023-24"],
            "region": ["Costa", "Costa", "Sierra", "Amazonía"],
            "horizon": [1, 3, 1, 6],
            "y_anom_mm": [100.0, 200.0, 10.0, -20.0],
            "gb_lower_mm": [60.0, 100.0, -20.0, -50.0],
            "gb_upper_mm": [140.0, 180.0, 40.0, 10.0],
            "tft_lower_mm": [50.0, 120.0, -30.0, -60.0],
            "tft_upper_mm": [150.0, 240.0, 50.0, 20.0],
        }
    )
    iv = compute_interval_diagnostics(bt_sample)
    assert iv["overall"]["gb_coverage"] == pytest.approx(0.75)
    assert iv["overall"]["tft_coverage"] == pytest.approx(1.0)
    assert iv["overall"]["ens_coverage"] == pytest.approx(1.0)
    assert iv["overall"]["ens_mean_width_mm"] > 0.0
    assert "1997-98" in iv["by_event"]
    assert "Costa" in iv["by_region"]
