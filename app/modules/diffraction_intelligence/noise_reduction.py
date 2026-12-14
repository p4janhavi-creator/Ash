"""Configurable Savitzky–Golay smoothing for diffraction profiles."""

from __future__ import annotations

import numpy as np
from scipy.signal import savgol_filter


def smooth_savgol(intensity, *, window_length: int = 5, polynomial_order: int = 2) -> np.ndarray:
    """Smooth one intensity vector without changing its length or axis.

    The function does not choose parameters or clip negative values. For the
    ASH2MATERIAL WAXS grid, a five-point window spans about 0.34 degrees 2θ.
    """
    values = np.asarray(intensity, dtype=float)
    if values.ndim != 1 or values.size == 0:
        raise ValueError("Intensity must be a non-empty one-dimensional array")
    if not np.isfinite(values).all():
        raise ValueError("Intensity contains non-finite values")
    if isinstance(window_length, bool) or int(window_length) != window_length:
        raise ValueError("window_length must be an odd integer")
    if window_length < 3 or window_length % 2 == 0:
        raise ValueError("window_length must be an odd integer of at least 3")
    if window_length > values.size:
        raise ValueError("window_length cannot exceed the number of intensity values")
    if isinstance(polynomial_order, bool) or int(polynomial_order) != polynomial_order or polynomial_order < 0:
        raise ValueError("polynomial_order must be a non-negative integer")
    if polynomial_order >= window_length:
        raise ValueError("polynomial_order must be smaller than window_length")

    return savgol_filter(values, window_length=window_length, polyorder=polynomial_order, mode="interp")
