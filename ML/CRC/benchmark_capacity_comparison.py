"""Capacity benchmark: CRC Sparse vs Elman RNN vs LSTM.

Follows the user's supplied qru_leptospirosis_chiprs.py benchmark protocol:
12 unit sizes, three rolling folds (180/30/30), three seeds, train-only
MinMax scaling to [-1, 1], BayesianRidge reservoir readout, and early stopping
for neural models. The current repository input is the national daily
KarhutlaGuard aggregate, not the Philippines weekly leptospirosis/CHIRPS data.
"""
from __future__ import annotations
import argparse
import random
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import torch
from torch import nn
from sklearn.linear_model import BayesianRidge
from ML.CRC.crc_sparse import crc_stateful_features

UNITS = [32, 50, 64, 80, 100, 128, 150, 200, 256, 300, 350, 400]
FOLDS = [(180, 30, 30), (180, 30, 30), (180, 30, 30)]
MODELS = ["CRC Sparse", "RNN", "LSTM"]


class ElmanNet(nn.Module):
    def __init__(self, input_size: int, hidden: int):
        super().__init__()
        self.rnn = nn.RNN(input_size, hidden, nonlinearity="tanh", batch_first=True)
        self.head = nn.Linear(hidden, 1)

    def forward(self, x):
        out, _ = self.rnn(x)
        return self.head(out[:, -1, :]).squeeze(-1)


class LSTMNet(nn.Module):
    def __init__(self, input_size: int, hidden: int):
        super().__init__()
        self.lstm = nn.LSTM(input_size, hidden, batch_first=True)
        self.head = nn.Linear(hidden, 1)

    def forward(self, x):
        out, _ = self.lstm(x)
        return self.head(out[:, -1, :]).squeeze(-1)


def load_data(path: Path):
    df = pd.read_csv(path, parse_dates=["date"]).sort_values("date")
    required = {"date", "hotspot_count"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    # Keep the national daily aggregate as one series, matching the prior smoke run.
    if "grid_id" in df.columns and df.grid_id.nunique() != 1:
        raise ValueError("This benchmark expects the national aggregate (one grid_id).")
    exog = [c for c in ("t2m_c", "precipitation_mm", "soil_water_l1") if c in df.columns]
    cols = ["hotspot_count"] + exog
    data = df[cols].apply(pd.to_numeric, errors="coerce")
    valid = data.notna().all(axis=1)
    data = data.loc[valid]
    dates = df.loc[valid, "date"]
    if (data.hotspot_count < 0).any():
        raise ValueError("hotspot_count must be nonnegative")
    raw = data.to_numpy(dtype=float, copy=True)
    for i, name in enumerate(cols):
        normalized = "".join(ch for ch in name.lower() if ch.isalnum())
        if i == 0 or any(token in normalized for token in ("rain", "precip", "runoff")):
            raw[:, i] = np.log1p(np.maximum(raw[:, i], 0.0))
    return raw, dates.reset_index(drop=True), cols


def scale_fold(z: np.ndarray, train_end: int):
    lo, hi = z[:train_end].min(axis=0), z[:train_end].max(axis=0)
    if hi[0] <= lo[0]:
        raise ValueError("Training target is constant in this fold")
    span = np.where(hi - lo > 1e-12, hi - lo, 1.0)
    scaled = 2 * (z - lo) / span - 1
    scaled[:, hi - lo <= 1e-12] = 0.0
    return scaled, lo, hi


def inverse_target(values, lo, hi):
    return (values + 1.0) * (hi - lo) / 2.0 + lo


def fit_neural(name, xtr, ytr, xval, yval, units, seed, epochs, patience=12):
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    model = ElmanNet(xtr.shape[1], units) if name == "RNN" else LSTMNet(xtr.shape[1], units)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01, weight_decay=1e-4)
    loss_fn = nn.MSELoss()
    xt = torch.tensor(xtr[:, None, :], dtype=torch.float32)
    yt = torch.tensor(ytr, dtype=torch.float32)
    xv = torch.tensor(xval[:, None, :], dtype=torch.float32)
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
        if val_loss < best_loss - 1e-6:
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


