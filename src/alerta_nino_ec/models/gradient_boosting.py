"""Multi-horizon Gradient Boosting forecaster (scikit-learn HistGradientBoostingRegressor)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance

from alerta_nino_ec.config import FORECAST_HORIZONS


class GradientBoostingForecaster:
    """Direct multi-horizon HistGradientBoosting forecaster for monthly rainfall anomaly.

    Fits one MAE-loss regressor per horizon (1..6 months) and calibrates
    80% empirical conformal residual intervals (10th–90th percentile) on the
    non-test validation split.
    """

    name = "Gradient Boosting"

    def __init__(
        self,
        horizons: tuple[int, ...] = FORECAST_HORIZONS,
        random_state: int = 42,
        max_iter: int = 300,
        max_depth: int = 5,
        learning_rate: float = 0.04,
        l2_regularization: float = 5.0,
    ) -> None:
        """Configure hyperparameters for per-horizon gradient boosted trees."""
        self.horizons = horizons
        self.random_state = random_state
        self.max_iter = max_iter
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.l2_regularization = l2_regularization
        self.models: dict[int, HistGradientBoostingRegressor] = {}
        self.feature_cols: list[str] = []
        self.interval_quantiles: dict[int, tuple[float, float]] = {}
        self.feature_importances: dict[int, dict[str, float]] = {}

    def fit(
        self,
        horizon_frames: dict[int, tuple[pd.DataFrame, list[str]]],
        compute_importance: bool = True,
    ) -> GradientBoostingForecaster:
        """Train one tree ensemble per forecast horizon on strictly eligible train rows.

        Args:
            horizon_frames: Mapping ``horizon -> (supervised_df, feature_cols)``.
            compute_importance: Whether to compute validation permutation importances.

        Returns:
            Fitted ``self``.
        """
        for h in self.horizons:
            df, feat_cols = horizon_frames[h]
            self.feature_cols = feat_cols
            train_df = df.loc[df["is_train_eligible"]].copy()
            val_df = df.loc[df["is_val_eligible"]].copy()

            X_train = train_df[feat_cols].to_numpy(dtype=np.float32)
            # Predict standardized z-anomaly for cross-province balance, then rescale to mm
            std_train = train_df["y_clim_std_mm"].clip(lower=1.0).to_numpy(dtype=np.float32)
            y_train_z = (train_df["y_anom_mm"].to_numpy(dtype=np.float32) / std_train).clip(
                -6.0, 6.0
            )

            model = HistGradientBoostingRegressor(
                loss="absolute_error",
                max_iter=self.max_iter,
                max_depth=self.max_depth,
                learning_rate=self.learning_rate,
                min_samples_leaf=25,
                l2_regularization=self.l2_regularization,
                early_stopping=True,
                validation_fraction=0.15,
                n_iter_no_change=20,
                random_state=self.random_state + h,
            )
            model.fit(X_train, y_train_z)
            self.models[h] = model

            if not val_df.empty:
                X_val = val_df[feat_cols].to_numpy(dtype=np.float32)
                std_val = val_df["y_clim_std_mm"].clip(lower=1.0).to_numpy(dtype=np.float32)
                y_val_mm = val_df["y_anom_mm"].to_numpy(dtype=float)
                pred_val_mm = model.predict(X_val) * std_val
                residuals = y_val_mm - pred_val_mm
                q_low = float(np.percentile(residuals, 10))
                q_high = float(np.percentile(residuals, 90))
                self.interval_quantiles[h] = (q_low, q_high)

                if compute_importance:
                    y_val_z = (y_val_mm / std_val).clip(-6.0, 6.0)
                    perm = permutation_importance(
                        model,
                        X_val,
                        y_val_z,
                        scoring="neg_mean_absolute_error",
                        n_repeats=5,
                        random_state=self.random_state,
                    )
                    pairs = sorted(
                        zip(feat_cols, perm.importances_mean.tolist(), strict=False),
                        key=lambda kv: kv[1],
                        reverse=True,
                    )[:15]
                    self.feature_importances[h] = {k: round(float(v), 5) for k, v in pairs}
            else:
                self.interval_quantiles[h] = (-60.0, 60.0)

        return self

    def predict(self, df: pd.DataFrame, horizon: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Predict rainfall anomaly (mm) plus 80% conformal interval for ``horizon``.

        Returns:
            Tuple ``(pred_mm, lower_mm, upper_mm)``.
        """
        if horizon not in self.models:
            raise KeyError(f"Model not fitted for horizon {horizon}")
        X = df[self.feature_cols].to_numpy(dtype=np.float32)
        std_mm = df["y_clim_std_mm"].clip(lower=1.0).to_numpy(dtype=float)
        pred_z = self.models[horizon].predict(X)
        # Soft clip standardized predictions to prevent extreme extrapolation
        pred_mm = np.clip(pred_z, -4.5, 4.5) * std_mm
        q_low, q_high = self.interval_quantiles.get(horizon, (-60.0, 60.0))
        return pred_mm, pred_mm + q_low, pred_mm + q_high

    def save(self, path: Path) -> None:
        """Persist trained forecaster to disk with joblib."""
        path.parent.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "horizons": self.horizons,
            "feature_cols": self.feature_cols,
            "models": self.models,
            "interval_quantiles": self.interval_quantiles,
            "feature_importances": self.feature_importances,
        }
        joblib.dump(payload, path)

    @classmethod
    def load(cls, path: Path) -> GradientBoostingForecaster:
        """Load a persisted forecaster from ``path``."""
        payload = joblib.load(path)
        inst = cls(horizons=tuple(payload["horizons"]))
        inst.feature_cols = payload["feature_cols"]
        inst.models = payload["models"]
        inst.interval_quantiles = payload["interval_quantiles"]
        inst.feature_importances = payload.get("feature_importances", {})
        return inst
