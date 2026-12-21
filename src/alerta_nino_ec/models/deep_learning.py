"""PyTorch Temporal Fusion LSTM forecaster for multi-horizon (1-6m) rainfall anomalies."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from alerta_nino_ec.config import FORECAST_HORIZONS
from alerta_nino_ec.features.engineering import SEQUENCE_FEATURE_COLS

logger = logging.getLogger(__name__)


def resolve_device(device: str = "auto") -> torch.device:
    """Resolve PyTorch compute device automatically (CUDA when available, else CPU)."""
    if device == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(device)


class GatedResidualNetwork(nn.Module):
    """Lightweight Gated Residual Network (GRN) block inspired by Temporal Fusion Transformer."""

    def __init__(self, in_dim: int, hidden_dim: int, out_dim: int, dropout: float = 0.2) -> None:
        """Initialize GRN linear projections, ELU activation, GLU gate, and LayerNorm."""
        super().__init__()
        self.fc1 = nn.Linear(in_dim, hidden_dim)
        self.elu = nn.ELU()
        self.fc2 = nn.Linear(hidden_dim, out_dim)
        self.dropout = nn.Dropout(dropout)
        self.gate = nn.Linear(out_dim, out_dim * 2)
        self.skip = nn.Linear(in_dim, out_dim) if in_dim != out_dim else nn.Identity()
        self.norm = nn.LayerNorm(out_dim)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Apply gated residual transformation."""
        h = self.fc2(self.dropout(self.elu(self.fc1(x))))
        glu_a, glu_b = self.gate(h).chunk(2, dim=-1)
        gated = glu_a * torch.sigmoid(glu_b)
        out: torch.Tensor = self.norm(self.skip(x) + gated)
        return out


class VariableSelectionNetwork(nn.Module):
    """Per-timestep soft feature weighting inspired by TFT variable selection."""

    def __init__(self, num_features: int, hidden_dim: int, dropout: float = 0.2) -> None:
        """Initialize feature attention weights."""
        super().__init__()
        self.weight_net = GatedResidualNetwork(num_features, hidden_dim, num_features, dropout)
        self.proj = nn.Linear(num_features, hidden_dim)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """Return projected sequence tensor and softmax variable importance weights."""
        weights = torch.softmax(self.weight_net(x), dim=-1)
        selected = self.proj(x * weights)
        return selected, weights


