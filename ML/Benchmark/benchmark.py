#!/usr/bin/env python3
"""
Benchmark Kapasitas Model ML untuk KarhutlaGuard.

Model yang Dibandingkan (3 model):
1. CRC Sparse  (Classical Reservoir Computing - Sparse 10%, readout BayesianRidge)
2. LSTM        (Long Short-Term Memory - PyTorch)
3. RNN         (RNN Elman tanh - PyTorch)

Diadaptasi dari protokol referensi:
- Transformasi log1p pada target (hotspot_count) dan fitur curah hujan/runoff.
- Penskalaan MinMax Bounded [-1, 1] per fitur berbasis training fold saja (anti leakage).
- Rolling chronological folds atau single chronological split (configurable).
- Readout BayesianRidge untuk CRC Sparse.
- Early stopping (Adam lr=0.01, weight_decay=1e-4, grad clip 1.0) untuk RNN & LSTM.
- Metrik: RMSE, MAE, R² (skala log1p, sesuai referensi), jumlah parameter, dan waktu inferensi.
- Grafik perbandingan disimpan di ML/Benchmark/diagrams/.
- Tabel & metadata hasil disimpan di ML/Benchmark/results/.

Catatan: Folder results/ tidak boleh diisi angka fiktif. Jalankan benchmark hanya
pada dataset grid harian aktual yang telah divalidasi (atau tandai eksplisit jika
melakukan smoke test).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import BayesianRidge

# Pastikan root repo ada di sys.path saat dijalankan sebagai skrip langsung.
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ML.CRC.crc_sparse import crc_stateful_features  # noqa: E402


# ==============================================================================
# 1. KONFIGURASI DEFAULT
# ==============================================================================

MODEL_ORDER: tuple[str, ...] = ("CRC Sparse", "LSTM", "RNN")

DEFAULT_UNITS: dict[str, list[int]] = {
    "CRC Sparse": [32, 50, 64, 80, 100, 128, 150, 200, 256, 300, 350, 400],
    "LSTM":       [32, 50, 64, 80, 100, 128, 150, 200, 256, 300, 350, 400],
    "RNN":        [32, 50, 64, 80, 100, 128, 150, 200, 256, 300, 350, 400],
}

MODEL_COLORS: dict[str, str] = {
    "CRC Sparse": "#ff7f0e",
    "RNN":        "#9467bd",
    "LSTM":       "#2ca02c",
}

DEFAULT_EXOG_TOKENS: tuple[str, ...] = ("rain", "precip", "runoff")

# Rolling folds default mengikuti referensi (train_n, val_n, test_n)
DEFAULT_FOLDS: list[tuple[int, int, int]] = [
    (180, 30, 30),  # Fold 1: [0..240]
    (180, 30, 30),  # Fold 2: [30..270]
    (180, 30, 30),  # Fold 3: [60..300]
]

DEFAULT_OUT_DIR = Path(__file__).resolve().parent


# ==============================================================================
# 2. PEMUATAN & PRA-PEMROSESAN DATA (ANTI DATA LEAKAGE)
# ==============================================================================

def _is_log1p_feature(col_index: int, col_name: str) -> bool:
    """Kolom target (index 0) serta fitur hujan/presipitasi/runoff diberi log1p."""
    if col_index == 0:
        return True
    normalized = "".join(ch for ch in col_name.lower() if ch.isalnum())
    return any(token in normalized for token in DEFAULT_EXOG_TOKENS)


def apply_log1p_transform(matrix: np.ndarray, columns: list[str]) -> np.ndarray:
    """Terapkan log1p(max(x, 0)) hanya pada kolom target dan hidro-klimatologi miring."""
    transformed = np.asarray(matrix, dtype=float).copy()
    for idx, col in enumerate(columns):
        if _is_log1p_feature(idx, col):
            transformed[:, idx] = np.log1p(np.maximum(transformed[:, idx], 0.0))
    return transformed


def load_karhutla_dataset(
    data_path: Path,
    date_col: str = "date",
    target_col: str = "hotspot_count",
    grid_id: str = "ALL",
    exog_cols: list[str] | None = None,
    use_exog: bool = True,
) -> tuple[np.ndarray, pd.DatetimeIndex, list[str]]:
    """
    Memuat dataset CSV/Parquet KarhutlaGuard menjadi matriks (T, D):
    - kolom 0 selalu target (log1p hotspot_count)
    - kolom 1..D-1 fitur eksogen numerik (jika use_exog=True)

    Jika terdapat kolom `grid_id`:
    - `grid_id == "ALL"`: agregasi harian (sum untuk target, mean untuk eksogen).
    - selain itu: filter ke `grid_id` tertentu.
    """
    if data_path.suffix.lower() in (".parquet", ".pq"):
        df = pd.read_parquet(data_path)
    else:
        df = pd.read_csv(data_path)

    if date_col not in df.columns:
        raise ValueError(f"Kolom tanggal '{date_col}' tidak ditemukan di {data_path.name}.")
    if target_col not in df.columns:
        raise ValueError(f"Kolom target '{target_col}' tidak ditemukan di {data_path.name}.")

    df = df.copy()
    df[date_col] = pd.to_datetime(df[date_col], errors="raise")

    excluded = {date_col, target_col, "grid_id"}
    if not use_exog:
        active_exog: list[str] = []
    elif exog_cols is not None:
        active_exog = [c for c in exog_cols if c in df.columns and c not in excluded]
    else:
        active_exog = [
            c for c in df.columns
            if c not in excluded and pd.api.types.is_numeric_dtype(df[c])
        ]

    if "grid_id" in df.columns:
        if grid_id.upper() == "ALL":
            agg_dict: dict[str, str] = {target_col: "sum"}
            for c in active_exog:
                agg_dict[c] = "mean"
            df_sorted = df.groupby(date_col, as_index=True).agg(agg_dict).sort_index()
        else:
            available = df["grid_id"].astype(str).unique().tolist()
            if str(grid_id) not in available:
                raise ValueError(f"grid_id '{grid_id}' tidak ditemukan. Contoh pilihan: {available[:10]}")
            sub = df[df["grid_id"].astype(str) == str(grid_id)]
            agg_dict = {target_col: "sum"}
            for c in active_exog:
                agg_dict[c] = "mean"
            df_sorted = sub.groupby(date_col, as_index=True).agg(agg_dict).sort_index()
    else:
        if grid_id.upper() != "ALL":
            print(
                f"[WARN] Kolom 'grid_id' tidak ditemukan di {data_path.name}. "
                f"Menggunakan seluruh baris yang tersedia."
            )
        df_sorted = df.sort_values(date_col).set_index(date_col)

    cols_to_use = [target_col] + active_exog
    clean_df = df_sorted[cols_to_use].apply(pd.to_numeric, errors="coerce").dropna()

    raw_matrix = clean_df.to_numpy(dtype=float)
    if len(raw_matrix) == 0:
        raise ValueError("Dataset kosong setelah pembersihan nilai non-numerik / NaN.")
    if np.any(raw_matrix[:, 0] < 0):
        raise ValueError("Nilai target (hotspot_count) tidak boleh negatif.")

    transformed = apply_log1p_transform(raw_matrix, cols_to_use)
    return transformed, pd.DatetimeIndex(clean_df.index), cols_to_use


def scale_minmax_bounded_multivariate(
    matrix: np.ndarray,
    train_end: int,
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """
    Penskalaan MinMax ke rentang [-1, 1] per kolom berbasis training set saja
    (`matrix[:train_end]`) untuk mencegah data leakage.
    """
    if train_end < 2 or train_end > len(matrix):
        raise ValueError(f"train_end tidak valid: {train_end} untuk panjang {len(matrix)}")

    lo = np.min(matrix[:train_end], axis=0)
    hi = np.max(matrix[:train_end], axis=0)

    if hi[0] <= lo[0]:
        raise ValueError("Data target pada training set bersifat konstan (hi <= lo).")

    span = np.where((hi - lo) > 1e-12, hi - lo, 1.0)
    scaled = 2.0 * (matrix - lo) / span - 1.0
    const_mask = (hi - lo) <= 1e-12
    if np.any(const_mask):
        scaled[:, const_mask] = 0.0

    return scaled, {"lo": lo, "hi": hi}


def inverse_minmax_bounded(scaled_values: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """Mengembalikan prediksi target dari rentang [-1, 1] ke skala log1p."""
    return (np.asarray(scaled_values, dtype=float) + 1.0) * (hi - lo) / 2.0 + lo


def build_folds(
    n_rows: int,
    horizon: int,
    folds: list[tuple[int, int, int]] | None = None,
) -> list[tuple[int, int, int, int, int]]:
    """
    Membangun daftar fold kronologis `(fold_id, s, e_tr, e_v, e_te)`.
    Menggunakan `folds` default (rolling window) jika cukup panjang;
    bila tidak ada fold yang muat, melempar ValueError dengan pesan jelas.
    """
    candidate_folds = folds if folds is not None else DEFAULT_FOLDS
    max_origin = n_rows - horizon
    valid: list[tuple[int, int, int, int, int]] = []

    for fold_id, (train_n, val_n, test_n) in enumerate(candidate_folds, start=1):
        s = (fold_id - 1) * test_n
        e_tr = s + train_n
        e_v = e_tr + val_n
        e_te = e_v + test_n
        if e_te < max_origin:
            valid.append((fold_id, s, e_tr, e_v, e_te))

    if not valid:
        req = sum(candidate_folds[0]) + horizon + 1
        raise ValueError(
            f"Data terlalu pendek ({n_rows} baris) untuk horizon T+{horizon} dan skema fold "
            f"{candidate_folds[0]}. Dibutuhkan minimal {req} baris (atau sesuaikan --folds)."
        )
    return valid


# ==============================================================================
# 3. METRIK EVALUASI
# ==============================================================================

def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Menghitung RMSE, MAE, dan R² antara y_true dan y_pred."""
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    err = yp - yt
    rmse = float(np.sqrt(np.mean(err ** 2)))
    mae = float(np.mean(np.abs(err)))
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((yt - np.mean(yt)) ** 2))
    r2 = float(1.0 - ss_res / ss_tot) if ss_tot > 1e-12 else float("nan")
    return {"rmse": rmse, "mae": mae, "r2": r2}


