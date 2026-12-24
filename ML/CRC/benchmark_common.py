"""Shared data and recurrent-model utilities for national aggregate benchmarks."""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd
import torch
from torch import nn


class RecurrentRegressor(nn.Module):
    def __init__(self, kind, input_size, hidden, num_layers=1, dropout=0.0):
        super().__init__()
        recurrent_dropout = dropout if num_layers > 1 else 0.0
        if kind == "RNN":
            self.recurrent = nn.RNN(
                input_size, hidden, nonlinearity="tanh", num_layers=num_layers,
                dropout=recurrent_dropout, batch_first=True,
            )
        elif kind == "GRU":
            self.recurrent = nn.GRU(
                input_size, hidden, num_layers=num_layers,
                dropout=recurrent_dropout, batch_first=True,
            )
        elif kind == "LSTM":
            self.recurrent = nn.LSTM(
                input_size, hidden, num_layers=num_layers,
                dropout=recurrent_dropout, batch_first=True,
            )
        else:
            raise ValueError(f"Unsupported recurrent model: {kind}")
        self.head = nn.Linear(hidden, 1)

    def forward(self, x):
        output, _ = self.recurrent(x)
        return self.head(output[:, -1, :]).squeeze(-1)


def load_data(path):
    df = pd.read_csv(path, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
    if not {"date", "hotspot_count"}.issubset(df.columns):
        raise ValueError("Missing date/hotspot_count")
    if "grid_id" in df and df.grid_id.nunique() != 1:
        raise ValueError("Expected one national aggregate grid_id.")
    if df.date.duplicated().any():
        raise ValueError("Duplicate dates found.")
    expected = pd.Series(pd.date_range(df.date.min(), df.date.max(), freq="D"), name="date")
    if not df.date.reset_index(drop=True).equals(expected):
        raise ValueError("Daily series has missing/irregular dates.")
    exog = [c for c in ("t2m_c", "precipitation_mm", "soil_water_l1") if c in df.columns]
    columns = ["hotspot_count"] + exog
    vals = df[columns].apply(pd.to_numeric, errors="coerce")
    if vals.isna().any().any():
        raise ValueError("Missing model features; no silent imputation.")
    if (vals.hotspot_count < 0).any():
        raise ValueError("hotspot_count must be nonnegative.")
    raw = vals.to_numpy(dtype=float, copy=True)
    for i, name in enumerate(columns):
        normalized = "".join(ch for ch in name.lower() if ch.isalnum())
        if i == 0 or any(token in normalized for token in ("rain", "precip", "runoff")):
            raw[:, i] = np.log1p(np.maximum(raw[:, i], 0))
    return raw, df.date, columns


def scale_fold(values, train_end):
    lo = values[:train_end].min(axis=0)
    hi = values[:train_end].max(axis=0)
    if hi[0] - lo[0] <= 1e-12:
        raise ValueError("Training target is constant.")
    span = np.where(hi - lo > 1e-12, hi - lo, 1.0)
    scaled = 2 * (values - lo) / span - 1
    scaled[:, hi - lo <= 1e-12] = 0.0
    return scaled, lo, hi


def inverse_target(scaled, lo, hi):
    return (np.asarray(scaled) + 1.0) * (hi - lo) / 2.0 + lo


def make_samples(scaled, target_indices, horizon, lookback):
    targets = np.asarray(target_indices, dtype=int)
    origins = targets - horizon
    if np.any(origins - lookback + 1 < 0):
        raise ValueError("Lookback exceeds available history.")
    x = np.stack([scaled[o - lookback + 1:o + 1] for o in origins])
    y = scaled[targets, 0]
    return x, y, origins


def parameter_count(model):
    return int(sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad))
