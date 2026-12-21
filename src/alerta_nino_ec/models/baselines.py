"""Baseline forecasting models: Climatology and Persistence."""

from __future__ import annotations

import numpy as np
import pandas as pd


class ClimatologyBaseline:
    """Predict zero precipitation anomaly (exact monthly climatological normal)."""

    name = "Climatología"

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Return zero anomaly predictions matching the length of ``df``."""
        return np.zeros(len(df), dtype=float)


class PersistenceBaseline:
    """Predict that the latest observed monthly anomaly persists across horizon ``h``."""

    name = "Persistencia"

    def __init__(self, col: str = "precip_anom_mm") -> None:
        """Initialize persistence baseline referencing ``col`` at origin ``t``."""
        self.col = col

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Return origin anomaly values filled with 0.0 when missing."""
        return np.asarray(df[self.col].fillna(0.0).to_numpy(dtype=float), dtype=float)
