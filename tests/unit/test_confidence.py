import pytest

from app.modules.diffraction_intelligence.confidence import report_identification


def candidate(score, *, coverage=.9, whole=.9, name="M", synthetic=False, unmatched=0):
    return {"reference_id": name, "mineral_name": name, "candidate_match_score": score,
            "reference_coverage": coverage, "whole_pattern_similarity": whole,
            "reference_is_synthetic_fixture": synthetic,
            "matched_reference_peaks": [{"two_theta_deg": 20}],
            "unmatched_observed_peaks": [{"two_theta_deg": 45}] * unmatched,
            "reference_provenance": {"source_name": "synthetic test"},
            "effective_angular_tolerance_deg": .2}


def test_confidence_categories_and_non_probability_reporting():
    strong = report_identification([candidate(.91)], sample_id="S")
    tentative = report_identification([candidate(.55, coverage=.55)], sample_id="S")
    ambiguous = report_identification([candidate(.82, name="A"), candidate(.78, name="B")], sample_id="S")
    insufficient = report_identification([candidate(.2, coverage=.2)], sample_id="S")
    none = report_identification([], sample_id="S")
    assert strong["identification_category"] == "Strong candidate"
    assert tentative["identification_category"] == "Tentative candidate"
    assert ambiguous["identification_category"] == "Ambiguous identification"
    assert insufficient["identification_category"] == none["identification_category"] == "Insufficient evidence"
    assert strong["score_is_probability"] is False
    assert none["reference_available"] is False


def test_confidence_preserves_competitors_provenance_and_uncertainty_flags():
    result = report_identification([candidate(.8, name="A", synthetic=True, unmatched=1),
                                    candidate(.79, name="B")], sample_id="S")
    assert len(result["competing_candidates"]) == 1
    assert result["candidate_reference_provenance"]["source_name"] == "synthetic test"
    assert "synthetic_reference_fixture_only" in result["uncertainty_indicators"]
    assert "unmatched_observed_peaks_present" in result["uncertainty_indicators"]
    assert "competing_candidates_have_similar_scores" in result["uncertainty_indicators"]


def test_invalid_sample_identifier_is_rejected():
    with pytest.raises(ValueError):
        report_identification([], sample_id=" ")
