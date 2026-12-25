"""Leakage-safe multi-horizon CRC fit/predict CLI."""
from __future__ import annotations
import argparse
import pickle
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from .best_benchmark_configs import BEST_CONFIGS
from .crc_sparse import build_crc_reservoir, crc_stateful_features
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


def fit_models(frame: pd.DataFrame, train_fraction=0.8, units=None, seed=42):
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
        config = dict(BEST_CONFIGS["CRC Sparse"][h])
        model_units = int(units if units is not None else config["units"])
        reservoir = build_crc_reservoir(
            len(cols), units=model_units, seed=seed, sparse=True,
            density=config["density"], spectral_radius=config["spectral_radius"],
            input_scale=config["input_scale"],
        )
        fx, fy = [], []
        for group in grids:
            vals = _log1p_count_and_hydro(group[cols].to_numpy(float), cols)
            scaled = _scale(vals, lo, hi)
            # Repeat terminal observation only to emit the feature driven by the final real row.
            emitted, _ = crc_stateful_features(
                np.vstack([scaled, scaled[-1]]), units=model_units, seed=seed, sparse=True,
                density=config["density"], spectral_radius=config["spectral_radius"],
                input_scale=config["input_scale"], leak_rate=config["leak_rate"],
                reservoir=reservoir,
            )
            for t in range(1, len(group)-h):
                target_i = t + h
                if group.date.iloc[target_i] > train_end_date:
                    continue
                fx.append(emitted[t])
                fy.append(scaled[target_i, 0])
        if not fx:
            raise ValueError(f"insufficient training samples for T+{h}")
        readout = Ridge(alpha=float(config["ridge_alpha"])).fit(np.asarray(fx), np.asarray(fy))
        models[h] = {"readout": readout, "lo": lo, "hi": hi, "columns": cols,
                     "units": model_units, "seed": seed, "horizon": h, "config": config,
                     "supported": False, "status": "pending", "evaluation_mode": "rolling-origin chronological holdout",
                     "train_end_date": pd.Timestamp(train_end_date)}
    return models


def predict_models(frame: pd.DataFrame, models):
    data = validate_daily_data(frame)
    output = []
    reservoirs = {
        h: build_crc_reservoir(
            len(model["columns"]), units=model["units"], seed=model["seed"], sparse=True,
            density=model["config"]["density"], spectral_radius=model["config"]["spectral_radius"],
            input_scale=model["config"]["input_scale"],
        )
        for h, model in models.items()
    }
    for grid_id, group in data.groupby("grid_id", sort=False):
        for h, model in sorted(models.items()):
            vals = _log1p_count_and_hydro(group[model["columns"]].to_numpy(float), model["columns"])
            scaled = _scale(vals, model["lo"], model["hi"])
            config = model["config"]
            emitted, _ = crc_stateful_features(
                np.vstack([scaled, scaled[-1]]), units=model["units"], seed=model["seed"], sparse=True,
                density=config["density"], spectral_radius=config["spectral_radius"],
                input_scale=config["input_scale"], leak_rate=config["leak_rate"],
                reservoir=reservoirs[h],
            )
            t = len(group) - 1
            pred_scaled = model["readout"].predict(emitted[t:t+1])[0]
            log_pred = (pred_scaled + 1) * (model["hi"][0] - model["lo"][0]) / 2 + model["lo"][0]
            output.append({"grid_id": grid_id, "origin_date": group.date.iloc[t], "horizon": f"T+{h}",
                           "target_date": group.date.iloc[t] + pd.Timedelta(days=h),
                           "hotspot_count_prediction": max(0.0, float(np.expm1(log_pred))),
                           "status": "pending", "supported": False})
    return pd.DataFrame(output)