# ==============================================================================
# 4. MODEL NEURAL: RNN (ELMAN) & LSTM (PYTORCH) — SESUAI REFERENSI
# ==============================================================================

def _require_torch():
    try:
        import torch
        from torch import nn
    except ImportError as exc:
        raise SystemExit(
            "PyTorch diperlukan untuk model RNN & LSTM. "
            "Install dengan: uv pip install --python .venv/bin/python -r ML/Benchmark/requirements.txt"
        ) from exc
    return torch, nn


def _build_neural_net(model_name: str, input_size: int, hidden: int):
    torch, nn = _require_torch()

    class RNNNet(nn.Module):
        """RNN Elman dengan aktivasi tanh (dinamai 'RNN' sesuai spesifikasi)."""
        def __init__(self, in_size: int, h_size: int):
            super().__init__()
            self.rnn = nn.RNN(in_size, h_size, nonlinearity="tanh", batch_first=True)
            self.head = nn.Linear(h_size, 1)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            out, _ = self.rnn(x)
            return self.head(out[:, -1, :]).squeeze(-1)

    class LSTMNet(nn.Module):
        def __init__(self, in_size: int, h_size: int):
            super().__init__()
            self.lstm = nn.LSTM(in_size, h_size, batch_first=True)
            self.head = nn.Linear(h_size, 1)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            out, _ = self.lstm(x)
            return self.head(out[:, -1, :]).squeeze(-1)

    if model_name == "RNN":
        return RNNNet(input_size, hidden)
    if model_name == "LSTM":
        return LSTMNet(input_size, hidden)
    raise ValueError(f"Model neural tidak dikenal: {model_name}")


