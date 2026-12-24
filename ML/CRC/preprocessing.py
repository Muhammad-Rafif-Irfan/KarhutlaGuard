"""Validation and leakage-safe chronological supervised alignment."""
from __future__ import annotations

import numpy as np
import pandas as pd

KEYS = ["grid_id", "date"]


def validate_daily_data(frame: pd.DataFrame) -> pd.DataFrame:
    required = set(KEYS + ["hotspot_count"])
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"missing required columns: {sorted(missing)}")
    data = frame.copy()
    data["date"] = pd.to_datetime(data["date"], errors="raise")
    if data[KEYS].isna().any().any():
        raise ValueError("grid_id and date must be non-null")
    if data.duplicated(KEYS).any():
        raise ValueError("duplicate grid_id/date keys")
    data = data.sort_values(KEYS, kind="stable").reset_index(drop=True)
    for _, group in data.groupby("grid_id", sort=False):
        if len(group) > 1 and not np.all(np.diff(group["date"].to_numpy(dtype="datetime64[D]")).astype(int) == 1):
            raise ValueError("each grid_id must have consecutive daily dates")
    features = [c for c in data.columns if c not in KEYS + ["hotspot_count"]]
    for col in ["hotspot_count", *features]:
        data[col] = pd.to_numeric(data[col], errors="raise")
    if not np.isfinite(data[["hotspot_count", *features]].to_numpy(dtype=float)).all():
        raise ValueError("target and environmental features must be finite")
    if (data["hotspot_count"] < 0).any():
        raise ValueError("hotspot_count must be nonnegative")
    return data.sort_values(KEYS, kind="stable").reset_index(drop=True)


def feature_columns(data: pd.DataFrame) -> list[str]:
    return ["hotspot_count"] + [c for c in data.columns if c not in KEYS + ["hotspot_count"]]


def make_supervised(data: pd.DataFrame, horizon: int):
    """Return raw input row at origin t, target count at same-grid t+h, origin dates."""
    if not isinstance(horizon, int) or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    xs, ys, ds = [], [], []
    cols = feature_columns(data)
    for _, group in data.groupby("grid_id", sort=False):
        vals = group[cols].to_numpy(dtype=float, copy=True)
        vals[:, 0] = np.log1p(vals[:, 0])
        dates = group["date"].to_numpy()
        targets = group["hotspot_count"].to_numpy(dtype=float)
        for t in range(1, len(group) - horizon):
            # Alignment: input at origin t maps only to its same-grid t+h target.
            xs.append(vals[t])
            ys.append(targets[t + horizon])
            ds.append(dates[t])
    return np.asarray(xs), np.asarray(ys), np.asarray(ds)
