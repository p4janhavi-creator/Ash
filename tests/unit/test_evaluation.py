import numpy as np

from app.modules.diffraction_intelligence.evaluation import evaluate_synthetic_profile, synthetic_profile
from app.modules.diffraction_intelligence.peak_detection import PeakDetectionConfig


def test_synthetic_validation_reports_truth_metrics_and_no_real_accuracy_claim():
    x = np.linspace(5, 63.9, 690)
    truth = [{"position": 20.0, "amplitude": 4.0, "fwhm": 0.65},
             {"position": 40.0, "amplitude": 3.0, "fwhm": 0.8}]
    y = synthetic_profile(x, truth, background="curved", noise_sd=.005, seed=2)
    result = evaluate_synthetic_profile(x, y, truth, config=PeakDetectionConfig.sensitive())
    assert result["matched_peak_count"] == 2
    assert result["precision"] == result["recall"] == 1
    assert result["mean_absolute_position_error_deg"] < .05
    assert result["mean_absolute_width_error_deg"] < .15
    assert result["real_world_accuracy_claim"] is False


def test_synthetic_profile_noise_is_deterministic():
    x = np.linspace(1, 20, 100)
    peak = [{"position": 10, "amplitude": 2, "fwhm": .5}]
    assert np.array_equal(synthetic_profile(x, peak, noise_sd=.1, seed=9),
                          synthetic_profile(x, peak, noise_sd=.1, seed=9))
