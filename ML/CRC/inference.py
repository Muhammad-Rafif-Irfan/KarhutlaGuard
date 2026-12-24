"""Leakage-safe multi-horizon CRC fit/predict CLI."""
from __future__ import annotations
import argparse
import pickle
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import BayesianRidge
from .crc_sparse import crc_stateful_features
from .preprocessing import validate_daily_data, feature_columns

HORIZONS = (1, 3, 7)


def _log1p_count_and_hydro(values, columns):
    transformed = np.asarray(values, dtype=float).copy()
    for index, name in enumerate(columns):
        normalized = "".join(ch for ch in name.lower() if ch.isalnum())
        if index == 0 or any(token in normalized for token in ("rain", "precip", "runoff")):
            transformed[:, index] = np.log1p(np.maximum(transformed[:, index], 0.0))
    return transformed


def _scale(values, lo, hi):
    span = np.where(hi - lo > 1e-12, hi - lo, 1.0)
    out = np.clip(2 * (values - lo) / span - 1, -1, 1)
    out[:, hi - lo <= 1e-12] = 0
    return out


def fit_models(frame: pd.DataFrame, train_fraction=0.8, units=64, seed=42):
    data = validate_daily_data(frame)
    cols = feature_columns(data)
    grids = [g for _, g in data.groupby("grid_id", sort=False)]
    # One global chronological cutoff; only rows at/before it determine scaler bounds.
    all_dates = np.sort(data.date.unique())
    cut = max(1, min(len(all_dates)-1, int(len(all_dates) * train_fraction)))
    train_end_date = all_dates[cut-1]
    train_rows = data[data.date <= train_end_date]
    raw_train = _log1p_count_and_hydro(train_rows[cols].to_numpy(float), cols)
    lo, hi = raw_train.min(axis=0), raw_train.max(axis=0)
    if hi[0] <= lo[0]:
        raise ValueError("training hotspot_count must vary")
    models = {}
    for h in HORIZONS:
        fx, fy = [], []
        for group in grids:
            vals = _log1p_count_and_hydro(group[cols].to_numpy(float), cols)
            scaled = _scale(vals, lo, hi)
            # Repeat terminal observation only to emit the feature driven by the final real row.
            emitted, _ = crc_stateful_features(np.vstack([scaled, scaled[-1]]), units, seed, True)
            for t in range(1, len(group)-h):
                target_i = t + h
                if group.date.iloc[target_i] > train_end_date:
                    continue
                fx.append(emitted[t])
                fy.append(scaled[target_i, 0])
        if not fx:
            raise ValueError(f"insufficient training samples for T+{h}")
        readout = BayesianRidge().fit(np.asarray(fx), np.asarray(fy))
        models[h] = {"readout": readout, "lo": lo, "hi": hi, "columns": cols,
                     "units": units, "seed": seed, "horizon": h,
                     "supported": False, "status": "pending", "evaluation_mode": "direct horizon mapping"}
    return models


def predict_models(frame: pd.DataFrame, models):
    data = validate_daily_data(frame)
    output = []
    for grid_id, group in data.groupby("grid_id", sort=False):
        for h, model in sorted(models.items()):
            vals = _log1p_count_and_hydro(group[model["columns"]].to_numpy(float), model["columns"])
            scaled = _scale(vals, model["lo"], model["hi"])
            emitted, _ = crc_stateful_features(np.vstack([scaled, scaled[-1]]), model["units"], model["seed"], True)
            t = len(group) - 1
            pred_scaled = model["readout"].predict(emitted[t:t+1])[0]
            log_pred = (pred_scaled + 1) * (model["hi"][0] - model["lo"][0]) / 2 + model["lo"][0]
            output.append({"grid_id": grid_id, "origin_date": group.date.iloc[t], "horizon": f"T+{h}",
                           "target_date": group.date.iloc[t] + pd.Timedelta(days=h),
                           "hotspot_count_prediction": max(0.0, float(np.expm1(log_pred))),
                           "status": "pending", "supported": False})
    return pd.DataFrame(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="prepared CSV or Parquet")
    parser.add_argument("--model", default="crc_models.pkl")
    parser.add_argument("--predictions", default="crc_predictions.csv")
    parser.add_argument("--train-fraction", type=float, default=.8)
    parser.add_argument("--units", type=int, default=64)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    source = Path(args.input)
    frame = pd.read_parquet(source) if source.suffix.lower() in (".parquet", ".pq") else pd.read_csv(source)
    models = fit_models(frame, args.train_fraction, args.units, args.seed)
    with open(args.model, "wb") as f: pickle.dump(models, f)
    predict_models(frame, models).to_csv(args.predictions, index=False)
    print(f"fit {len(models)} direct models (all pending); wrote {args.model} and {args.predictions}")

if __name__ == "__main__":
    main()
