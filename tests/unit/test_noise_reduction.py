import numpy as np
import pytest

from app.modules.diffraction_intelligence.noise_reduction import smooth_savgol


def test_savgol_reduces_synthetic_noise_without_shifting_peak():
    axis = np.linspace(5.0, 30.0, 501)
    clean = 0.7 + np.exp(-0.5 * ((axis - 12.35) / 0.22) ** 2)
    noisy = clean + np.random.default_rng(42).normal(0.0, 0.08, size=axis.size)

    smoothed = smooth_savgol(noisy, window_length=5, polynomial_order=2)

    raw_peak = axis[np.argmax(noisy)]
    smooth_peak = axis[np.argmax(smoothed)]
    assert smoothed.shape == noisy.shape
    assert abs(smooth_peak - 12.35) <= abs(raw_peak - 12.35)
    assert np.sqrt(np.mean((smoothed - clean) ** 2)) < np.sqrt(np.mean((noisy - clean) ** 2))


@pytest.mark.parametrize(
    ("window_length", "polynomial_order", "message"),
    [
        (4, 2, "odd integer"),
        (3, 3, "smaller than"),
        (13, 2, "cannot exceed"),
        (1, 0, "at least 3"),
    ],
)
def test_savgol_rejects_invalid_parameters(window_length, polynomial_order, message):
    with pytest.raises(ValueError, match=message):
        smooth_savgol(np.ones(10), window_length=window_length, polynomial_order=polynomial_order)


def test_savgol_rejects_nonfinite_and_empty_profiles():
    with pytest.raises(ValueError, match="non-finite"):
        smooth_savgol([1.0, np.nan, 3.0])
    with pytest.raises(ValueError, match="non-empty"):
        smooth_savgol([])
