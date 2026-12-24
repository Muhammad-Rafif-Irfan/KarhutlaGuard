"""CRC Sparse stateful features, adapted exactly from supplied reference."""
from __future__ import annotations
import math
import numpy as np


def crc_stateful_features(series: np.ndarray, units: int = 64, seed: int = 42,
                          sparse: bool = True, density: float = 0.10,
                          spectral_radius: float = 0.9,
                          input_scale: float = 0.5, leak_rate: float = 1.0) -> tuple[np.ndarray, int]:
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
    features = []
    state = np.zeros(units, dtype=float)
    for t in range(1, len(X_in)):
        x_prev = X_in[t - 1]
        candidate = np.tanh(x_prev @ in_w + state @ W + bias).ravel()
        state = (1.0 - leak_rate) * state + leak_rate * candidate
        features.append(np.r_[x_prev, state.copy()])
    return np.asarray(features, dtype=float).reshape(max(0, len(X_in)-1), n_features+units), int(in_w.size + bias.size + np.count_nonzero(W))
