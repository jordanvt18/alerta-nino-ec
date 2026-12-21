"""Shared fixtures for Alerta Niño EC tests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def sample_enso_df() -> pd.DataFrame:
    dates = pd.date_range("1995-01-01", "2024-12-01", freq="MS")
    n = len(dates)
    rng = np.random.default_rng(7)
    oni = 0.6 * np.sin(np.linspace(0, 12 * np.pi, n)) + rng.normal(0, 0.25, n)
    # Inject strong El Niño signals in 1997-98 and 2015-16
    oni[(dates >= "1997-05-01") & (dates <= "1998-05-01")] = 2.1
    oni[(dates >= "2015-05-01") & (dates <= "2016-05-01")] = 2.3
    return pd.DataFrame(
        {
            "date": dates,
            "year": dates.year,
            "month": dates.month,
            "oni": oni,
            "roni": oni * 0.88,
            "nino12_anom": oni * 1.15,
            "nino34_anom": oni * 1.02,
            "nino3_anom": oni * 1.05,
            "nino4_anom": oni * 0.70,
            "oni_phase": np.where(
                oni >= 0.5, "El Niño", np.where(oni <= -0.5, "La Niña", "Neutral")
            ),
        }
    )


@pytest.fixture
def sample_prov_precip_df(sample_enso_df: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(11)
    rows = []
    for pcode, base_mm, enso_gain in (
        ("EC09", 110.0, 95.0),
        ("EC13", 75.0, 80.0),
        ("EC17", 95.0, 12.0),
        ("EC16", 280.0, -8.0),
    ):
        for _, er in sample_enso_df.iterrows():
            m = int(er["month"])
            seasonal = 1.0 + 0.65 * np.cos(2 * np.pi * (m - 2) / 12.0)
            precip = max(
                2.0,
                base_mm * seasonal
                + enso_gain * max(0.0, float(er["nino12_anom"]))
                + float(rng.normal(0, 18.0)),
            )
            rows.append(
                {
                    "station_id": pcode,
                    "date": er["date"],
                    "year": int(er["year"]),
                    "month": m,
                    "precip_mm": precip,
                    "version": "final",
                }
            )
    return pd.DataFrame(rows)
