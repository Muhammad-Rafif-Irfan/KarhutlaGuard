"""Expanded validation-only hyperparameter search for daily Karhutla forecasting.

Searches model-specific architecture, temporal context, optimization, regularization,
reservoir dynamics, and readout priors. The chronological test period is never used.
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
FOLD_STARTS = (365, 425, 485)


def recurrent_fit(kind, xtr, ytr, xval, yval, cfg, seed, epochs, patience):
    torch.manual_seed(seed)
    np.random.seed(seed)
    torch.set_num_threads(1)
    model = RecurrentRegressor(
        kind, xtr.shape[-1], cfg["units"],
        num_layers=cfg["layers"], dropout=cfg["dropout"]
    )
    optimizer_cls = torch.optim.AdamW if cfg["optimizer"] == "AdamW" else torch.optim.Adam
    optimizer = optimizer_cls(
        model.parameters(), lr=cfg["lr"], weight_decay=cfg["weight_decay"]
    )
    loss_fn = nn.MSELoss()
    xt = torch.tensor(xtr, dtype=torch.float32)
    yt = torch.tensor(ytr, dtype=torch.float32)
    xv = torch.tensor(xval, dtype=torch.float32)
    yv = torch.tensor(yval, dtype=torch.float32)
    batch_size = min(cfg["batch_size"], len(xt))
    rng = np.random.default_rng(seed)
    best_state, best_loss, stale = None, float("inf"), 0

    for _ in range(epochs):
        model.train()
        order = rng.permutation(len(xt))
        for start in range(0, len(order), batch_size):
            idx = torch.as_tensor(order[start:start + batch_size], dtype=torch.long)
            optimizer.zero_grad()
            loss = loss_fn(model(xt[idx]), yt[idx])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), cfg["grad_clip"])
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


def candidate_configs(model):
    if model == "CRC Sparse":
        base = [
            (32,.05,.5,.25), (32,.10,.9,.5), (64,.05,.9,.25),
            (64,.10,.5,.5), (64,.10,.9,1.0), (64,.20,.5,1.0),
            (64,.30,1.1,.5), (128,.05,.9,.25), (128,.10,.9,.5),
            (128,.20,.7,.5), (128,.10,1.2,1.0), (256,.05,.9,.25),
        ]
        priors = [
            (1e-6,1e-6,1e-6,1e-6),
            (1e-4,1e-6,1e-4,1e-6),
            (1e-3,1e-3,1e-3,1e-3),
        ]
        return [
            {"units":u,"density":d,"spectral_radius":sr,"input_scale":ins,
             "alpha_1":a1,"alpha_2":a2,"lambda_1":l1,"lambda_2":l2}
            for i,(u,d,sr,ins) in enumerate(base)
            for a1,a2,l1,l2 in [priors[i % len(priors)]]
        ]

    if model in ("RNN", "GRU", "LSTM"):
        raw = [
            (16,7,.001,1e-5,0.0,1,"Adam",32),
            (32,7,.001,1e-4,0.0,1,"Adam",32),
            (32,14,.001,1e-4,0.1,1,"Adam",32),
            (64,14,.001,1e-4,0.0,1,"Adam",32),
            (64,28,.001,1e-4,0.1,1,"Adam",32),
            (128,14,.0005,1e-4,0.1,1,"AdamW",32),
            (32,28,.003,1e-4,0.0,1,"Adam",16),
            (64,7,.003,1e-5,0.1,1,"AdamW",16),
            (128,28,.001,1e-3,0.2,1,"AdamW",32),
            (32,14,.001,1e-4,0.2,2,"Adam",32),
            (64,14,.0005,1e-4,0.2,2,"AdamW",32),
            (64,28,.003,1e-4,0.1,2,"Adam",16),
        ]
        return [
            {"units":u,"lookback":lb,"lr":lr,"weight_decay":wd,
             "dropout":drop,"layers":layers,"optimizer":opt,
             "batch_size":bs,"grad_clip":1.0}
            for u,lb,lr,wd,drop,layers,opt,bs in raw
        ]

    if model == "Ridge-AR":
        return [
            {"alpha":a,"lookback":lb}
            for lb in (7,14,28)
            for a in (.001,.01,.1,1.0,10.0,100.0)
        ]
    raise ValueError(model)


def evaluate_trial(model_name, cfg, horizon, folds, values, seed, epochs, patience):
    fold_scores = []
    for _, train_end, val_end in folds:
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
            readout = BayesianRidge(
                alpha_1=cfg["alpha_1"], alpha_2=cfg["alpha_2"],
                lambda_1=cfg["lambda_1"], lambda_2=cfg["lambda_2"],
            ).fit(features[train_origins], ytr)
            pred = readout.predict(features[val_origins])
        elif model_name == "Ridge-AR":
            reg = Ridge(alpha=cfg["alpha"]).fit(xtr.reshape(len(xtr), -1), ytr)
            pred = reg.predict(xval.reshape(len(xval), -1))
        else:
            net = recurrent_fit(model_name, xtr, ytr, xval, yval,
                                cfg, seed, epochs, patience)
            with torch.no_grad():
                pred = net(torch.tensor(xval, dtype=torch.float32)).numpy()

        fold_scores.append(float(np.sqrt(np.mean((pred - yval) ** 2))))
    return float(np.mean(fold_scores)), float(np.std(fold_scores, ddof=1))


def run(args):
    values, dates, features = load_data(Path(args.data))
    folds = []
    for i, train_end in enumerate(FOLD_STARTS):
        val_end = train_end + 60
        if val_end <= len(values):
            folds.append((i + 1, train_end, val_end))
    if len(folds) != len(FOLD_STARTS):
        raise ValueError("Expanded tuning requires all three chronological 60-day validation folds.")
    print(f"DATA {dates.iloc[0].date()}..{dates.iloc[-1].date()} rows={len(values)} features={features}")
    print("Validation folds:", [(a, str(dates.iloc[b].date()), str(dates.iloc[c-1].date()))
                                for a,b,c in folds])
    print(f"Seeds: {args.seeds}; epochs: {args.epochs}; patience: {args.patience}")

    rows = []
    models = ("CRC Sparse", "RNN", "GRU", "LSTM", "Ridge-AR")
    for model_name in models:
        configs = candidate_configs(model_name)
        for horizon in HORIZONS:
            for trial, cfg in enumerate(configs, 1):
                seed_scores = []
                for seed in range(args.seeds):
                    score, spread = evaluate_trial(
                        model_name, cfg, horizon, folds, values,
                        args.seed + seed, args.epochs, args.patience
                    )
                    seed_scores.append(score)
                rows.append({
                    "model":model_name,"horizon":horizon,"trial":trial,
                    "validation_rmse_log1p":float(np.mean(seed_scores)),
                    "seed_std":float(np.std(seed_scores,ddof=1)) if len(seed_scores)>1 else 0.0,
                    "config":json.dumps(cfg,sort_keys=True),
                })
                print(f"{model_name} T+{horizon} {trial}/{len(configs)} "
                      f"mean_val_RMSE={np.mean(seed_scores):.6f} cfg={cfg}",flush=True)

    out = Path(args.out)
    out.mkdir(parents=True,exist_ok=True)
    raw = pd.DataFrame(rows).sort_values(
        ["model","horizon","validation_rmse_log1p"]
    )
    raw.to_csv(out/"tuning_trials.csv",index=False)
    best = raw.groupby(["model","horizon"],as_index=False).first()
    best.to_csv(out/"best_hyperparameters.csv",index=False)
    print("\nBEST VALIDATION CONFIGURATIONS")
    print(best[["model","horizon","validation_rmse_log1p","seed_std","config"]].to_string(index=False))
    print(f"Saved {len(raw)} trial summaries to {out}")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",default="data/processed/daily_national_2024_2025.csv")
    parser.add_argument("--out",default="tuning_results")
    parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--seeds",type=int,default=2)
    parser.add_argument("--epochs",type=int,default=80)
    parser.add_argument("--patience",type=int,default=10)
    run(parser.parse_args())
