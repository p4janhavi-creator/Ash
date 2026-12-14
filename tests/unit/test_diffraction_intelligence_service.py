import numpy as np

from app.modules.diffraction_intelligence.diffraction_intelligence_service import DiffractionIntelligenceService
from app.modules.diffraction_intelligence.peak_detection import PeakDetectionConfig
from app.modules.diffraction_intelligence.reference_registry import ReferenceRegistry
from tests.fixtures.synthetic_reference_fixtures import synthetic_reference


def test_service_with_empty_library_does_not_identify_profile():
    x = np.linspace(5, 65, 300)
    y = np.exp(-.5 * ((x - 25) / .3) ** 2)
    result = DiffractionIntelligenceService().analyze_profile(
        {"Sample_ID": "synthetic-observation", "two_theta": x, "intensity": y,
         "source_reference": "synthetic profile", "processing_configuration_id": "p1"})
    assert result["identification"]["identification_category"] == "Insufficient evidence"
    assert result["identification"]["candidate_reference_id"] is None
    assert result["identification"]["score_is_probability"] is False
    assert result["mixture_analysis"]["status"] == "no_reference_candidates"
    assert "observed_radiation_not_provided_matching_not_attempted" in result["identification"]["uncertainty_indicators"]
    assert result["profile_features"]["Sample_ID"] == "synthetic-observation"


def test_service_coordinates_detection_features_matching_and_mixture():
    ref = synthetic_reference("fixture:svc", "Synthetic service phase", [16, 28, 43, 55], [1, .7, .8, .5])
    registry = ReferenceRegistry()
    registry.add_pattern(ref)
    service = DiffractionIntelligenceService(registry, peak_config=PeakDetectionConfig.sensitive())
    result = service.analyze_profile({"Sample_ID": "S-service", "two_theta": np.asarray(ref.two_theta_deg),
                                      "intensity": np.asarray(ref.intensity), "source_reference": "fixture input",
                                      "processing_configuration_id": "synthetic-proc"},
                                     observed_radiation=ref.radiation)
    assert result["peak_detection"]["peak_count"] >= 4
    assert result["profile_features"]["Sample_ID"] == "S-service"
    assert result["ranked_reference_candidates"][0]["reference_is_synthetic_fixture"] is True
    assert result["identification"]["candidate_reference_id"] == "fixture:svc"
    assert result["mixture_analysis"]["status"] == "fitted"
    assert result["source_reference"] == "fixture input"


def test_service_loads_existing_processed_profile_without_assuming_radiation():
    service = DiffractionIntelligenceService()
    path = "data/processed/diffraction/processed_profiles/Sample_1.npz"
    result = service.analyze_npz(path)
    assert result["Sample_ID"] == "Sample_1.dat"
    assert result["radiation"] is None
    assert result["identification"]["identification_category"] == "Insufficient evidence"
