"""Chronological forecast comparison plotted directly over the holdout timeline."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import BayesianRidge, Ridge

from ML.CRC.crc_sparse import crc_stateful_features
from ML.CRC.benchmark_capacity_comparison import (
    fit_recurrent, load_data, scale_fold, make_samples, inverse_target,
)

HORIZONS = (1, 3, 7)


def run(args):
    values, dates, _ = load_data(Path(args.data))
    n = len(values)
    if n < args.train_days + args.valid_days + args.test_days:
        raise ValueError("Not enough observations for one configured fold.")

    rows = []
    train_end = args.train_days
    fold_id = 0
    while train_end + args.valid_days + args.test_days <= n:
        fold_id += 1
        val_end = train_end + args.valid_days
        test_end = min(val_end + args.test_days, n)
        if 0 < n - test_end < args.step_days:
            test_end = n

        scaled, lo, hi = scale_fold(values, train_end)
        reservoir, _ = crc_stateful_features(scaled, args.units, args.seed, sparse=True)
        print(f"FOLD {fold_id}: test {dates.iloc[val_end].date()}..{dates.iloc[test_end-1].date()}")

        for horizon in HORIZONS:
            train_targets = np.arange(args.lookback - 1 + horizon, train_end)
            val_targets = np.arange(train_end, val_end)
            test_targets = np.arange(val_end, test_end)
            test_targets = test_targets[test_targets - horizon >= args.lookback - 1]
            xtr, ytr, train_origins = make_samples(scaled, train_targets, horizon, args.lookback)
            xval, yval, _ = make_samples(scaled, val_targets, horizon, args.lookback)
            xtest, _, test_origins = make_samples(scaled, test_targets, horizon, args.lookback)
            actual = np.maximum(0.0, np.expm1(values[test_targets, 0]))
            test_dates = dates.iloc[test_targets]

            def record(name, prediction_scaled):
                pred_log = inverse_target(prediction_scaled, lo[0], hi[0])
                predicted = np.maximum(0.0, np.expm1(pred_log))
                for date, observed, forecast in zip(test_dates, actual, predicted):
                    rows.append({
                        "date": date.strftime("%Y-%m-%d"),
                        "fold": fold_id,
                        "horizon": horizon,
                        "model": name,
                        "units": args.units if name in ("CRC Sparse", "RNN", "GRU", "LSTM") else 0,
                        "actual_hotspots": float(observed),
                        "predicted_hotspots": float(forecast),
                    })

            ridge = Ridge(alpha=1.0).fit(xtr.reshape(len(xtr), -1), ytr)
            record("Ridge-AR", ridge.predict(xtest.reshape(len(xtest), -1)))
            record("Persistence", scaled[test_origins, 0])
            record("Seasonal Naive-7", scaled[test_targets - 7, 0])

            readout = BayesianRidge().fit(reservoir[train_origins], ytr)
            record("CRC Sparse", readout.predict(reservoir[test_origins]))

            for kind in ("RNN", "GRU", "LSTM"):
                model = fit_recurrent(kind, xtr, ytr, xval, yval, args.units,
                                      args.seed, args.epochs, args.patience)
                with torch.no_grad():
                    prediction = model(torch.tensor(xtest, dtype=torch.float32)).numpy()
                record(kind, prediction)

        train_end += args.step_days

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    frame.to_csv(out / "timeline_predictions.csv", index=False)

    for horizon in HORIZONS:
        part = frame[frame.horizon == horizon]
        actual = (part[["date", "actual_hotspots"]].drop_duplicates("date")
                  .sort_values("date"))
        fig, ax = plt.subplots(figsize=(15, 6))
        ax.plot(pd.to_datetime(actual.date), actual.actual_hotspots,
                color="black", linewidth=2.0, label="Actual hotspots")
        for name, group in part.groupby("model"):
            line = (group.groupby("date", as_index=False).predicted_hotspots.mean()
                    .sort_values("date"))
            ax.plot(pd.to_datetime(line.date), line.predicted_hotspots,
                    linewidth=1.15, alpha=0.85, label=name)
        ax.set_title(f"Forecast Timeline — T+{horizon}")
        ax.set_xlabel("Date")
        ax.set_ylabel("Daily FIRMS hotspot count (national aggregate)")
        ax.grid(True, alpha=0.25)
        ax.legend(ncol=4)
        fig.autofmt_xdate()
        fig.tight_layout()
        fig.savefig(out / f"forecast_timeline_T{horizon}.png", dpi=170)
        plt.close(fig)

    print(f"Saved {len(frame)} dated predictions and timeline charts to {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/processed/daily_national_2024_2025.csv")
    parser.add_argument("--out", default="timeline_benchmark_results")
    parser.add_argument("--units", type=int, default=64)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--epochs", type=int, default=120)
    parser.add_argument("--patience", type=int, default=15)
    parser.add_argument("--lookback", type=int, default=14)
    parser.add_argument("--train-days", type=int, default=365)
    parser.add_argument("--valid-days", type=int, default=60)
    parser.add_argument("--test-days", type=int, default=60)
    parser.add_argument("--step-days", type=int, default=60)
    run(parser.parse_args())
