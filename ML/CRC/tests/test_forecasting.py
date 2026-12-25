import numpy as np
import pandas as pd
import pytest

from ML.CRC.preprocessing import make_supervised, validate_daily_data
from ML.CRC.crc_sparse import crc_stateful_features


def sample():
    return pd.DataFrame({"grid_id": ["a"] * 5, "date": pd.date_range("2024-01-01", periods=5),
                         "hotspot_count": [0, 1, 2, 3, 4], "rain": [10, 11, 12, 13, 14]})


def test_horizon_alignment_uses_input_at_t_and_target_t_plus_h():
    data = validate_daily_data(sample())
    x, y, dates = make_supervised(data, horizon=2)
    assert x.shape == (2, 2)
    assert np.allclose(x[:, 0], np.log1p([1, 2]))
    assert np.array_equal(y, [3, 4])
    assert list(dates) == list(pd.date_range("2024-01-02", periods=2))


def test_duplicate_or_unsorted_keys_are_sorted_and_duplicates_rejected():
    data = sample().iloc[::-1]
    assert validate_daily_data(data).date.is_monotonic_increasing
    with pytest.raises(ValueError, match="duplicate"):
        validate_daily_data(pd.concat([sample(), sample().iloc[[0]]]))


def test_future_rows_do_not_change_features_at_earlier_origin():
    data = validate_daily_data(sample())
    x1, _, _ = make_supervised(data, horizon=1)
    changed = data.copy()
    changed.loc[changed.index[-1], "rain"] = 9999
    x2, _, _ = make_supervised(changed, horizon=1)
    assert np.array_equal(x1[:-1], x2[:-1])


def test_crc_feature_at_origin_is_invariant_to_future_rows():
    values = np.arange(18, dtype=float).reshape(9, 2) / 20
    original, _ = crc_stateful_features(np.vstack([values, values[-1]]), units=12, seed=9)
    altered_values = values.copy()
    altered_values[6:] += 50
    altered, _ = crc_stateful_features(np.vstack([altered_values, altered_values[-1]]), units=12, seed=9)
    assert np.allclose(original[:5], altered[:5])


def test_daily_gaps_are_rejected_so_horizon_means_calendar_days():
    data = sample().drop(index=2)
    with pytest.raises(ValueError, match="consecutive daily"):
        validate_daily_data(data)


def test_log1p_only_counts_precipitation_and_runoff_before_scaling():
    from ML.CRC.inference import _log1p_count_and_hydro
    names = ["hotspot_count", "rainfall_mm", "precipitation", "surface_runoff",
             "temperature_c", "soil_moisture", "forest_fraction", "peat_indicator"]
    raw = np.array([[3, 7, 15, 31, 27, .4, .8, 1]], dtype=float)
    transformed = _log1p_count_and_hydro(raw, names)
    assert np.allclose(transformed[0, :4], np.log1p(raw[0, :4]))
    assert np.array_equal(transformed[0, 4:], raw[0, 4:])


def test_fit_scaler_uses_only_transformed_training_rows():
    from ML.CRC.inference import fit_models
    n = 35
    frame = pd.DataFrame({"grid_id": ["g"] * n, "date": pd.date_range("2024-01-01", periods=n),
                          "hotspot_count": np.arange(n) % 7, "rainfall_mm": np.arange(n, dtype=float),
                          "temperature_c": np.arange(n, dtype=float)})
    changed = frame.copy()
    changed.loc[changed.index >= 24, ["hotspot_count", "rainfall_mm", "temperature_c"]] = 1e6
    first = fit_models(frame, train_fraction=.7, units=4, seed=2)
    second = fit_models(changed, train_fraction=.7, units=4, seed=2)
    for horizon in (1, 3, 7):
        assert np.array_equal(first[horizon]["lo"], second[horizon]["lo"])
        assert np.array_equal(first[horizon]["hi"], second[horizon]["hi"])


def test_fit_predict_keeps_all_horizons_pending():
    from ML.CRC.inference import fit_models, predict_models
    n = 35
    dates = pd.date_range("2024-01-01", periods=n)
    frame = pd.concat([
        pd.DataFrame({"grid_id": [grid] * n, "date": dates,
                      "hotspot_count": (np.arange(n) + offset) % 7,
                      "rain": np.linspace(2, 10, n) + offset})
        for grid, offset in (("g", 0), ("h", 1))
    ], ignore_index=True)
    models = fit_models(frame, train_fraction=0.7, units=8, seed=2)
    predictions = predict_models(frame, models)
    assert set(models) == {1, 3, 7}
    assert all(m["status"] == "pending" and not m["supported"] for m in models.values())
    from sklearn.linear_model import Ridge
    from ML.CRC.best_benchmark_configs import BEST_CONFIGS
    assert all(isinstance(m["readout"], Ridge) for m in models.values())
    assert all(m["config"] == BEST_CONFIGS["CRC Sparse"][h] for h, m in models.items())
    assert set(predictions.horizon) == {"T+1", "T+3", "T+7"}
    assert len(predictions) == 2 * 3
    assert predictions.groupby(["grid_id", "horizon"]).size().eq(1).all()
    expected_origins = frame.groupby("grid_id").date.max().to_dict()
    assert all(row.origin_date == expected_origins[row.grid_id]
               for row in predictions.itertuples())
    assert not predictions.supported.any()
    assert np.isfinite(predictions.hotspot_count_prediction).all()


