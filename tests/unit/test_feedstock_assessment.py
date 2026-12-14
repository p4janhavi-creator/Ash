import pytest

from app.modules.composition_intelligence.service import CompositionIntelligenceService
from app.modules.feedstock_assessment.schemas import FeedstockAssessmentRequest
from app.modules.feedstock_assessment.service import FeedstockAssessmentService


def xrf(sample_id="F1", cao=45, so3=42):
    return {"sample_id": sample_id, "composition_type": "oxide",
            "measurements": [{"analyte": "CaO", "value": cao, "unit": "wt%"},
                             {"analyte": "SO3", "value": so3, "unit": "wt%"}],
            "provenance": {"source_name": "synthetic XRF fixture", "ingestion_format": "manual",
                           "license_name": "test-only"}}


def criterion(minimum=None, maximum=None):
    return {"minimum": minimum, "maximum": maximum, "unit": "wt_percent",
            "source_reference": "synthetic engineering requirement fixture",
            "rationale": "test software decision path only"}


def test_xrf_without_xrd_still_gets_chemical_assessment_and_missing_mineralogy():
    result = FeedstockAssessmentService().assess({"sample_id": "F1", "xrf_record": xrf(),
                                                  "requirements": {}})
    assert result.classification == "Potentially suitable — additional verification required"
    assert result.dimensions["chemical_composition_suitability"]["status"] == "unconfigured"
    assert result.dimensions["mineralogical_evidence"]["status"] == "unavailable_missing_diffraction"
    assert "composition" in result.available_evidence
    assert "diffraction" in result.missing_evidence
    assert any("threshold was invented" in warning for warning in result.warnings)


def test_xrd_without_xrf_and_missing_contaminant_information_are_explicit():
    profile = {"sample_id": "F2", "two_theta": [5, 6, 7, 8], "intensity": [0, 1, 0, 0],
               "source_reference": "synthetic diffraction fixture", "processing_configuration_id": "test"}
    result = FeedstockAssessmentService().assess({"sample_id": "F2", "diffraction_profile": profile})
    assert result.dimensions["chemical_composition_suitability"]["status"] == "not_assessed_missing_composition"
    assert result.dimensions["mineralogical_evidence"]["status"] == "insufficient_reference_evidence"
    assert result.dimensions["contaminant_evidence"]["status"] == "unavailable_missing_contaminant_information"
    assert result.classification == "Insufficient evidence"


def test_both_inputs_without_real_reference_remain_conditional_when_mineralogy_is_required():
    profile = {"sample_id": "F3", "two_theta": [5, 6, 7, 8], "intensity": [0, 1, 0, 0],
               "source_reference": "synthetic diffraction fixture", "processing_configuration_id": "test"}
    requirements = {"requirement_set_id": "test-sourceable", "criteria": {"CaO": criterion(minimum=40, maximum=50)},
                    "required_evidence": ["composition", "diffraction"], "rationale": "synthetic test only"}
    result = FeedstockAssessmentService().assess({"sample_id": "F3", "xrf_record": xrf("F3"),
                                                  "diffraction_profile": profile, "requirements": requirements})
    assert result.classification == "Conditional suitability"
    assert result.dimensions["chemical_composition_suitability"]["status"] == "meets_configured_criteria"
    assert result.dimensions["process_compatibility"]["status"] == "meets_configured_criteria"
    assert result.dimensions["mineralogical_evidence"]["status"] == "insufficient_reference_evidence"
    assert result.input_provenance["composition_provenance"]["source_name"] == "synthetic XRF fixture"
    assert result.input_provenance["diffraction_source_reference"] == "synthetic diffraction fixture"


def test_failed_configured_constraint_is_unsuitable_but_missing_data_is_not():
    requirements = {"requirement_set_id": "test-sourced", "criteria": {"CaO": criterion(minimum=60)},
                    "required_evidence": ["composition"], "rationale": "synthetic test only"}
    result = FeedstockAssessmentService().assess({"sample_id": "F1", "xrf_record": xrf(cao=45),
                                                  "requirements": requirements})
    assert result.classification == "Unsuitable based on identified constraints"
    assert result.contradicting_evidence
    missing = FeedstockAssessmentService().assess({"sample_id": "F1", "requirements": requirements})
    assert missing.classification != "Unsuitable based on identified constraints"


def test_calculated_oxide_equivalent_needs_explicit_requirement_permission():
    elemental = {"sample_id": "F4", "composition_type": "elemental",
                 "measurements": [{"analyte": "Ca", "value": 40, "unit": "wt%"}],
                 "provenance": {"source_name": "synthetic fixture", "ingestion_format": "manual"}}
    requirement = criterion(minimum=40)
    strict_result = FeedstockAssessmentService().assess({"sample_id": "F4", "xrf_record": elemental,
          "requirements": {"criteria": {"CaO": requirement}, "required_evidence": ["composition"]}})
    assert strict_result.classification == "Conditional suitability"
    assert strict_result.dimensions["process_compatibility"]["status"] == "not_evaluable_incomplete_or_incompatible_measurements"
    allowed = dict(requirement, allow_calculated_oxide_equivalent=True)
    permissive = FeedstockAssessmentService().assess({"sample_id": "F4", "xrf_record": elemental,
          "requirements": {"criteria": {"CaO": allowed}, "required_evidence": ["composition"]}})
    assert permissive.classification == "Suitable based on available evidence"


def test_conflicting_duplicate_composition_inputs_are_flagged_not_hidden():
    svc = CompositionIntelligenceService()
    record_a = svc.analyse(xrf(cao=45)).model_dump(mode="json")
    record_b = xrf(cao=46)
    result = FeedstockAssessmentService().assess({"sample_id": "F1", "xrf_record": record_b,
                                                  "composition_analysis": record_a})
    assert result.dimensions["measurement_quality"]["status"] == "conflicting_duplicate_measurement_inputs"
    assert any("different converted values" in warning for warning in result.dimensions["measurement_quality"]["warnings"])
    assert any("Conflicting input" in item for item in result.contradicting_evidence)
    assert result.classification == "Conditional suitability"
    conflicting_analysis = svc.analyse(xrf(cao=70)).model_dump(mode="json")
    constrained = FeedstockAssessmentService().assess({
        "sample_id": "F1", "xrf_record": xrf(cao=45), "composition_analysis": conflicting_analysis,
        "requirements": {"criteria": {"CaO": criterion(maximum=50)}, "required_evidence": ["composition"]}})
    assert constrained.classification == "Conditional suitability"


def test_no_data_is_insufficient_and_sample_ids_must_match():
    empty = FeedstockAssessmentService().assess({"sample_id": "F5"})
    assert empty.classification == "Insufficient evidence"
    with pytest.raises(ValueError, match="does not match"):
        FeedstockAssessmentService().assess({"sample_id": "F5", "xrf_record": xrf("F6")})