def evaluate_holdout(frame: pd.DataFrame, models):
    """Rolling-origin evaluation whose target dates are strictly after the train cutoff.

    At each validation origin, observed features through that origin are used.
    This simulates issuing a fresh forecast each day, not a single fixed-origin
    multi-step forecast. Metrics are pooled over grid/date pairs per horizon.
    """
    data = validate_daily_data(frame)
    if not models:
        raise ValueError("models must not be empty")
    output = []
    reservoirs = {
        h: build_crc_reservoir(
            len(model["columns"]), units=model["units"], seed=model["seed"], sparse=True,
            density=model["config"]["density"], spectral_radius=model["config"]["spectral_radius"],
            input_scale=model["config"]["input_scale"],
        )
        for h, model in models.items()
    }
    for h, model in sorted(models.items()):
        cutoff = pd.Timestamp(model["train_end_date"])
        cols = model["columns"]
        for grid_id, group in data.groupby("grid_id", sort=False):
            vals = _log1p_count_and_hydro(group[cols].to_numpy(float), cols)
            scaled = _scale(vals, model["lo"], model["hi"])
            config = model["config"]
            emitted, _ = crc_stateful_features(
                np.vstack([scaled, scaled[-1]]), units=model["units"], seed=model["seed"], sparse=True,
                density=config["density"], spectral_radius=config["spectral_radius"],
                input_scale=config["input_scale"], leak_rate=config["leak_rate"],
                reservoir=reservoirs[h],
            )
            for t in range(1, len(group) - h):
                target_i = t + h
                target_date = pd.Timestamp(group.date.iloc[target_i])
                if target_date <= cutoff:
                    continue
                pred_scaled = float(model["readout"].predict(emitted[t:t+1])[0])
                log_pred = (
                    (pred_scaled + 1) * (model["hi"][0] - model["lo"][0]) / 2
                    + model["lo"][0]
                )
                prediction = max(0.0, float(np.expm1(log_pred)))
                actual = float(group.hotspot_count.iloc[target_i])
                persistence = float(group.hotspot_count.iloc[t])
                output.append({
                    "grid_id": str(grid_id),
                    "origin_date": pd.Timestamp(group.date.iloc[t]),
                    "target_date": target_date,
                    "horizon": f"T+{h}",
                    "actual_hotspot_count": actual,
                    "crc_prediction": prediction,
                    "persistence_prediction": persistence,
                    "train_end_date": cutoff,
                })
    predictions = pd.DataFrame(output)
    if predictions.empty:
        raise ValueError("No chronological holdout samples available for evaluation")
    rows = []
    for horizon, group in predictions.groupby("horizon", sort=True):
        error = group.crc_prediction.to_numpy(float) - group.actual_hotspot_count.to_numpy(float)
        baseline_error = group.persistence_prediction.to_numpy(float) - group.actual_hotspot_count.to_numpy(float)
        mae = float(np.mean(np.abs(error)))
        baseline_mae = float(np.mean(np.abs(baseline_error)))
        rows.append({
            "horizon": horizon,
            "n_grid_date_samples": int(len(group)),
            "n_grid_cells": int(group.grid_id.nunique()),
            "holdout_start": group.target_date.min(),
            "holdout_end": group.target_date.max(),
            "mae": mae,
            "rmse": float(np.sqrt(np.mean(error ** 2))),
            "persistence_mae": baseline_mae,
            "persistence_rmse": float(np.sqrt(np.mean(baseline_error ** 2))),
            "mae_improvement_vs_persistence_pct": (
                float(100 * (baseline_mae - mae) / baseline_mae)
                if baseline_mae > 0 else float("nan")
            ),
            "status": "holdout_evaluated_not_yet_operational",
            "supported": False,
        })
    return predictions, pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="prepared CSV or Parquet")
    parser.add_argument("--model", default="crc_models.pkl")
    parser.add_argument("--predictions", default="crc_predictions.csv")
    parser.add_argument("--holdout-predictions", default="crc_holdout_predictions.csv")
    parser.add_argument("--evaluation", default="crc_holdout_metrics.csv")
    parser.add_argument("--train-fraction", type=float, default=.8)
    parser.add_argument("--units", type=int, default=None, help="Override tuned per-horizon CRC unit counts")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    source = Path(args.input)
    frame = pd.read_parquet(source) if source.suffix.lower() in (".parquet", ".pq") else pd.read_csv(source)
    models = fit_models(frame, args.train_fraction, args.units, args.seed)
    with open(args.model, "wb") as f: pickle.dump(models, f)
    predict_models(frame, models).to_csv(args.predictions, index=False)
    holdout_predictions, metrics = evaluate_holdout(frame, models)
    holdout_predictions.to_csv(args.holdout_predictions, index=False)
    metrics.to_csv(args.evaluation, index=False)
    print(
        f"fit {len(models)} direct models (all pending); wrote {args.model}, "
        f"{args.predictions}, {args.holdout_predictions}, and {args.evaluation}"
    )

if __name__ == "__main__":
    main()
