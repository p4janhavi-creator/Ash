"""Intensity scaling methods that do not imply quantitative phase fractions."""

from __future__ import annotations

import numpy as np
from scipy.integrate import trapezoid


def normalise_intensity(intensity, *, axis=None, method: str = "maximum") -> np.ndarray:
    """Return max- or area-normalised intensity without mutating inputs.

    Area normalisation integrates against the two-theta axis. The unit-area
    output is a shape comparison representation, not phase abundance.
    """
    values = np.asarray(intensity, dtype=float)
    if values.ndim != 1 or values.size == 0:
        raise ValueError("Intensity must be a non-empty one-dimensional array")
    if not np.isfinite(values).all():
        raise ValueError("Intensity contains non-finite values")

    if method == "maximum":
        denominator = float(np.max(values))
    elif method == "area":
        if axis is None:
            raise ValueError("Area normalisation requires a two-theta axis")
        theta = np.asarray(axis, dtype=float)
        if theta.ndim != 1 or theta.size != values.size:
            raise ValueError("Axis and intensity must be equal-length one-dimensional arrays")
        if not np.isfinite(theta).all() or np.any(np.diff(theta) <= 0):
            raise ValueError("Area-normalisation axis must be finite and strictly increasing")
        denominator = float(trapezoid(values, theta))
    else:
        raise ValueError("method must be 'maximum' or 'area'")

    if not np.isfinite(denominator) or denominator <= 0:
        raise ValueError(f"{method} normalisation requires a finite positive denominator")
    return values / denominator
