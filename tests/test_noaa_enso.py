from __future__ import annotations

import pandas as pd

from alerta_nino_ec.data.noaa_enso import (
    classify_enso_phases,
    merge_enso_tables,
    parse_nino_monthly_ascii,
    parse_oni_ascii,
    parse_relative_monthly_ascii,
)

SAMPLE_ONI = """ SEAS  YR   TOTAL   ANOM
  DJF 1997  26.10  -0.45
  JFM 1997  26.35  -0.30
  AMJ 1997  28.40   0.75
  MJJ 1997  28.90   1.20
  JJA 1997  29.10   1.65
  JAS 1997  29.30   1.90
  ASO 1997  29.50   2.15
  SON 1997  29.60   2.35
"""

SAMPLE_RONI = """SEAS   YR  ANOM
DJF  1997 -0.35
AMJ  1997  0.65
MJJ  1997  1.05
JJA  1997  1.45
JAS  1997  1.72
ASO  1997  1.98
SON  1997  2.22
"""

SAMPLE_SSTOI = """YR MON  NINO1+2   ANOM   NINO3    ANOM   NINO4    ANOM NINO3.4    ANOM
1997   5   26.50   2.40   26.80   1.50   28.90   0.35   27.90   0.85
1997   6   25.90   3.10   27.40   2.05   29.10   0.50   28.50   1.30
"""

SAMPLE_ERSST5 = """ YR   MON  NINO1+2  ANOM   NINO3    ANOM   NINO4    ANOM   NINO3.4  ANOM
1950   1   23.01   -1.55   23.56   -2.10   26.94   -1.38   24.55   -1.99
1997   5   26.40    2.30   26.70    1.40   28.80    0.30   27.80    0.80
"""

SAMPLE_REL = """YEAR  MON  rNINO1+2   rNINO3   rNINO4  rNINO3.4
1997    5      2.10     1.20     0.15      0.65
1997    6      2.75     1.80     0.25      1.05
"""


def test_parse_oni_and_roni() -> None:
    oni_df = parse_oni_ascii(SAMPLE_ONI, value_col="oni", include_total=True)
    roni_df = parse_oni_ascii(SAMPLE_RONI, value_col="roni", include_total=False)
    assert len(oni_df) == 8
    assert list(oni_df.columns) == ["date", "year", "month", "oni", "oni_total"]
    assert oni_df.loc[oni_df["month"] == 10, "oni"].iloc[0] == 2.35
    assert "oni_total" not in roni_df.columns
    assert roni_df.loc[roni_df["month"] == 10, "roni"].iloc[0] == 2.22


def test_parse_nino_repeated_anom_headers() -> None:
    df = parse_nino_monthly_ascii(SAMPLE_SSTOI)
    assert len(df) == 2
    assert df.loc[0, "nino12_anom"] == 2.40
    assert df.loc[1, "nino34_anom"] == 1.30
    assert df.loc[1, "nino3_anom"] == 2.05


def test_merge_prefers_sstoi_and_classifies_sustained_run() -> None:
    oni_df = parse_oni_ascii(SAMPLE_ONI, value_col="oni", include_total=True)
    roni_df = parse_oni_ascii(SAMPLE_RONI, value_col="roni", include_total=False)
    sstoi_df = parse_nino_monthly_ascii(SAMPLE_SSTOI)
    ersst5_df = parse_nino_monthly_ascii(SAMPLE_ERSST5)
    rel_df = parse_relative_monthly_ascii(SAMPLE_REL)

    merged = merge_enso_tables(oni_df, roni_df, sstoi_df, ersst5_df, rel_df)
    # 1997-05 must keep sstoi value (2.40), not ersst5 (2.30)
    row_may = merged[merged["date"] == pd.Timestamp("1997-05-01")].iloc[0]
    assert row_may["nino12_anom"] == 2.40
    assert row_may["r_nino12"] == 2.10
    assert row_may["coastal_nino_alert"]

    # 6 consecutive seasons >= +0.5 -> El Niño
    assert row_may["oni_phase"] == "El Niño"
    assert merged.loc[merged["month"] == 1, "oni_phase"].iloc[-1] == "Neutral"


def test_short_warm_spike_stays_neutral() -> None:
    df = pd.DataFrame(
        {
            "date": pd.date_range("2001-01-01", periods=6, freq="MS"),
            "oni": [0.1, 0.7, 0.8, 0.6, 0.2, 0.0],  # Only 3 consecutive >= 0.5
        }
    )
    out = classify_enso_phases(df)
    assert (out["oni_phase"] == "Neutral").all()