def run(args):
    z, dates, feature_cols = load_data(Path(args.data))
    print(f"DATA rows={len(z)} dates={dates.min().date()}..{dates.max().date()} features={feature_cols}")
    rows = []
    for fold_id, (train_n, val_n, test_n) in enumerate(FOLDS, start=1):
        s = (fold_id - 1) * test_n
        e_tr, e_v, e_te = s + train_n, s + train_n + val_n, s + train_n + val_n + test_n
        if e_te >= len(z):
            raise ValueError(f"Fold {fold_id} needs at least {e_te + 1} rows; found {len(z)}")
        scaled, lo, hi = scale_fold(z[:e_te + 1], e_tr)
        y_all = scaled[1:, 0]
        y_train, y_val = y_all[s:e_tr], y_all[e_tr:e_v]
        y_true_log = z[1:, 0][e_v:e_te]
        test_start, test_end = dates.iloc[e_v + 1], dates.iloc[e_te]
        print(f"FOLD {fold_id}: train={train_n} val={val_n} test={test_n} test_dates={test_start.date()}..{test_end.date()}")
        for model_name in MODELS:
            for units in UNITS:
                for seed in range(args.seeds):
                    if model_name == "CRC Sparse":
                        features, fixed = crc_stateful_features(scaled, units, seed, sparse=True)
                        reg = BayesianRidge().fit(features[s:e_tr], y_train)
                        pred_scaled = reg.predict(features[e_v:e_te])
                        trainable = features.shape[1] + 1
                    else:
                        x_all = scaled[:-1, :]
                        net = fit_neural(model_name, x_all[s:e_tr], y_train,
                                         x_all[e_tr:e_v], y_val, units, seed, args.epochs)
                        with torch.no_grad():
                            pred_scaled = net(torch.tensor(x_all[e_v:e_te, None, :],
                                                            dtype=torch.float32)).numpy()
                        fixed = 0
                        trainable = sum(p.numel() for p in net.parameters() if p.requires_grad)
                    pred_log = inverse_target(pred_scaled, lo[0], hi[0])
                    actual_log = y_true_log
                    rmse_log = float(np.sqrt(np.mean((pred_log - actual_log) ** 2)))
                    # Report RMSE in original hotspot-count units as a supplementary metric.
                    rmse_count = float(np.sqrt(np.mean((np.expm1(pred_log) - np.expm1(actual_log)) ** 2)))
                    rows.append({
                        "model": model_name, "units": units, "fold": fold_id, "seed": seed,
                        "rmse_log1p": rmse_log, "rmse_count": rmse_count,
                        "trainable": int(trainable), "fixed": int(fixed),
                        "total_params": int(trainable + fixed),
                        "test_start": str(test_start.date()), "test_end": str(test_end.date()),
                    })
            print(f"  completed {model_name}")
    raw = pd.DataFrame(rows)
    summary = (raw.groupby(["model", "units"], as_index=False)
               .agg(mean_rmse_log1p=("rmse_log1p", "mean"),
                    std_rmse_log1p=("rmse_log1p", "std"),
                    mean_rmse_count=("rmse_count", "mean"),
                    std_rmse_count=("rmse_count", "std"),
                    trainable=("trainable", "mean"), fixed=("fixed", "mean"),
                    total_params=("total_params", "mean")))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    raw.to_csv(out / "benchmark_raw.csv", index=False)
    summary.to_csv(out / "benchmark_summary.csv", index=False)
    for xcol, filename, xlabel in [
        ("units", "rmse_vs_units.png", "Latent Units (State Size)"),
        ("total_params", "rmse_vs_total_params.png", "Total Parameters (Trainable + Fixed)"),
        ("trainable", "rmse_vs_trainable_params.png", "Trainable Parameters"),
        ("fixed", "rmse_vs_fixed_params.png", "Fixed Reservoir Parameters"),
    ]:
        fig, ax = plt.subplots(figsize=(8.5, 5.2))
        for name, group in summary.groupby("model"):
            if xcol == "fixed" and (group[xcol] == 0).all():
                continue
            group = group.sort_values(xcol)
            ax.plot(group[xcol], group.mean_rmse_log1p, marker="o", label=name)
        ax.set_xlabel(xlabel)
        ax.set_ylabel("Test RMSE (log1p)")
        ax.set_title(f"KarhutlaGuard National Daily Benchmark — RMSE vs {xlabel}")
        ax.grid(True, alpha=.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out / filename, dpi=160)
        plt.close(fig)
    best = summary.loc[summary.groupby("model").mean_rmse_log1p.idxmin()]
    print("\nBEST PER MODEL")
    print(best[["model", "units", "mean_rmse_log1p", "std_rmse_log1p",
                "mean_rmse_count", "trainable", "fixed", "total_params"]].to_string(index=False))
    print("\nSUMMARY")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/processed/daily_national_2024_2025.csv")
    parser.add_argument("--out", default="benchmark_results")
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--epochs", type=int, default=300)
    run(parser.parse_args())
