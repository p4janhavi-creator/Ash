import numpy as np

from app.modules.diffraction_intelligence.feature_extraction import extract_features
from app.modules.diffraction_intelligence.peak_detection import PeakDetectionConfig, detect_peaks


def detect(x, y):
    return detect_peaks(x, y, sample_id="S-2", config=PeakDetectionConfig.sensitive(),
                        processing_configuration_id="proc-2")


def test_multiple_peak_features_and_provenance():
    x = np.linspace(5, 63.9, 690)
    y = np.exp(-0.5 * ((x - 20) / 0.3) ** 2) + 0.8 * np.exp(-0.5 * ((x - 40) / 0.4) ** 2)
    detection = detect(x, y)
    peak_rows, profile = extract_features(x, y, detection, source_reference="source.dat")
    assert len(peak_rows) == profile["Peak_count"] == 2
    assert profile["Mean_peak_spacing_degrees"] == __import__("pytest").approx(20, abs=.1)
    assert profile["Integrated_intensity"] > 0
    assert all(r["Processing_configuration_id"] == "proc-2" for r in peak_rows)
    assert peak_rows[0]["Source_reference"] == profile["Source_reference"] == "source.dat"
    assert peak_rows[0]["Detection_configuration"] == profile["Detection_configuration"]


def test_zero_peak_features_are_safe_and_keep_profile_statistics():
    x = np.linspace(5, 63.9, 690)
    y = np.zeros_like(x)
    peak_rows, profile = extract_features(x, y, detect(x, y))
    assert peak_rows == []
    assert profile["Peak_count"] == 0
    assert profile["Mean_intensity"] == 0
    assert profile["Integrated_intensity"] == 0
    assert profile["Mean_peak_prominence"] is None
    assert profile["Mean_peak_spacing_degrees"] is None
    assert profile["Peak_position_span_degrees"] is None
