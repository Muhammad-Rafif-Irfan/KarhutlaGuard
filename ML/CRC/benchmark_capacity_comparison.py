"""Leakage-aware daily benchmark for KarhutlaGuard.

Models: CRC Sparse, Elman RNN, GRU, LSTM, Ridge-AR,
Persistence, and 7-day seasonal-naive baseline.

Uses expanding-window rolling evaluation over the full available daily series.
Recurrent models receive a real lookback sequence (default 14 days), not one
isolated timestep. Scaling is fit independently on each fold's training period.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from torch import nn
from sklearn.linear_model import BayesianRidge, Ridge

from ML.CRC.crc_sparse import crc_stateful_features

UNITS = [32, 50, 64, 80, 100, 128, 150, 200, 256, 300, 350, 400]
HORIZONS = (1, 3, 7)
LOOKBACK = 14
TRAIN_DAYS = 365
VALID_DAYS = 60
TEST_DAYS = 60
SEEDS = (0, 1, 2)
CAPACITY_MODELS = ("CRC Sparse", "RNN", "GRU", "LSTM")
BASELINE_MODELS = ("Ridge-AR", "Persistence", "Seasonal Naive-7")


class RecurrentRegressor(nn.Module):
    def __init__(self, kind: str, input_size: int, hidden: int,
                 num_layers: int = 1, dropout: float = 0.0):
        super().__init__()
        recurrent_dropout = dropout if num_layers > 1 else 0.0
        if kind == "RNN":
            self.recurrent = nn.RNN(input_size, hidden, nonlinearity="tanh",
                                    num_layers=num_layers, dropout=recurrent_dropout,
                                    batch_first=True)
        elif kind == "GRU":
            self.recurrent = nn.GRU(input_size, hidden, num_layers=num_layers,
                                    dropout=recurrent_dropout, batch_first=True)
        elif kind == "LSTM":
            self.recurrent = nn.LSTM(input_size, hidden, num_layers=num_layers,
                                     dropout=recurrent_dropout, batch_first=True)
        else:
            raise ValueError(f"Unknown recurrent model: {kind}")
        self.head = nn.Linear(hidden, 1)

    def forward(self, x):
        out, _ = self.recurrent(x)
        return self.head(out[:, -1, :]).squeeze(-1)


def load_data(path: Path):
    df = pd.read_csv(path, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
    required = {"date", "hotspot_count"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    if "grid_id" in df and df.grid_id.nunique() != 1:
        raise ValueError("Expected the legacy national aggregate with exactly one grid_id.")
    if df.date.duplicated().any():
        raise ValueError("Duplicate dates found.")
    expected = pd.date_range(df.date.min(), df.date.max(), freq="D")
    if not df.date.equals(pd.Series(expected, name="date")):
        raise ValueError("Daily series contains missing or irregular dates; resolve coverage first.")

    exog = [c for c in ("t2m_c", "precipitation_mm", "soil_water_l1") if c in df.columns]
    columns = ["hotspot_count"] + exog
    values = df[columns].apply(pd.to_numeric, errors="coerce")
    if values.isna().any().any():
        raise ValueError("Missing values in model features; benchmark will not silently impute.")
    if (values.hotspot_count < 0).any():
        raise ValueError("hotspot_count must be nonnegative.")
    raw = values.to_numpy(dtype=float, copy=True)
    for i, name in enumerate(columns):
        normalized = "".join(ch for ch in name.lower() if ch.isalnum())
        if i == 0 or any(token in normalized for token in ("rain", "precip", "runoff")):
            raw[:, i] = np.log1p(np.maximum(raw[:, i], 0.0))
    return raw, df.date, columns


def scale_fold(values: np.ndarray, train_end: int):
    lo = values[:train_end].min(axis=0)
    hi = values[:train_end].max(axis=0)
    if hi[0] - lo[0] <= 1e-12:
        raise ValueError("Training target is constant.")
    span = np.where(hi - lo > 1e-12, hi - lo, 1.0)
    scaled = 2.0 * (values - lo) / span - 1.0
    scaled[:, hi - lo <= 1e-12] = 0.0
    return scaled, lo, hi


def inverse_target(scaled, lo, hi):
    return (np.asarray(scaled) + 1.0) * (hi - lo) / 2.0 + lo


def make_samples(scaled, target_indices, horizon, lookback):
    origins = np.asarray(target_indices, dtype=int) - horizon
    if np.any(origins - lookback + 1 < 0):
        raise ValueError("Lookback exceeds available history.")
    x = np.stack([scaled[o - lookback + 1:o + 1] for o in origins])
    y = scaled[np.asarray(target_indices, dtype=int), 0]
    return x, y, origins


def fit_recurrent(kind, x_train, y_train, x_val, y_val, units, seed, epochs, patience):
    torch.manual_seed(seed)
    np.random.seed(seed)
    torch.set_num_threads(1)
    model = RecurrentRegressor(kind, x_train.shape[-1], units)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.003, weight_decay=1e-4)
    loss_fn = nn.MSELoss()
    xt = torch.tensor(x_train, dtype=torch.float32)
    yt = torch.tensor(y_train, dtype=torch.float32)
    xv = torch.tensor(x_val, dtype=torch.float32)
    yv = torch.tensor(y_val, dtype=torch.float32)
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


def parameter_count(model):
    return int(sum(p.numel() for p in model.parameters() if p.requires_grad))


def score_rows(model_name, units, fold_id, horizon, seed, actual_log, pred_log,
               dates, trainable, fixed=0):
    actual_count = np.maximum(0.0, np.expm1(actual_log))
    pred_count = np.maximum(0.0, np.expm1(pred_log))
    err_log = pred_log - actual_log
    err_count = pred_count - actual_count
    return {
        "model": model_name, "units": units, "fold": fold_id,
        "horizon": horizon, "seed": seed,
        "rmse_log1p": float(np.sqrt(np.mean(err_log ** 2))),
        "mae_log1p": float(np.mean(np.abs(err_log))),
        "rmse_count": float(np.sqrt(np.mean(err_count ** 2))),
        "mae_count": float(np.mean(np.abs(err_count))),
        "trainable": int(trainable), "fixed": int(fixed),
        "total_params": int(trainable + fixed),
        "test_start": str(dates.iloc[0].date()),
        "test_end": str(dates.iloc[-1].date()),
        "n_test": int(len(actual_log)),
    }


def run(args):
    values, dates, columns = load_data(Path(args.data))
    n = len(values)
    lookback = args.lookback
    first_train = args.train_days
    if n < first_train + args.valid_days + args.test_days:
        raise ValueError("Not enough observations for one configured train/validation/test fold.")

    print(f"DATA rows={n}, range={dates.iloc[0].date()}..{dates.iloc[-1].date()}, features={columns}")
    print(f"PROTOCOL expanding rolling-origin; train={args.train_days}d, "
          f"validation={args.valid_days}d, test={args.test_days}d, lookback={lookback}d")
    print(f"MODELS={CAPACITY_MODELS + BASELINE_MODELS}; horizons={HORIZONS}; "
          f"units={UNITS}; seeds={args.seeds}")

    rows = []
    fold_id = 0
    train_end = first_train
    while train_end + args.valid_days + args.test_days <= n:
        fold_id += 1
        val_end = train_end + args.valid_days
        test_end = min(val_end + args.test_days, n)
        # Extend the final test block by a short remainder so the last dates
        # are not discarded merely because fewer than one full step remains.
        if 0 < n - test_end < args.step_days:
            test_end = n
        print(f"\nFOLD {fold_id}: train {dates.iloc[0].date()}..{dates.iloc[train_end-1].date()} | "
              f"validation {dates.iloc[train_end].date()}..{dates.iloc[val_end-1].date()} | "
              f"test {dates.iloc[val_end].date()}..{dates.iloc[test_end-1].date()}")
        scaled, lo, hi = scale_fold(values, train_end)

        # Cache each causal reservoir once per fold. Its states are reused for
        # T+1/T+3/T+7; recomputing eigendecompositions for every horizon is wasteful.
        reservoir_cache = {}
        for model_name, sparse in (("CRC Sparse", True),):
            for units in UNITS:
                for seed in range(args.seeds):
                    reservoir_cache[(model_name, units, seed)] = crc_stateful_features(
                        scaled, units, seed, sparse=sparse
                    )

        for horizon in HORIZONS:
            train_targets = np.arange(lookback - 1 + horizon, train_end)
            val_targets = np.arange(train_end, val_end)
            test_targets = np.arange(val_end, test_end)
            test_targets = test_targets[test_targets - horizon >= lookback - 1]
            if not len(train_targets) or not len(val_targets) or not len(test_targets):
                raise ValueError(f"Insufficient samples in fold {fold_id}, T+{horizon}.")
            xtr, ytr, train_origins = make_samples(scaled, train_targets, horizon, lookback)
            xval, yval, val_origins = make_samples(scaled, val_targets, horizon, lookback)
            xtest, ytest, test_origins = make_samples(scaled, test_targets, horizon, lookback)
            actual_log = values[test_targets, 0]
            test_dates = dates.iloc[test_targets]

            # Linear autoregression over the same 14-day multivariate window.
            ridge_xtr = xtr.reshape(len(xtr), -1)
            ridge_xval = xval.reshape(len(xval), -1)
            ridge_xtest = xtest.reshape(len(xtest), -1)
            ridge = Ridge(alpha=1.0).fit(ridge_xtr, ytr)
            ridge_pred = inverse_target(ridge.predict(ridge_xtest), lo[0], hi[0])
            rows.append(score_rows("Ridge-AR", 0, fold_id, horizon, -1, actual_log,
                                   ridge_pred, test_dates, ridge_xtr.shape[1] + 1))

            # Forecast baselines use only observations available at each origin.
            persistence_log = scaled[test_origins, 0]
            persistence_pred = inverse_target(persistence_log, lo[0], hi[0])
            rows.append(score_rows("Persistence", 0, fold_id, horizon, -1, actual_log,
                                   persistence_pred, test_dates, 0))
            seasonal_idx = test_targets - 7
            seasonal_pred = inverse_target(scaled[seasonal_idx, 0], lo[0], hi[0])
            rows.append(score_rows("Seasonal Naive-7", 0, fold_id, horizon, -1, actual_log,
                                   seasonal_pred, test_dates, 0))

            # Recurrent models receive full ordered lookback sequences.
            for model_name in ("RNN", "GRU", "LSTM"):
                for units in UNITS:
                    for seed in range(args.seeds):
                        model = fit_recurrent(model_name, xtr, ytr, xval, yval,
                                              units, seed, args.epochs, args.patience)
                        with torch.no_grad():
                            pred_scaled = model(torch.tensor(xtest, dtype=torch.float32)).numpy()
                        pred_log = inverse_target(pred_scaled, lo[0], hi[0])
                        rows.append(score_rows(model_name, units, fold_id, horizon, seed,
                                               actual_log, pred_log, test_dates,
                                               parameter_count(model)))
                print(f"  completed {model_name} T+{horizon}")

            # CRC reservoir state is causal: feature at origin t only depends
            # on observations up to t. Readout is fit only on training targets.
            for model_name, sparse in (("CRC Sparse", True),):
                for units in UNITS:
                    for seed in range(args.seeds):
                        features, fixed = reservoir_cache[(model_name, units, seed)]
                        train_fx = features[train_origins]
                        val_fx = features[val_origins]
                        test_fx = features[test_origins]
                        readout = BayesianRidge().fit(train_fx, ytr)
                        pred_scaled = readout.predict(test_fx)
                        pred_log = inverse_target(pred_scaled, lo[0], hi[0])
                        trainable = int(len(readout.coef_) + 1)
                        rows.append(score_rows(model_name, units, fold_id, horizon, seed,
                                               actual_log, pred_log, test_dates,
                                               trainable, fixed))
                print(f"  completed {model_name} T+{horizon}")

        train_end += args.step_days

    raw = pd.DataFrame(rows)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    raw.to_csv(out / "benchmark_raw.csv", index=False)

    summary = (raw.groupby(["model", "horizon", "units"], as_index=False)
               .agg(mean_rmse_log1p=("rmse_log1p", "mean"),
                    std_rmse_log1p=("rmse_log1p", "std"),
                    mean_mae_log1p=("mae_log1p", "mean"),
                    mean_rmse_count=("rmse_count", "mean"),
                    std_rmse_count=("rmse_count", "std"),
                    mean_mae_count=("mae_count", "mean"),
                    trainable=("trainable", "mean"),
                    fixed=("fixed", "mean"),
                    total_params=("total_params", "mean"),
                    folds=("fold", "nunique"),
                    seeds=("seed", "nunique")))
    summary.to_csv(out / "benchmark_summary.csv", index=False)

    winners = (summary.sort_values(["horizon", "mean_rmse_log1p"])
               .groupby("horizon", as_index=False).first())
    winners.to_csv(out / "best_model_per_horizon.csv", index=False)

    parameter_summary = (summary[summary["model"].isin(CAPACITY_MODELS)]
                         .groupby(["model", "units"], as_index=False)
                         ["total_params"].mean())
    fig, ax = plt.subplots(figsize=(13, 6))
    x = np.arange(len(UNITS))
    names = [name for name in CAPACITY_MODELS
             if name in set(parameter_summary["model"])]
    width = 0.8 / max(1, len(names))
    for i, name in enumerate(names):
        group = parameter_summary[parameter_summary.model == name].set_index("units").reindex(UNITS)
        ax.bar(x + (i - (len(names) - 1) / 2) * width,
               group.total_params.to_numpy(), width=width, label=name)
    ax.set_xticks(x, [str(v) for v in UNITS])
    ax.set_xlabel("Units / State Size")
    ax.set_ylabel("Total Parameters (trainable + fixed)")
    ax.set_title("Total Parameter Comparison by Unit Size")
    ax.grid(axis="y", alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "total_parameters_by_units.png", dpi=160)
    plt.close(fig)
    parameter_summary.to_csv(out / "total_parameters_by_units.csv", index=False)

    for horizon in HORIZONS:
        subset = summary[summary.horizon == horizon]
        for xcol, filename, xlabel in (
            ("units", f"rmse_vs_units_T{horizon}.png", "Units / State Size"),
            ("total_params", f"rmse_vs_parameters_T{horizon}.png", "Total Parameters"),
        ):
            fig, ax = plt.subplots(figsize=(9, 5.5))
            for name, group in subset.groupby("model"):
                group = group[group[xcol] > 0].sort_values(xcol)
                if len(group):
                    ax.plot(group[xcol], group.mean_rmse_log1p, marker="o", label=name)
            ax.set_xlabel(xlabel)
            ax.set_ylabel("Test RMSE (log1p hotspot count)")
            ax.set_title(f"KarhutlaGuard National Aggregate — T+{horizon}")
            ax.grid(True, alpha=0.3)
            ax.legend()
            fig.tight_layout()
            fig.savefig(out / filename, dpi=160)
            plt.close(fig)

    print("\nBEST MODEL PER HORIZON (mean across folds and seeds)")
    print(winners[["horizon", "model", "units", "mean_rmse_log1p",
                   "std_rmse_log1p", "mean_rmse_count", "mean_mae_count",
                   "total_params"]].to_string(index=False))
    print(f"\nSaved {len(raw)} benchmark records to {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/processed/daily_national_2024_2025.csv")
    parser.add_argument("--out", default="benchmark_results")
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--epochs", type=int, default=120)
    parser.add_argument("--patience", type=int, default=15)
    parser.add_argument("--lookback", type=int, default=14)
    parser.add_argument("--train-days", type=int, default=365)
    parser.add_argument("--valid-days", type=int, default=60)
    parser.add_argument("--test-days", type=int, default=60)
    parser.add_argument("--step-days", type=int, default=60)
    run(parser.parse_args())