def train_neural_model(
    model_name: str,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    units: int,
    seed: int,
    max_epochs: int = 300,
    patience: int = 12,
):
    """Melatih RNN (Elman) atau LSTM dengan input (N, D) -> (N, 1, D) dan early stopping."""
    torch, nn = _require_torch()
    torch.manual_seed(seed)
    np.random.seed(seed)

    input_size = X_train.shape[1]
    model = _build_neural_net(model_name, input_size, units)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01, weight_decay=1e-4)
    loss_fn = nn.MSELoss()

    xt = torch.tensor(X_train[:, None, :], dtype=torch.float32)
    yt = torch.tensor(y_train, dtype=torch.float32)
    xv = torch.tensor(X_val[:, None, :], dtype=torch.float32)
    yv = torch.tensor(y_val, dtype=torch.float32)

    best_state = None
    best_loss = float("inf")
    stale_epochs = 0

    for _ in range(max_epochs):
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
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            stale_epochs = 0
        else:
            stale_epochs += 1
            if stale_epochs >= patience:
                break

    if best_state is not None:
        model.load_state_dict(best_state)
    return model


# ==============================================================================
# 5. PLOTTING PERBANDINGAN
# ==============================================================================

def save_comparison_plots(
    summary_df: pd.DataFrame,
    selected_models: list[str],
    diagrams_dir: Path,
    tag: str,
    mode_label: str,
    horizon: int,
) -> list[str]:
    """Menyimpan grafik perbandingan RMSE, MAE, dan jumlah parameter."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise SystemExit(
            "matplotlib diperlukan untuk membuat grafik perbandingan. "
            "Install dengan: uv pip install --python .venv/bin/python -r ML/Benchmark/requirements.txt"
        ) from exc

    diagrams_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []

    line_plot_configs = [
        ("units", "mean_rmse", f"rmse_vs_units_{tag}.png", "Latent Units (State Size)", "Test RMSE (log1p)"),
        ("total_params", "mean_rmse", f"rmse_vs_total_params_{tag}.png", "Total Parameters (Trainable + Fixed)", "Test RMSE (log1p)"),
        ("trainable", "mean_rmse", f"rmse_vs_trainable_params_{tag}.png", "Trainable Parameters (Trained Weights Only)", "Test RMSE (log1p)"),
        ("fixed", "mean_rmse", f"rmse_vs_fixed_params_{tag}.png", "Fixed Parameters (Reservoir Weights Only)", "Test RMSE (log1p)"),
        ("units", "mean_mae", f"mae_vs_units_{tag}.png", "Latent Units (State Size)", "Test MAE (log1p)"),
        ("total_params", "mean_mae", f"mae_vs_total_params_{tag}.png", "Total Parameters (Trainable + Fixed)", "Test MAE (log1p)"),
    ]

    for x_col, y_col, fname, xlabel, ylabel in line_plot_configs:
        plt.figure(figsize=(8.5, 5.2))
        has_series = False
        for m_name in selected_models:
            grp = summary_df[summary_df["model"] == m_name]
            if grp.empty:
                continue
            sub = grp.sort_values(x_col)
            if x_col == "fixed" and (sub[x_col] == 0).all():
                continue
            plt.plot(
                sub[x_col],
                sub[y_col],
                marker="o",
                linewidth=1.8,
                color=MODEL_COLORS.get(m_name),
                label=m_name,
            )
            has_series = True

        if not has_series:
            plt.close()
            continue

        plt.xlabel(xlabel)
        plt.ylabel(ylabel)
        plt.title(f"KarhutlaGuard (T+{horizon} | {mode_label}) - {ylabel} vs {xlabel}")
        plt.grid(True, alpha=0.3)
        plt.legend()
        plt.tight_layout()
        out_path = diagrams_dir / fname
        plt.savefig(out_path, dpi=160)
        plt.close()
        saved.append(str(out_path.name))

    # Bar chart Total Parameters vs Units (log scale), sesuai referensi
    pivot_params = (
        summary_df.pivot(index="units", columns="model", values="total_params")
        .reindex(columns=selected_models)
        .sort_index()
    )
    ax = pivot_params.plot(
        kind="bar",
        figsize=(11.5, 5.8),
        width=0.82,
        color=[MODEL_COLORS.get(m) for m in pivot_params.columns],
        edgecolor="black",
        linewidth=0.5,
    )
    ax.set_xlabel("Latent Units (State Size)")
    ax.set_ylabel("Total Parameters (Trainable + Fixed)")
    ax.set_title(f"KarhutlaGuard (T+{horizon} | {mode_label}) - Total Parameters vs Jumlah Unit")
    ax.set_yscale("log")
    ax.grid(True, axis="y", which="both", linestyle="--", alpha=0.35)
    ax.legend(title="Model")
    plt.xticks(rotation=0)
    plt.tight_layout()
    bar_path = diagrams_dir / f"bar_total_params_vs_units_{tag}.png"
    plt.savefig(bar_path, dpi=160)
    plt.close()
    saved.append(bar_path.name)

    return saved


# ==============================================================================
# 6. EKSEKUSI BENCHMARK
# ==============================================================================

def run_benchmark(args: argparse.Namespace) -> dict[str, Any]:
    """Menjalankan benchmark CRC Sparse vs LSTM vs RNN dan menyimpan hasil."""
    data_path = Path(args.data).expanduser().resolve()
    out_dir = Path(args.out).expanduser().resolve()
    results_dir = out_dir / "results"
    diagrams_dir = out_dir / "diagrams"
    results_dir.mkdir(parents=True, exist_ok=True)
    diagrams_dir.mkdir(parents=True, exist_ok=True)

    selected_models: list[str] = list(args.models)
    if any(m in ("RNN", "LSTM") for m in selected_models):
        torch, _ = _require_torch()
    else:
        torch = None

    z, dates, used_cols = load_karhutla_dataset(
        data_path=data_path,
        date_col=args.date_col,
        target_col=args.target_col,
        grid_id=args.grid_id,
        exog_cols=args.exog_cols,
        use_exog=args.use_exog,
    )
    horizon = int(args.horizon)
    mode_label = "Multivariat" if len(used_cols) > 1 else "Univariat"
    tag = f"{args.grid_id}_h{horizon}_{'multivar' if len(used_cols) > 1 else 'univar'}"

    fold_spec = [tuple(args.folds)] if args.folds else None
    folds = build_folds(len(z), horizon=horizon, folds=fold_spec)
    seeds = list(range(args.seeds))
    units_override = list(args.units) if args.units else None

    print(f"[INFO] Dataset: {data_path.name} | grid_id={args.grid_id} | rows={len(z)}")
    print(f"[INFO] Rentang tanggal: {dates[0].date()} s.d. {dates[-1].date()}")
    print(f"[INFO] Mode: {mode_label} | Kolom: {used_cols} | Horizon: T+{horizon}")
    print(f"[INFO] Model: {selected_models} | Folds: {len(folds)} | Seeds: {len(seeds)}")

    rows: list[dict[str, Any]] = []

    for fold_id, s, e_tr, e_v, e_te in folds:
        # Scaling berbasis training set saja (baris <= e_tr).
        z_scaled, scale_info = scale_minmax_bounded_multivariate(z[: e_te + horizon + 1], train_end=e_tr)
        lo_target = float(scale_info["lo"][0])
        hi_target = float(scale_info["hi"][0])

        # Target T+h: untuk fitur dari origin t (diindeks oleh t-1 pada output CRC/X_nn),
        # target berada pada z[t + h, 0]. Pada skema referensi h=1:
        # F[t-1] memakai input z_scaled[t-1], memprediksi z_scaled[t].
        # Secara umum untuk direct horizon h >= 1:
        # input indeks idx = 0..len-h-1 memprediksi z[idx + h, 0].
        y_scaled_target = z_scaled[horizon:, 0]
        y_true_orig_all = z[horizon:, 0]

        y_train = y_scaled_target[s:e_tr]
        y_val = y_scaled_target[e_tr:e_v]
        y_true_orig = y_true_orig_all[e_v:e_te]

        print(f"\n--- Fold {fold_id} (train={e_tr-s}, val={e_v-e_tr}, test={e_te-e_v}, T+{horizon}) ---")

        for model_name in selected_models:
            unit_list = units_override if units_override is not None else DEFAULT_UNITS[model_name]
            print(f"  > Model: {model_name} | Units: {unit_list}")

            for units in unit_list:
                for seed in seeds:
                    if model_name == "CRC Sparse":
                        F, fixed = crc_stateful_features(z_scaled, units=units, seed=seed, sparse=True)
                        F_train, F_test = F[s:e_tr], F[e_v:e_te]
                        reg = BayesianRidge().fit(F_train, y_train)
                        t0 = time.perf_counter()
                        pred_scaled = reg.predict(F_test)
                        inference_ms = (time.perf_counter() - t0) * 1000.0
                        trainable = int(F.shape[1] + 1)

                    else:
                        # RNN (Elman) atau LSTM
                        X_nn = z_scaled[:-horizon, :]
                        X_tr_nn = X_nn[s:e_tr]
                        X_v_nn = X_nn[e_tr:e_v]
                        X_te_nn = X_nn[e_v:e_te]
                        net = train_neural_model(
                            model_name=model_name,
                            X_train=X_tr_nn,
                            y_train=y_train,
                            X_val=X_v_nn,
                            y_val=y_val,
                            units=units,
                            seed=seed,
                            max_epochs=args.epochs,
                            patience=args.patience,
                        )
                        net.eval()
                        assert torch is not None
                        x_test_t = torch.tensor(X_te_nn[:, None, :], dtype=torch.float32)
                        t0 = time.perf_counter()
                        with torch.no_grad():
                            pred_scaled = net(x_test_t).numpy()
                        inference_ms = (time.perf_counter() - t0) * 1000.0
                        fixed = 0
                        trainable = int(sum(p.numel() for p in net.parameters() if p.requires_grad))

                    pred_orig = inverse_minmax_bounded(pred_scaled, lo_target, hi_target)
                    metrics = compute_metrics(y_true_orig, pred_orig)

                    rows.append({
                        "model": model_name,
                        "units": units,
                        "horizon": f"T+{horizon}",
                        "fold": fold_id,
                        "seed": seed,
                        "rmse": metrics["rmse"],
                        "mae": metrics["mae"],
                        "r2": metrics["r2"],
                        "trainable": trainable,
                        "fixed": fixed,
                        "total_params": trainable + fixed,
                        "inference_ms": inference_ms,
                    })

    runs_df = pd.DataFrame(rows)
    summary_df = (
        runs_df.groupby(["model", "units", "horizon"], as_index=False)
        .agg(
            mean_rmse=("rmse", "mean"),
            std_rmse=("rmse", "std"),
            mean_mae=("mae", "mean"),
            std_mae=("mae", "std"),
            mean_r2=("r2", "mean"),
            trainable=("trainable", "mean"),
            fixed=("fixed", "mean"),
            total_params=("total_params", "mean"),
            mean_inference_ms=("inference_ms", "mean"),
        )
        .sort_values(["model", "units"])
        .reset_index(drop=True)
    )

    runs_csv = results_dir / f"runs_benchmark_{tag}.csv"
    summary_csv = results_dir / f"summary_benchmark_{tag}.csv"
    metrics_csv = results_dir / "metrics.csv"
    results_json = results_dir / "benchmark_results.json"

    runs_df.to_csv(runs_csv, index=False)
    summary_df.to_csv(summary_csv, index=False)
    summary_df.to_csv(metrics_csv, index=False)

    saved_plots: list[str] = []
    if not args.no_plots:
        saved_plots = save_comparison_plots(
            summary_df=summary_df,
            selected_models=selected_models,
            diagrams_dir=diagrams_dir,
            tag=tag,
            mode_label=mode_label,
            horizon=horizon,
        )

    best_idx = summary_df.groupby("model")["mean_rmse"].idxmin()
    best_per_model = summary_df.loc[best_idx].sort_values("mean_rmse").reset_index(drop=True)

    payload: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_file": str(data_path),
        "grid_id": args.grid_id,
        "date_range": [str(dates[0].date()), str(dates[-1].date())],
        "n_rows": int(len(z)),
        "mode": mode_label,
        "features": used_cols,
        "horizon": f"T+{horizon}",
        "models": selected_models,
        "seeds": seeds,
        "n_folds": len(folds),
        "epochs": int(args.epochs),
        "patience": int(args.patience),
        "scale": "log1p",
        "best_per_model": best_per_model.to_dict(orient="records"),
        "summary": summary_df.to_dict(orient="records"),
        "plots": saved_plots,
    }
    results_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print("\n================ PERFORMA TERBAIK PER MODEL ================")
    cols_show = ["model", "units", "mean_rmse", "mean_mae", "mean_r2", "trainable", "fixed", "total_params", "mean_inference_ms"]
    print(best_per_model[cols_show].to_string(index=False))
    print("============================================================")
    print(f"[DONE] Metrics CSV: {metrics_csv}")
    print(f"[DONE] Results JSON: {results_json}")
    if saved_plots:
        print(f"[DONE] Grafik ({len(saved_plots)} file) disimpan di: {diagrams_dir}")
    return payload


# ==============================================================================
# 7. CLI
# ==============================================================================

def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Benchmark CRC Sparse vs LSTM vs RNN (Elman) untuk KarhutlaGuard."
    )
    parser.add_argument(
        "--data",
        required=True,
        help="Path CSV/Parquet dataset harian KarhutlaGuard (kolom minimal: date, hotspot_count).",
    )
    parser.add_argument("--date-col", default="date", help="Nama kolom tanggal (default: date).")
    parser.add_argument("--target-col", default="hotspot_count", help="Nama kolom target (default: hotspot_count).")
    parser.add_argument("--grid-id", default="ALL", help="ID grid atau 'ALL' untuk agregasi harian (default: ALL).")
    parser.add_argument(
        "--use-exog",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Gunakan fitur eksogen numerik jika tersedia (default: True; --no-use-exog untuk univariat).",
    )
    parser.add_argument("--exog-cols", nargs="+", default=None, help="Daftar eksplisit kolom fitur eksogen.")
    parser.add_argument("--horizon", type=int, default=1, help="Horizon prediksi dalam hari, mis. 1, 3, atau 7.")
    parser.add_argument(
        "--models",
        nargs="+",
        choices=list(MODEL_ORDER),
        default=list(MODEL_ORDER),
        help="Model yang dibandingkan (default: CRC Sparse LSTM RNN).",
    )
    parser.add_argument("--units", nargs="+", type=int, default=None, help="Override daftar unit untuk semua model.")
    parser.add_argument("--folds", nargs=3, type=int, metavar=("TRAIN", "VAL", "TEST"), default=None,
                        help="Custom single fold (train_n val_n test_n) jika dataset lebih pendek dari default.")
    parser.add_argument("--seeds", type=int, default=3, help="Jumlah random seed (default: 3).")
    parser.add_argument("--epochs", type=int, default=300, help="Maksimum epoch untuk RNN & LSTM (default: 300).")
    parser.add_argument("--patience", type=int, default=12, help="Patience early stopping untuk RNN & LSTM (default: 12).")
    parser.add_argument("--out", default=str(DEFAULT_OUT_DIR), help="Folder output (default: ML/Benchmark).")
    parser.add_argument("--no-plots", action="store_true", help="Lewati pembuatan grafik PNG.")
    return parser.parse_args(argv)


if __name__ == "__main__":
    run_benchmark(parse_arguments())
