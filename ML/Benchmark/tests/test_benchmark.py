"""Unit tests for KarhutlaGuard ML Benchmark."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ML.Benchmark.benchmark import (
    MODEL_ORDER,
    build_folds,
    compute_metrics,
    inverse_minmax_bounded,
    load_karhutla_dataset,
    parse_arguments,
    run_benchmark,
    scale_minmax_bounded_multivariate,
)


def _make_synthetic_daily_csv(path: Path, n_days: int = 80, include_exog: bool = True) -> Path:
    rng = np.random.default_rng(7)
    dates = pd.date_range("2024-01-01", periods=n_days, freq="D")
    base = np.sin(np.linspace(0, 8 * np.pi, n_days)) * 5.0 + 10.0
    counts = np.maximum(0, np.round(base + rng.normal(0, 1.0, n_days))).astype(int)
    data: dict[str, object] = {"date": dates, "hotspot_count": counts}
    if include_exog:
        data["t2m_c"] = 27.0 + np.cos(np.linspace(0, 4 * np.pi, n_days)) * 2.0
        data["precipitation_mm"] = np.maximum(0.0, rng.gamma(1.5, 4.0, n_days))
    pd.DataFrame(data).to_csv(path, index=False)
    return path


def test_model_names_match_specification():
    assert MODEL_ORDER == ("CRC Sparse", "LSTM", "RNN")


def test_load_dataset_applies_log1p_only_to_target_and_hydro(tmp_path: Path):
    csv_path = _make_synthetic_daily_csv(tmp_path / "daily.csv", n_days=10)
    raw = pd.read_csv(csv_path)
    matrix, dates, cols = load_karhutla_dataset(csv_path)

    assert cols == ["hotspot_count", "t2m_c", "precipitation_mm"]
    assert len(dates) == 10
    assert np.allclose(matrix[:, 0], np.log1p(raw["hotspot_count"].to_numpy(float)))
    # Temperature is NOT log1p transformed
    assert np.allclose(matrix[:, 1], raw["t2m_c"].to_numpy(float))
    # Precipitation IS log1p transformed
    assert np.allclose(matrix[:, 2], np.log1p(raw["precipitation_mm"].to_numpy(float)))


def test_load_dataset_aggregates_multi_grid_when_all(tmp_path: Path):
    dates = pd.date_range("2024-01-01", periods=5, freq="D")
    df = pd.DataFrame({
        "grid_id": ["G1"] * 5 + ["G2"] * 5,
        "date": list(dates) * 2,
        "hotspot_count": [1, 2, 3, 4, 5, 10, 20, 30, 40, 50],
        "t2m_c": [26.0] * 5 + [30.0] * 5,
    })
    csv_path = tmp_path / "multi.csv"
    df.to_csv(csv_path, index=False)

    matrix, idx, cols = load_karhutla_dataset(csv_path, grid_id="ALL")
    assert cols == ["hotspot_count", "t2m_c"]
    assert len(idx) == 5
    assert np.allclose(matrix[:, 0], np.log1p([11, 22, 33, 44, 55]))
    assert np.allclose(matrix[:, 1], [28.0] * 5)


def test_scaling_uses_training_rows_only_and_inverts():
    data = np.array([
        [0.0, 5.0],
        [2.0, 5.0],
        [4.0, 5.0],
        [100.0, 99.0],  # future outlier must not affect train bounds
    ])
    scaled, info = scale_minmax_bounded_multivariate(data, train_end=3)
    assert np.allclose(info["lo"], [0.0, 5.0])
    assert np.allclose(info["hi"], [4.0, 5.0])
    # Constant training feature maps to 0.0
    assert np.allclose(scaled[:, 1], 0.0)
    # Outlier stays outside [-1, 1] because bounds came strictly from training rows
    assert scaled[3, 0] > 1.0
    recovered = inverse_minmax_bounded(scaled[:, 0], float(info["lo"][0]), float(info["hi"][0]))
    assert np.allclose(recovered, data[:, 0])


def test_compute_metrics():
    y_true = np.array([1.0, 2.0, 3.0])
    y_pred = np.array([1.0, 3.0, 2.0])
    m = compute_metrics(y_true, y_pred)
    assert np.isclose(m["mae"], 2.0 / 3.0)
    assert np.isclose(m["rmse"], np.sqrt(2.0 / 3.0))
    assert np.isclose(m["r2"], 0.0)


def test_build_folds_and_short_data_error():
    folds = build_folds(n_rows=320, horizon=1)
    assert len(folds) == 3
    with pytest.raises(ValueError, match="terlalu pendek"):
        build_folds(n_rows=20, horizon=1)


def test_run_benchmark_crc_sparse_only_writes_outputs(tmp_path: Path):
    csv_path = _make_synthetic_daily_csv(tmp_path / "daily.csv", n_days=60)
    out_dir = tmp_path / "out"
    args = parse_arguments([
        "--data", str(csv_path),
        "--models", "CRC Sparse",
        "--units", "8", "16",
        "--folds", "30", "10", "10",
        "--seeds", "2",
        "--horizon", "3",
        "--no-plots",
        "--out", str(out_dir),
    ])
    payload = run_benchmark(args)
    assert payload["models"] == ["CRC Sparse"]
    assert payload["horizon"] == "T+3"

    metrics_csv = out_dir / "results" / "metrics.csv"
    results_json = out_dir / "results" / "benchmark_results.json"
    assert metrics_csv.exists()
    assert results_json.exists()

    df = pd.read_csv(metrics_csv)
    assert set(["model", "units", "horizon", "mean_rmse", "mean_mae", "mean_r2", "trainable", "fixed", "total_params"]).issubset(df.columns)
    assert len(df) == 2

    loaded = json.loads(results_json.read_text(encoding="utf-8"))
    assert len(loaded["best_per_model"]) == 1


@pytest.mark.skipif(
    importlib.util.find_spec("torch") is None or importlib.util.find_spec("matplotlib") is None,
    reason="torch and matplotlib are required for full 3-model + plot benchmark test",
)
def test_run_benchmark_all_three_models_with_plots(tmp_path: Path):
    csv_path = _make_synthetic_daily_csv(tmp_path / "daily.csv", n_days=60)
    out_dir = tmp_path / "out"
    args = parse_arguments([
        "--data", str(csv_path),
        "--units", "8", "16",
        "--folds", "30", "10", "10",
        "--seeds", "1",
        "--epochs", "5",
        "--out", str(out_dir),
    ])
    payload = run_benchmark(args)
    assert payload["models"] == ["CRC Sparse", "LSTM", "RNN"]
    assert len(payload["plots"]) >= 6
    for plot_name in payload["plots"]:
        assert (out_dir / "diagrams" / plot_name).exists()
