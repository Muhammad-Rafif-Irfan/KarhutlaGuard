"""Ephemeral single-series CRC Sparse inference for user-uploaded temporal data.

This implementation intentionally has no file/database writes. It uses the frozen
CRC Sparse hyperparameter family, a deterministic sparse reservoir, and a ridge
readout fitted only to the request payload.
"""
from __future__ import annotations

from datetime import date, timedelta
import math
import numpy as np

HORIZONS = (1, 3, 7)
MIN_ROWS = 30
MAX_ROWS = 730
OPTIONAL_FEATURES = (
    "frp_mean_mw",
    "temperature_c",
    "humidity_pct",
    "wind_speed_ms",
    "rainfall_mm",
)


class ManualDatasetError(ValueError):
    pass


def _validate_rows(rows: list[dict]) -> tuple[list[date], np.ndarray, list[str]]:
    if not MIN_ROWS <= len(rows) <= MAX_ROWS:
        raise ManualDatasetError(f"Dataset harus berisi {MIN_ROWS}–{MAX_ROWS} baris harian.")
    dates: list[date] = []
    for index, row in enumerate(rows, start=1):
        try:
            current = date.fromisoformat(str(row["date"]))
            count = float(row["hotspot_count"])
        except (KeyError, TypeError, ValueError):
            raise ManualDatasetError(f"Baris {index}: date (YYYY-MM-DD) dan hotspot_count wajib valid.")
        if not math.isfinite(count) or count < 0:
            raise ManualDatasetError(f"Baris {index}: hotspot_count harus angka finite dan tidak negatif.")
        dates.append(current)
    if dates != sorted(dates) or len(set(dates)) != len(dates):
        raise ManualDatasetError("Tanggal harus unik dan berurutan naik.")
    if any((right - left).days != 1 for left, right in zip(dates, dates[1:])):
        raise ManualDatasetError("Tanggal harus berurutan harian tanpa gap; jangan isi hari yang tidak diketahui dengan nol.")
    features = []
    for name in OPTIONAL_FEATURES:
        present = [row.get(name) not in (None, "") for row in rows]
        if any(present) and not all(present):
            raise ManualDatasetError(f"Kolom {name} harus terisi untuk semua baris atau dihilangkan seluruhnya.")
        if all(present):
            values = np.asarray([float(row[name]) for row in rows], dtype=float)
            if not np.isfinite(values).all():
                raise ManualDatasetError(f"Kolom {name} mengandung nilai non-finite.")
            features.append((name, values))
    y = np.asarray([float(row["hotspot_count"]) for row in rows], dtype=float)
    names = [name for name, _ in features]
    exogenous = np.column_stack([values for _, values in features]) if features else np.empty((len(rows), 0))
    return dates, np.column_stack([y, exogenous]), names


def _reservoir_predict(series: np.ndarray, horizon: int, seed: int = 42) -> float:
    # Frozen validation-best CRC Sparse configurations for this horizon.
    configs = {
        1: dict(units=192, density=0.03, spectral_radius=0.7, input_scale=0.25, leak_rate=0.3, ridge_alpha=1.0),
        3: dict(units=192, density=0.03, spectral_radius=0.7, input_scale=0.25, leak_rate=0.3, ridge_alpha=1.0),
        7: dict(units=256, density=0.03, spectral_radius=0.5, input_scale=0.1, leak_rate=0.3, ridge_alpha=0.01),
    }
    cfg = configs[horizon]
    units = cfg["units"]
    rng = np.random.default_rng(seed + horizon)
    input_dim = series.shape[1]
    mask = rng.random((units, units)) < cfg["density"]
    recurrent = rng.normal(0.0, 1.0, (units, units)) * mask
    radius = max(float(np.max(np.abs(np.linalg.eigvals(recurrent)))), 1e-8)
    recurrent *= cfg["spectral_radius"] / radius
    input_weights = rng.uniform(-cfg["input_scale"], cfg["input_scale"], (units, input_dim))
    states = np.zeros((len(series), units), dtype=float)
    state = np.zeros(units, dtype=float)
    for index, sample in enumerate(series):
        state = (1 - cfg["leak_rate"]) * state + cfg["leak_rate"] * np.tanh(recurrent @ state + input_weights @ sample)
        states[index] = state
    lookback = 7
    design, targets = [], []
    for index in range(lookback, len(series)):
        design.append(np.concatenate([states[index], series[index - lookback:index, 0]]))
        targets.append(math.log1p(series[index, 0]))
    x = np.asarray(design)
    y = np.asarray(targets)
    x = np.column_stack([np.ones(len(x)), x])
    gram = x.T @ x
    penalty = np.eye(gram.shape[0]) * cfg["ridge_alpha"]
    penalty[0, 0] = 0.0
    weights = np.linalg.solve(gram + penalty, x.T @ y)

    # Recursive multi-step forecast. Exogenous variables are held at their last
    # supplied values; this is an explicit persistence assumption, not a weather forecast.
    history = series[:, 0].astype(float).tolist()
    exogenous = series[-1, 1:].copy()
    for _ in range(horizon):
        latest_state = states[-1].copy()
        for _step in range(1):
            sample = np.concatenate([[history[-1]], exogenous])
            latest_state = (1 - cfg["leak_rate"]) * latest_state + cfg["leak_rate"] * np.tanh(recurrent @ latest_state + input_weights @ sample)
        lag = np.asarray(history[-lookback:], dtype=float)
        if len(lag) < lookback:
            lag = np.pad(lag, (lookback - len(lag), 0))
        vector = np.concatenate([[1.0], latest_state, lag])
        prediction = max(0.0, float(np.expm1(vector @ weights)))
        history.append(prediction)
        states[-1] = latest_state
    return float(history[-1])


def forecast_manual_dataset(rows: list[dict], latitude: float, longitude: float) -> dict:
    dates, series, feature_names = _validate_rows(rows)
    predictions = []
    for horizon in HORIZONS:
        value = _reservoir_predict(series, horizon)
        predictions.append({
            "horizon": f"T+{horizon}",
            "target_date": (dates[-1] + timedelta(days=horizon)).isoformat(),
            "hotspot_count_prediction": round(value, 4),
            "latitude": latitude,
            "longitude": longitude,
            "series_source": "user_uploaded_dataset_only",
        })
    return {
        "status": "research_preview",
        "operational": False,
        "model": "CRC Sparse",
        "model_version": "crc-sparse-manual-ephemeral-v1",
        "training_rows": len(rows),
        "date_range": [dates[0].isoformat(), dates[-1].isoformat()],
        "feature_columns": ["hotspot_count", *feature_names],
        "exogenous_assumption": "Optional environmental features are held at their last supplied values during recursive forecasting.",
        "predictions": predictions,
        "limitations": [
            "Training and inference use only the rows in this request; national snapshot data are not loaded or blended.",
            "Single location/series only; this is not a spatial grid forecast.",
            "Research preview only, not an operational forecast or confirmed-fire prediction.",
            "A minimum of 30 daily rows is an MVP input-quality guard, not a universal statistical sufficiency threshold.",
        ],
    }
