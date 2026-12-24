"""Validation-only hyperparameter screening for national daily Karhutla series.

No test period is used here. Selects one configuration per model and horizon
using mean rolling validation RMSE on log1p hotspot counts.
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn
from sklearn.linear_model import BayesianRidge, Ridge

from ML.CRC.crc_sparse import crc_stateful_features
from ML.CRC.benchmark_capacity_comparison import (
    RecurrentRegressor, load_data, scale_fold, make_samples, parameter_count,
)

HORIZONS = (1, 3, 7)


def recurrent_fit(kind, xtr, ytr, xval, yval, cfg, seed, epochs=60, patience=8):
    torch.manual_seed(seed)
    np.random.seed(seed)
    torch.set_num_threads(1)
    model = RecurrentRegressor(kind, xtr.shape[-1], cfg["units"])
    optimizer = torch.optim.Adam(
        model.parameters(), lr=cfg["lr"], weight_decay=cfg["weight_decay"]
    )
    loss_fn = nn.MSELoss()
    xt = torch.tensor(xtr, dtype=torch.float32)
    yt = torch.tensor(ytr, dtype=torch.float32)
    xv = torch.tensor(xval, dtype=torch.float32)
    yv = torch.tensor(yval, dtype=torch.float32)
    best_state, best_loss, stale = None, float("inf"), 0
    for _ in range(epochs):
        model.train()
        optimizer.zero_grad()
        loss = loss_fn(model(xt), yt)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        model.eval()
        with torch.no_grad():
            val_loss = float(loss_fn(model(xv), yv).item())
        if val_loss < best_loss - 1e-7:
            best_loss = val_loss
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
            stale = 0
        else:
            stale += 1
            if stale >= patience:
                break
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    return model


def configs_for(model):
    if model == "CRC Sparse":
        return [
            {"units": u, "density": d, "spectral_radius": r, "input_scale": s}
            for u, d, r, s in [
                (32, .10, .5, .5), (64, .10, .9, .5),
                (64, .20, .5, 1.0), (128, .05, .9, .25),
                (128, .10, 1.1, .5), (64, .05, 1.1, 1.0),
            ]
        ]
    return [
        {"units": u, "lr": lr, "weight_decay": wd, "lookback": lb}
        for u, lr, wd, lb in [
            (16, .001, 1e-4, 7), (32, .001, 1e-4, 14),
            (64, .001, 1e-4, 14), (32, .003, 1e-4, 28),
            (64, .003, 1e-4, 7), (16, .003, 1e-5, 14),
        ]
    ]


def evaluate_trial(model_name, cfg, horizon, folds, values, seed, epochs, patience):
    fold_scores = []
    for fold_id, train_end, val_end in folds:
        scaled, lo, hi = scale_fold(values, train_end)
        lookback = cfg.get("lookback", 14)
        train_targets = np.arange(lookback - 1 + horizon, train_end)
        val_targets = np.arange(train_end, val_end)
        xtr, ytr, train_origins = make_samples(scaled, train_targets, horizon, lookback)
        xval, yval, val_origins = make_samples(scaled, val_targets, horizon, lookback)

        if model_name == "CRC Sparse":
            features, _ = crc_stateful_features(
                scaled, units=cfg["units"], seed=seed, sparse=True,
                density=cfg["density"], spectral_radius=cfg["spectral_radius"],
                input_scale=cfg["input_scale"],
            )
            readout = BayesianRidge().fit(features[train_origins], ytr)
            pred = readout.predict(features[val_origins])
        elif model_name == "Ridge-AR":
            reg = Ridge(alpha=cfg["alpha"]).fit(xtr.reshape(len(xtr), -1), ytr)
            pred = reg.predict(xval.reshape(len(xval), -1))
        else:
            net = recurrent_fit(model_name, xtr, ytr, xval, yval, cfg,
                                seed, epochs, patience)
            with torch.no_grad():
                pred = net(torch.tensor(xval, dtype=torch.float32)).numpy()

        # Score in scaled/log1p space to avoid extreme counts dominating tuning.
        fold_scores.append(float(np.sqrt(np.mean((pred - yval) ** 2))))
    return float(np.mean(fold_scores)), float(np.std(fold_scores, ddof=1)) if len(fold_scores) > 1 else 0.0


def run(args):
    values, dates, features = load_data(Path(args.data))
    folds = []
    for i, train_end in enumerate((365, 425, 485)):
        val_end = train_end + 60
        if val_end <= len(values):
            folds.append((i + 1, train_end, val_end))
    if len(folds) < 3:
        raise ValueError("Tuning requires at least three 60-day chronological validation folds.")
    print(f"DATA {dates.iloc[0].date()}..{dates.iloc[-1].date()} rows={len(values)} features={features}")
    print("Validation folds:", [(a, str(dates.iloc[b].date()), str(dates.iloc[c-1].date()))
                                for a, b, c in folds])

    models = ("CRC Sparse", "RNN", "GRU", "LSTM", "Ridge-AR")
    rows = []
    for model_name in models:
        configs = ([{"alpha": a} for a in (.01, .1, 1.0, 10.0, 100.0)]
                   if model_name == "Ridge-AR" else configs_for(model_name))
        for horizon in HORIZONS:
            for trial, cfg in enumerate(configs, 1):
                score, spread = evaluate_trial(
                    model_name, cfg, horizon, folds, values,
                    args.seed, args.epochs, args.patience
                )
                rows.append({
                    "model": model_name, "horizon": horizon, "trial": trial,
                    "validation_rmse_log1p": score, "fold_std": spread,
                    "config": json.dumps(cfg, sort_keys=True),
                })
                print(f"{model_name} T+{horizon} trial {trial}/{len(configs)} "
                      f"RMSE={score:.6f} cfg={cfg}", flush=True)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    raw = pd.DataFrame(rows).sort_values(
        ["model", "horizon", "validation_rmse_log1p"]
    )
    raw.to_csv(out / "tuning_trials.csv", index=False)
    best = raw.groupby(["model", "horizon"], as_index=False).first()
    best.to_csv(out / "best_hyperparameters.csv", index=False)
    print("\nBEST VALIDATION CONFIGURATIONS")
    print(best[["model", "horizon", "validation_rmse_log1p", "config"]].to_string(index=False))
    print(f"Saved tuning results to {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/processed/daily_national_2024_2025.csv")
    parser.add_argument("--out", default="tuning_results")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--patience", type=int, default=8)
    run(parser.parse_args())