def test_chronological_holdout_evaluation_reports_crc_and_persistence():
    from ML.CRC.inference import evaluate_holdout, fit_models
    n = 50
    dates = pd.date_range("2024-01-01", periods=n)
    frames = []
    for grid, offset in (("g", 0), ("h", 2)):
        counts = (np.arange(n) * (1 + offset) % 9).astype(float)
        frames.append(pd.DataFrame({
            "grid_id": [grid] * n,
            "date": dates,
            "hotspot_count": counts,
            "rainfall_mm": np.linspace(1, 20, n) + offset,
            "temperature_c": np.linspace(25, 31, n) + offset,
        }))
    frame = pd.concat(frames, ignore_index=True)
    models = fit_models(frame, train_fraction=.6, units=8, seed=11)
    predictions, metrics = evaluate_holdout(frame, models)

    cutoff = pd.Timestamp(models[1]["train_end_date"])
    assert set(metrics.horizon) == {"T+1", "T+3", "T+7"}
    assert set(predictions.horizon) == {"T+1", "T+3", "T+7"}
    assert (predictions.target_date > cutoff).all()
    assert (predictions.target_date - predictions.origin_date).dt.days.eq(
        predictions.horizon.str.replace("T+", "", regex=False).astype(int)
    ).all()
    assert np.isfinite(predictions[[
        "actual_hotspot_count", "crc_prediction", "persistence_prediction"
    ]].to_numpy()).all()
    assert (predictions.crc_prediction >= 0).all()
    assert metrics.n_grid_date_samples.gt(0).all()
    assert metrics.supported.eq(False).all()
    assert metrics.status.eq("holdout_evaluated_not_yet_operational").all()


def test_holdout_evaluation_rejects_absence_of_future_targets():
    from ML.CRC.inference import evaluate_holdout, fit_models
    n = 35
    frame = pd.DataFrame({
        "grid_id": ["g"] * n,
        "date": pd.date_range("2024-01-01", periods=n),
        "hotspot_count": np.arange(n) % 6,
        "rain": np.arange(n, dtype=float),
    })
    models = fit_models(frame, train_fraction=.8, units=4, seed=3)
    # A model trained on the full available date range has no future holdout.
    full_models = fit_models(frame, train_fraction=.95, units=4, seed=3)
    for model in full_models.values():
        model["train_end_date"] = frame.date.max()
    with pytest.raises(ValueError, match="No chronological holdout"):
        evaluate_holdout(frame, full_models)


def test_crc_leak_rate_one_preserves_default_reservoir_behavior():
    values = np.linspace(-1, 1, 40).reshape(20, 2)
    default, _ = crc_stateful_features(values, units=12, seed=17)
    explicit, _ = crc_stateful_features(values, units=12, seed=17, leak_rate=1.0)
    assert np.allclose(default, explicit)


def test_crc_leaky_reservoir_changes_dynamics_without_nonfinite_values():
    values = np.sin(np.arange(40, dtype=float) / 5).reshape(20, 2)
    fast, _ = crc_stateful_features(values, units=12, seed=17, leak_rate=1.0)
    slow, _ = crc_stateful_features(values, units=12, seed=17, leak_rate=0.2)
    assert np.isfinite(slow).all()
    assert not np.allclose(fast, slow)


def test_crc_rejects_invalid_leak_rate():
    values = np.ones((10, 2), dtype=float)
    with pytest.raises(ValueError, match="leak_rate"):
        crc_stateful_features(values, units=8, leak_rate=0.0)


def test_shared_reservoir_matches_independent_initialization_for_each_grid():
    from ML.CRC.crc_sparse import build_crc_reservoir
    first = np.sin(np.arange(24, dtype=float)).reshape(12, 2) / 10
    second = first[::-1].copy()
    reservoir = build_crc_reservoir(2, units=10, seed=13, density=0.2, spectral_radius=0.7)
    shared_first, _ = crc_stateful_features(first, units=10, seed=13, density=0.2,
                                             spectral_radius=0.7, reservoir=reservoir)
    independent_first, _ = crc_stateful_features(first, units=10, seed=13, density=0.2,
                                                  spectral_radius=0.7)
    shared_second, _ = crc_stateful_features(second, units=10, seed=13, density=0.2,
                                              spectral_radius=0.7, reservoir=reservoir)
    independent_second, _ = crc_stateful_features(second, units=10, seed=13, density=0.2,
                                                   spectral_radius=0.7)
    assert np.allclose(shared_first, independent_first)
    assert np.allclose(shared_second, independent_second)


def test_spatial_forecast_generator_module_imports():
    from ML.CRC import generate_spatial_forecast
    assert callable(generate_spatial_forecast.main)
