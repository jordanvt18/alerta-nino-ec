from __future__ import annotations

from alerta_nino_ec.benchmarks.pandas_vs_polars import (
    ClimateBenchmarkRunner,
    generate_synthetic_dekads,
)


def test_pandas_vs_polars_benchmark_equivalence() -> None:
    csv_path, enso_path = generate_synthetic_dekads(n_units=8, n_years=3)
    runner = ClimateBenchmarkRunner(csv_path, enso_path, warmup=0, repeats=1)
    summary = runner.run()
    assert summary["dataset_rows"] == 8 * 3 * 36
    assert summary["all_equivalent"] is True
    ops = [b["operation"] for b in summary["benchmarks"]]
    assert ops == ["io_csv_to_parquet", "groupby_climatology", "join_and_lags", "full_pipeline"]
    for item in summary["benchmarks"]:
        assert item["pandas_sec"] > 0
        assert item["polars_sec"] > 0
        assert item["speedup_polars_vs_pandas"] > 0
