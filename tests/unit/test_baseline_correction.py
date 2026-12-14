import numpy as np
import pytest

from app.modules.diffraction_intelligence.baseline_correction import (
    correct_asls_baseline,
    estimate_asls_baseline,
)


def test_asls_recovers_smooth_known_background_under_peaks():
    axis = np.linspace(5.0, 63.9, 690)
    scaled = (axis - axis.mean()) / (np.ptp(axis) / 2)
    background = 4.0 + 0.8 * scaled + 0.35 * scaled**2
    peaks = (
        3.0 * np.exp(-0.5 * ((axis - 12.345) / 0.16) ** 2)
        + 1.8 * np.exp(-0.5 * ((axis - 24.678) / 0.26) ** 2)
    )
    intensity = background + peaks

    estimated, corrected = correct_asls_baseline(intensity, lam=1e5, asymmetry=0.01, iterations=10)

    assert np.sqrt(np.mean((estimated - background) ** 2)) < 0.01
    assert estimated.shape == intensity.shape
    assert corrected.shape == intensity.shape
    assert np.argmax(corrected) == np.argmax(peaks)


def test_asls_is_deterministic_and_does_not_clip_corrected_values():
    intensity = np.linspace(2.0, 4.0, 40)
    intensity[20] -= 0.5

    baseline_one, corrected_one = correct_asls_baseline(intensity, lam=1e4, iterations=6)
    baseline_two, corrected_two = correct_asls_baseline(intensity, lam=1e4, iterations=6)

    np.testing.assert_array_equal(baseline_one, baseline_two)
    np.testing.assert_array_equal(corrected_one, corrected_two)
    assert np.any(corrected_one < 0)


def test_asls_handles_flat_profile_and_rejects_invalid_parameters():
    baseline = estimate_asls_baseline(np.zeros(12))
    np.testing.assert_allclose(baseline, 0.0, atol=1e-10)

    with pytest.raises(ValueError, match="positive"):
        estimate_asls_baseline(np.ones(12), lam=0)
    with pytest.raises(ValueError, match="between 0 and 1"):
        estimate_asls_baseline(np.ones(12), asymmetry=1)
    with pytest.raises(ValueError, match="positive integer"):
        estimate_asls_baseline(np.ones(12), iterations=0)
    with pytest.raises(ValueError, match="non-finite"):
        estimate_asls_baseline([1.0, np.nan, 2.0])
