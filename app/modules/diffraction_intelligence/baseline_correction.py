"""Configurable asymmetric least-squares background estimation."""

from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve


def estimate_asls_baseline(
    intensity,
    *,
    lam: float = 1e5,
    asymmetry: float = 0.01,
    iterations: int = 10,
) -> np.ndarray:
    """Estimate a smooth lower-envelope background using AsLS.

    ``lam`` controls second-difference smoothness; ``asymmetry`` controls the
    asymmetric residual weights. The calculation is deterministic and does
    not clip or otherwise alter measured intensities.
    """
    values = np.asarray(intensity, dtype=float)
    if values.ndim != 1 or values.size < 3:
        raise ValueError("Intensity must be a one-dimensional array with at least three values")
    if not np.isfinite(values).all():
        raise ValueError("Intensity contains non-finite values")
    if not np.isfinite(lam) or lam <= 0:
        raise ValueError("lam must be a finite positive number")
    if not np.isfinite(asymmetry) or not 0 < asymmetry < 1:
        raise ValueError("asymmetry must be between 0 and 1")
    if isinstance(iterations, bool) or int(iterations) != iterations or iterations < 1:
        raise ValueError("iterations must be a positive integer")

    count = values.size
    difference = sparse.diags(
        [1.0, -2.0, 1.0],
        [0, 1, 2],
        shape=(count - 2, count),
        format="csc",
    )
    penalty = difference.T @ difference
    weights = np.ones(count, dtype=float)
    for _ in range(int(iterations)):
        weighted = sparse.diags(weights, format="csc")
        baseline = spsolve(weighted + lam * penalty, weights * values)
        weights = np.where(values > baseline, asymmetry, 1.0 - asymmetry)
    return np.asarray(baseline, dtype=float)


def correct_asls_baseline(
    intensity,
    *,
    lam: float = 1e5,
    asymmetry: float = 0.01,
    iterations: int = 10,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (estimated baseline, baseline-corrected intensity)."""
    values = np.asarray(intensity, dtype=float)
    baseline = estimate_asls_baseline(
        values,
        lam=lam,
        asymmetry=asymmetry,
        iterations=iterations,
    )
    return baseline, values - baseline
