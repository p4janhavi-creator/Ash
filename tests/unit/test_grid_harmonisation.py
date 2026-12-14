import numpy as np
import pandas as pd
import pytest

from app.modules.diffraction_intelligence.angular_grid import harmonise_profile, harmonise_profiles


def _fwhm(axis: np.ndarray, intensity: np.ndarray, center: float) -> float:
    peak_index = int(np.argmax(intensity))
    half_height = intensity[peak_index] / 2
    left_candidates = np.flatnonzero(intensity[:peak_index] <= half_height)
    right_candidates = np.flatnonzero(intensity[peak_index + 1:] <= half_height)
    assert left_candidates.size and right_candidates.size
    left = int(left_candidates[-1])
    right = peak_index + 1 + int(right_candidates[0])
    left_crossing = axis[left] + (half_height - intensity[left]) * (
        axis[left + 1] - axis[left]
    ) / (intensity[left + 1] - intensity[left])
    right_crossing = axis[right - 1] + (half_height - intensity[right - 1]) * (
        axis[right] - axis[right - 1]
    ) / (intensity[right] - intensity[right - 1])
    assert abs(axis[peak_index] - center) < 1
    return float(right_crossing - left_crossing)


@pytest.mark.parametrize("method", ["linear", "pchip"])
def test_harmonisation_preserves_synthetic_peak(method: str):
    source_x = np.arange(0.12, 40.0, 0.0855)
    peak_center = 12.345
    sigma = 0.18
    source_y = 2.0 + np.exp(-0.5 * ((source_x - peak_center) / sigma) ** 2)
    profile = pd.DataFrame({"two_theta": source_x, "intensity": source_y})
    original = profile.copy(deep=True)
    target_x = np.linspace(5.0, 39.9, 409)

    result = harmonise_profile(profile, target_x, method=method)

    peak = int(np.argmax(result["intensity"].to_numpy()))
    observed_center = float(result["two_theta"].iloc[peak])
    expected_width = 2 * np.sqrt(2 * np.log(2)) * sigma
    observed_width = _fwhm(result["two_theta"].to_numpy(), result["intensity"].to_numpy() - 2.0, peak_center)
    assert abs(observed_center - peak_center) <= 0.03
    assert abs(observed_width - expected_width) <= 0.04
    pd.testing.assert_frame_equal(profile, original)


def test_harmonisation_rejects_extrapolation_and_reports_sample_id():
    profile = pd.DataFrame({"two_theta": [1.0, 2.0, 3.0], "intensity": [2.0, 4.0, 2.0]})
    _, report = harmonise_profiles({"Sample_7.dat": profile}, [0.9, 1.5, 2.0])

    assert report["excluded_profile_count"] == 1
    assert report["exclusions"] == [{
        "Sample_ID": "Sample_7.dat",
        "reason": "Target grid extends beyond measured coverage; extrapolation is not allowed",
    }]


def test_harmonisation_validates_method_and_target_grid():
    profile = pd.DataFrame({"two_theta": [1.0, 2.0, 3.0], "intensity": [2.0, 4.0, 2.0]})
    with pytest.raises(ValueError, match="method"):
        harmonise_profile(profile, [1.0, 2.0], method="cubic")
    with pytest.raises(ValueError, match="strictly increasing"):
        harmonise_profile(profile, [1.0, 2.0, 2.0])


def test_pchip_handles_flat_regions_without_nonfinite_values():
    profile = pd.DataFrame({"two_theta": np.arange(10.0), "intensity": np.r_[np.zeros(5), np.ones(5)]})
    result = harmonise_profile(profile, np.linspace(0.0, 9.0, 31), method="pchip")
    assert np.isfinite(result.to_numpy()).all()