class TemporalFusionLSTM(nn.Module):
    """Compact TFT-style LSTM + MultiheadAttention multi-horizon anomaly forecaster."""

    def __init__(
        self,
        num_features: int,
        num_provinces: int,
        static_dim: int,
        hidden_dim: int = 48,
        num_horizons: int = 6,
        dropout: float = 0.25,
    ) -> None:
        """Initialize encoder, attention layer, static fusion, and horizon head."""
        super().__init__()
        self.vsn = VariableSelectionNetwork(num_features, hidden_dim, dropout=dropout)
        self.prov_emb = nn.Embedding(num_provinces, 12)
        self.static_grn = GatedResidualNetwork(static_dim + 12, hidden_dim, hidden_dim, dropout)

        self.lstm = nn.LSTM(
            input_size=hidden_dim,
            hidden_size=hidden_dim,
            num_layers=1,
            batch_first=True,
        )
        self.post_lstm_norm = nn.LayerNorm(hidden_dim)
        self.attn = nn.MultiheadAttention(
            embed_dim=hidden_dim,
            num_heads=4,
            dropout=dropout,
            batch_first=True,
        )
        self.post_attn_norm = nn.LayerNorm(hidden_dim)
        self.fusion_grn = GatedResidualNetwork(hidden_dim * 2, hidden_dim, hidden_dim, dropout)
        self.head = nn.Linear(hidden_dim, num_horizons)

    def forward(
        self,
        x_seq: torch.Tensor,
        prov_idx: torch.Tensor,
        static: torch.Tensor,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """Predict standardized precipitation anomalies for horizons ``1..H``."""
        selected, var_weights = self.vsn(x_seq)
        prov_vec = self.prov_emb(prov_idx)
        static_ctx = self.static_grn(torch.cat([static, prov_vec], dim=-1))

        # Condition LSTM hidden state with static provincial context
        h0 = static_ctx.unsqueeze(0).contiguous()
        c0 = torch.zeros_like(h0)
        lstm_out, _ = self.lstm(selected, (h0, c0))
        temporal = self.post_lstm_norm(selected + lstm_out)

        attn_out, _ = self.attn(temporal, temporal, temporal, need_weights=False)
        attended = self.post_attn_norm(temporal + attn_out)

        last_state = attended[:, -1, :]
        fused = self.fusion_grn(torch.cat([last_state, static_ctx], dim=-1))
        preds_z = self.head(fused)
        return preds_z, var_weights.mean(dim=1)


class TemporalFusionForecaster:
    """High-level trainer, predictor, and serializer for ``TemporalFusionLSTM``."""

    name = "TFT-LSTM (PyTorch)"

    def __init__(
        self,
        num_provinces: int = 24,
        horizons: tuple[int, ...] = FORECAST_HORIZONS,
        hidden_dim: int = 48,
        dropout: float = 0.25,
        lr: float = 1.5e-3,
        weight_decay: float = 1e-2,
        batch_size: int = 128,
        max_epochs: int = 60,
        patience: int = 10,
        seed: int = 42,
        device: str = "auto",
    ) -> None:
        """Configure TFT-LSTM training and architecture settings."""
        self.num_provinces = num_provinces
        self.horizons = horizons
        self.hidden_dim = hidden_dim
        self.dropout = dropout
        self.lr = lr
        self.weight_decay = weight_decay
        self.batch_size = batch_size
        self.max_epochs = max_epochs
        self.patience = patience
        self.seed = seed
        self.device_str = device
        self.device = resolve_device(device)

        self.model: TemporalFusionLSTM | None = None
        self.feat_mean: np.ndarray | None = None
        self.feat_std: np.ndarray | None = None
        self.interval_quantiles: dict[int, tuple[float, float]] = {}
        self.history: dict[str, list[float]] = {"train_loss": [], "val_loss": []}

    def _standardize(self, x_seq: np.ndarray, fit: bool = False) -> np.ndarray:
        if fit or self.feat_mean is None or self.feat_std is None:
            self.feat_mean = x_seq.mean(axis=(0, 1), keepdims=True).astype(np.float32)
            self.feat_std = np.clip(
                x_seq.std(axis=(0, 1), keepdims=True).astype(np.float32), 1e-4, None
            )
        scaled: np.ndarray = np.clip((x_seq - self.feat_mean) / self.feat_std, -6.0, 6.0).astype(
            np.float32
        )
        return scaled

    def fit(self, seq_data: dict[str, np.ndarray]) -> TemporalFusionForecaster:
        """Train ``TemporalFusionLSTM`` using strictly masked train/val windows."""
        torch.manual_seed(self.seed)
        np.random.seed(self.seed)

        x_seq = seq_data["x_seq"]
        prov_idx = seq_data["prov_idx"]
        static = seq_data["static"]
        y_mm = seq_data["y_anom_mm"]
        y_std = np.clip(seq_data["y_clim_std_mm"], 1.0, None)
        tr_mask = seq_data["train_mask"]
        va_mask = seq_data["val_mask"]

        has_train = tr_mask.any(axis=1)
        has_val = va_mask.any(axis=1)

        # Fit scaler exclusively on training sequences
        _ = self._standardize(x_seq[has_train], fit=True)
        x_scaled = self._standardize(x_seq, fit=False)

        y_z = np.nan_to_num(y_mm / y_std, nan=0.0).clip(-6.0, 6.0).astype(np.float32)

        num_features = x_scaled.shape[-1]
        static_dim = static.shape[-1]
        self.model = TemporalFusionLSTM(
            num_features=num_features,
            num_provinces=self.num_provinces,
            static_dim=static_dim,
            hidden_dim=self.hidden_dim,
            num_horizons=len(self.horizons),
            dropout=self.dropout,
        ).to(self.device)

        train_ds = TensorDataset(
            torch.from_numpy(x_scaled[has_train]),
            torch.from_numpy(prov_idx[has_train]),
            torch.from_numpy(static[has_train]),
            torch.from_numpy(y_z[has_train]),
            torch.from_numpy(tr_mask[has_train].astype(np.float32)),
        )
        train_loader = DataLoader(train_ds, batch_size=self.batch_size, shuffle=True)

        x_val_t = torch.from_numpy(x_scaled[has_val]).to(self.device)
        p_val_t = torch.from_numpy(prov_idx[has_val]).to(self.device)
        s_val_t = torch.from_numpy(static[has_val]).to(self.device)
        y_val_t = torch.from_numpy(y_z[has_val]).to(self.device)
        m_val_t = torch.from_numpy(va_mask[has_val].astype(np.float32)).to(self.device)

        optimizer = torch.optim.AdamW(
            self.model.parameters(), lr=self.lr, weight_decay=self.weight_decay
        )
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
            optimizer, mode="min", factor=0.5, patience=4
        )
        loss_fn = nn.L1Loss(reduction="none")

        best_val = float("inf")
        best_state: dict[str, Any] | None = None
        stale_epochs = 0

        for epoch in range(1, self.max_epochs + 1):
            self.model.train()
            batch_losses: list[float] = []
            for xb, pb, sb, yb, mb in train_loader:
                xb = xb.to(self.device)
                pb = pb.to(self.device)
                sb = sb.to(self.device)
                yb = yb.to(self.device)
                mb = mb.to(self.device)
                optimizer.zero_grad()
                pred, _ = self.model(xb, pb, sb)
                loss_mat = loss_fn(pred, yb) * mb
                loss = loss_mat.sum() / mb.sum().clamp(min=1.0)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
                optimizer.step()
                batch_losses.append(float(loss.item()))

            train_loss = float(np.mean(batch_losses)) if batch_losses else 0.0
            self.model.eval()
            with torch.no_grad():
                if has_val.any():
                    val_pred, _ = self.model(x_val_t, p_val_t, s_val_t)
                    val_loss = float(
                        (
                            (loss_fn(val_pred, y_val_t) * m_val_t).sum()
                            / m_val_t.sum().clamp(min=1.0)
                        ).item()
                    )
                else:
                    val_loss = train_loss

            scheduler.step(val_loss)
            self.history["train_loss"].append(round(train_loss, 5))
            self.history["val_loss"].append(round(val_loss, 5))

            if val_loss < best_val - 1e-4:
                best_val = val_loss
                best_state = {k: v.cpu().clone() for k, v in self.model.state_dict().items()}
                stale_epochs = 0
            else:
                stale_epochs += 1
                if stale_epochs >= self.patience:
                    logger.info(
                        "TFT-LSTM early stopping at epoch %d (best val=%.4f)", epoch, best_val
                    )
                    break

        if best_state is not None:
            self.model.load_state_dict(best_state)
            self.model.to(self.device)

        # Calibrate 80% conformal intervals on validation split per horizon
        if has_val.any():
            val_preds_mm = self.predict_mm(
                {
                    "x_seq": x_seq[has_val],
                    "prov_idx": prov_idx[has_val],
                    "static": static[has_val],
                    "y_clim_std_mm": y_std[has_val],
                }
            )
            for hi, h in enumerate(self.horizons):
                mask_h = va_mask[has_val, hi]
                if mask_h.any():
                    res = y_mm[has_val, hi][mask_h] - val_preds_mm[mask_h, hi]
                    self.interval_quantiles[h] = (
                        float(np.percentile(res, 10)),
                        float(np.percentile(res, 90)),
                    )
                else:
                    self.interval_quantiles[h] = (-60.0, 60.0)
        return self

    def predict_mm(self, seq_data: dict[str, np.ndarray]) -> np.ndarray:
        """Predict rainfall anomalies in mm for all horizons ``[N, H]``."""
        if self.model is None or self.feat_mean is None or self.feat_std is None:
            raise RuntimeError("TemporalFusionForecaster must be fitted or loaded first.")
        self.model.eval()
        x_scaled = self._standardize(seq_data["x_seq"], fit=False)
        y_std = np.clip(seq_data["y_clim_std_mm"], 1.0, None)
        preds: list[np.ndarray] = []
        with torch.no_grad():
            for start in range(0, len(x_scaled), 512):
                xb = torch.from_numpy(x_scaled[start : start + 512]).to(self.device)
                pb = torch.from_numpy(seq_data["prov_idx"][start : start + 512]).to(self.device)
                sb = torch.from_numpy(seq_data["static"][start : start + 512]).to(self.device)
                pz, _ = self.model(xb, pb, sb)
                preds.append(pz.cpu().numpy())
        pred_z = np.clip(np.concatenate(preds, axis=0), -4.5, 4.5)
        out: np.ndarray = np.asarray(pred_z * y_std, dtype=np.float32)
        return out

    def save(self, path: Path) -> None:
        """Save model weights, scaler statistics, quantiles, and metadata."""
        if self.model is None:
            raise RuntimeError("Cannot save unfitted model.")
        path.parent.mkdir(parents=True, exist_ok=True)
        torch.save(
            {
                "state_dict": self.model.cpu().state_dict(),
                "num_provinces": self.num_provinces,
                "num_features": len(SEQUENCE_FEATURE_COLS),
                "static_dim": 6,
                "hidden_dim": self.hidden_dim,
                "dropout": self.dropout,
                "horizons": list(self.horizons),
                "feat_mean": self.feat_mean,
                "feat_std": self.feat_std,
                "interval_quantiles": self.interval_quantiles,
                "history": self.history,
            },
            path,
        )
        self.model.to(self.device)

    @classmethod
    def load(cls, path: Path, device: str = "auto") -> TemporalFusionForecaster:
        """Load persisted TFT-LSTM checkpoint from ``path``."""
        ckpt = torch.load(path, map_location="cpu", weights_only=False)
        inst = cls(
            num_provinces=int(ckpt["num_provinces"]),
            horizons=tuple(int(h) for h in ckpt["horizons"]),
            hidden_dim=int(ckpt["hidden_dim"]),
            dropout=float(ckpt["dropout"]),
            device=device,
        )
        inst.model = TemporalFusionLSTM(
            num_features=int(ckpt["num_features"]),
            num_provinces=inst.num_provinces,
            static_dim=int(ckpt["static_dim"]),
            hidden_dim=inst.hidden_dim,
            num_horizons=len(inst.horizons),
            dropout=inst.dropout,
        )
        inst.model.load_state_dict(ckpt["state_dict"])
        inst.model.to(inst.device)
        inst.feat_mean = ckpt["feat_mean"]
        inst.feat_std = ckpt["feat_std"]
        inst.interval_quantiles = ckpt["interval_quantiles"]
        inst.history = ckpt.get("history", {"train_loss": [], "val_loss": []})
        return inst
