"""CRC Sparse stateful features, adapted exactly from supplied reference."""
from __future__ import annotations
import math
import numpy as np


def build_crc_reservoir(n_features: int, units: int = 64, seed: int = 42,
                        sparse: bool = True, density: float = 0.10,
                        spectral_radius: float = 0.9,
                        input_scale: float = 0.5) -> dict[str, np.ndarray | int]:
    if n_features < 1 or units < 1:
        raise ValueError("n_features and units must be positive")
    if not 0.0 < density <= 1.0:
        raise ValueError("density must be in (0, 1]")
    if spectral_radius <= 0 or input_scale <= 0:
        raise ValueError("spectral_radius and input_scale must be positive")
    rng = np.random.default_rng(seed)
    in_w = rng.normal(0.0, input_scale / math.sqrt(n_features), size=(n_features, units))
    bias = rng.normal(0.0, 0.1, size=units)
    W = rng.normal(0.0, 1.0, size=(units, units))
    np.fill_diagonal(W, 0.0)
    if sparse:
        mask = rng.random((units, units)) < density
        np.fill_diagonal(mask, False)
        W *= mask
    eig = np.linalg.eigvals(W)
    radius = float(np.max(np.abs(eig))) if len(eig) else 0.0
    if radius > 1e-12:
        W *= spectral_radius / radius
    else:
        W = np.eye(units) * 0.5
    return {
        "input_weights": in_w, "bias": bias, "recurrent_weights": W,
        "fixed_params": int(in_w.size + bias.size + np.count_nonzero(W)),
    }


def crc_stateful_features(series: np.ndarray, units: int = 64, seed: int = 42,
                          sparse: bool = True, density: float = 0.10,
                          spectral_radius: float = 0.9,
                          input_scale: float = 0.5, leak_rate: float = 1.0,
                          reservoir: dict[str, np.ndarray | int] | None = None) -> tuple[np.ndarray, int]:
    X_in = series[:, None] if series.ndim == 1 else np.asarray(series, dtype=float)
    if X_in.ndim != 2 or units < 1:
        raise ValueError("series must be 1D/2D and units positive")
    if not 0.0 < density <= 1.0:
        raise ValueError("density must be in (0, 1]")
    if spectral_radius <= 0 or input_scale <= 0:
        raise ValueError("spectral_radius and input_scale must be positive")
    if not 0.0 < leak_rate <= 1.0:
        raise ValueError("leak_rate must be in (0, 1]")
    n_features = X_in.shape[1]
    fixed_reservoir = reservoir or build_crc_reservoir(
        n_features, units=units, seed=seed, sparse=sparse, density=density,
        spectral_radius=spectral_radius, input_scale=input_scale,
    )
    in_w = np.asarray(fixed_reservoir["input_weights"])
    bias = np.asarray(fixed_reservoir["bias"])
    W = np.asarray(fixed_reservoir["recurrent_weights"])
    if in_w.shape != (n_features, units) or bias.shape != (units,) or W.shape != (units, units):
        raise ValueError("reservoir dimensions do not match the input series")
    features = []
    state = np.zeros(units, dtype=float)
    for t in range(1, len(X_in)):
        x_prev = X_in[t - 1]
        candidate = np.tanh(x_prev @ in_w + state @ W + bias).ravel()
        state = (1.0 - leak_rate) * state + leak_rate * candidate
        features.append(np.r_[x_prev, state.copy()])
    return np.asarray(features, dtype=float).reshape(max(0, len(X_in)-1), n_features+units), int(fixed_reservoir["fixed_params"])
