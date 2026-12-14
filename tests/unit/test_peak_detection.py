import numpy as np
import pytest

from app.modules.diffraction_intelligence.peak_detection import (
    PeakDetectionConfig,
    detect_peaks,
)


def profile(centres=(), amplitudes=(), widths=(), *, noise=0.0, seed=7):
    x = np.linspace(5.0, 63.9, 690)
    y = np.zeros_like(x)
    for centre, amplitude, sigma in zip(centres, amplitudes, widths):
        y += amplitude * np.exp(-0.5 * ((x - centre) / sigma) ** 2)
    if noise:
        y += np.random.default_rng(seed).normal(0, noise, size=x.size)
    return x, y


def custom(**kwargs):
    values = dict(mode="custom", threshold_mode="absolute", minimum_prominence=0.01,
                  minimum_height=0.0, minimum_distance_deg=0.15,
                  minimum_width_deg=0.04)
    values.update(kwargs)
    return PeakDetectionConfig(**values)


def test_single_peak_position_width_relative_intensity_and_provenance():
    x, y = profile([24.2], [10], [0.35])
    original = y.copy()
    result = detect_peaks(x, y, sample_id="S-1", config=custom(),
                          processing_configuration_id="cfg-1")
    assert result["peak_count"] == 1
    peak = result["peaks"][0]
    assert abs(peak["two_theta"] - 24.2) < 0.04
    assert abs(peak["width_degrees"] - 2.35482 * 0.35) < 0.08
    assert peak["relative_intensity_percent"] == pytest.approx(100)
    assert peak["left_boundary_two_theta"] < peak["two_theta"] < peak["right_boundary_two_theta"]
    assert result["processing_configuration_id"] == "cfg-1"
    assert np.array_equal(y, original)


def test_multiple_peaks_are_ordered_and_overlapping_peaks_are_resolved():
    x, y = profile([18.0, 31.0, 31.55, 48.0], [8, 6, 5, 10], [0.25, 0.22, 0.22, 0.3])
    result = detect_peaks(x, y, sample_id="multi", config=custom(minimum_distance_deg=0.18))
    positions = [p["two_theta"] for p in result["peaks"]]
    assert len(positions) == 4
    assert positions == sorted(positions)
    assert positions == pytest.approx([18.0, 31.0, 31.55, 48.0], abs=0.06)


def test_weak_peak_is_found_in_sensitive_mode_but_filtered_conservatively():
    x, y = profile([20, 40], [10, 0.35], [0.3, 0.3])
    conservative = detect_peaks(x, y, sample_id="weak", config=PeakDetectionConfig.conservative())
    sensitive = detect_peaks(x, y, sample_id="weak", config=PeakDetectionConfig.sensitive())
    assert conservative["peak_count"] == 1
    assert sensitive["peak_count"] == 2
    assert sensitive["resolved_thresholds"]["minimum_prominence_intensity_units"] > 0


def test_no_peak_and_seeded_noisy_profile():
    x, y = profile()
    no_peak = detect_peaks(x, y, sample_id="blank")
    assert no_peak["peaks"] == []
    x, y = profile([27.0], [4], [0.4], noise=0.015)
    config = custom(minimum_prominence=0.2, minimum_height=0.2, minimum_width_deg=0.15)
    a = detect_peaks(x, y, sample_id="noisy", config=config)
    b = detect_peaks(x, y, sample_id="noisy", config=config)
    assert a == b
    assert a["peak_count"] == 1
    assert abs(a["peaks"][0]["two_theta"] - 27.0) < 0.05


def test_adaptive_noise_floor_is_recorded_and_suppresses_noise_candidates():
    x = np.linspace(5, 63.9, 690)
    y = 0.05 + 0.001 * (x - x[0])
    for centre, amplitude, fwhm in ((24, 1.0, .7), (47, .6, .55)):
        sigma = fwhm / (2 * np.sqrt(2 * np.log(2)))
        y += amplitude * np.exp(-0.5 * ((x - centre) / sigma) ** 2)
    y += np.random.default_rng(100).normal(0, .015, size=x.size)
    result = detect_peaks(x, y, sample_id="noise-floor", config=PeakDetectionConfig.sensitive())
    thresholds = result["resolved_thresholds"]
    assert result["peak_count"] == 2
    assert thresholds["minimum_prominence_intensity_units"] == thresholds["noise_floor_prominence_intensity_units"]
    assert thresholds["minimum_prominence_intensity_units"] > thresholds["configured_minimum_prominence_intensity_units"]


@pytest.mark.parametrize("kwargs", [
    {"mode": "invalid"},
    {"minimum_prominence": -1},
    {"minimum_width_deg": 2, "maximum_width_deg": 1},
    {"width_relative_height": 1},
])
def test_invalid_detection_parameters(kwargs):
    with pytest.raises(ValueError):
        PeakDetectionConfig(**kwargs)


def test_invalid_profile_grid_is_rejected():
    with pytest.raises(ValueError, match="strictly increasing"):
        detect_peaks([1, 1, 2], [0, 1, 0], sample_id="bad")
