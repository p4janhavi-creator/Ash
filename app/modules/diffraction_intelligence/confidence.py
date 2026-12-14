"""Heuristic evidence categories; matching scores are never probabilities."""

from __future__ import annotations

from typing import Any, Iterable


IDENTIFICATION_CATEGORIES = (
    "Strong candidate", "Tentative candidate", "Ambiguous identification", "Insufficient evidence"
)


def report_identification(
    candidates: Iterable[dict[str, Any]],
    *,
    sample_id: str,
    competing_candidate_limit: int = 5,
    ambiguity_delta: float = 0.08,
    strong_score: float = 0.75,
    strong_coverage: float = 0.70,
    tentative_score: float = 0.45,
    tentative_coverage: float = 0.40,
) -> dict[str, Any]:
    """Build a cautious ranked candidate result with explicit uncertainty flags."""
    if not isinstance(sample_id, str) or not sample_id.strip():
        raise ValueError("sample_id must be a non-empty string")
    if competing_candidate_limit < 1 or ambiguity_delta < 0:
        raise ValueError("competing_candidate_limit must be positive and ambiguity_delta non-negative")
    ordered = sorted(list(candidates), key=lambda row: float(row.get("candidate_match_score", 0)), reverse=True)
    if not ordered:
        return {
            "data_type": "mineral_identification_result", "Sample_ID": sample_id,
            "identification_category": "Insufficient evidence", "candidate_match_score": None,
            "candidate_reference_id": None, "candidate_mineral_name": None,
            "candidate_reference_data_type": None, "candidate_reference_is_synthetic_fixture": None,
            "candidate_reference_provenance": None,
            "score_is_probability": False, "matched_reference_peaks": [],
            "unmatched_observed_peaks": [], "unmatched_reference_peaks": [], "reference_coverage": None,
            "whole_pattern_similarity": None, "competing_candidates": [],
            "uncertainty_indicators": ["reference_library_empty_or_no_compatible_references"],
            "reference_available": False,
            "interpretation": "No compatible mineral references were available; no mineral identification was made.",
        }
    top = ordered[0]
    top_score = float(top.get("candidate_match_score", 0.0))
    coverage = float(top.get("reference_coverage", 0.0))
    next_score = float(ordered[1].get("candidate_match_score", 0.0)) if len(ordered) > 1 else 0.0
    margin = top_score - next_score
    close = [c for c in ordered[1:] if top_score - float(c.get("candidate_match_score", 0)) <= ambiguity_delta]
    if close:
        category = "Ambiguous identification"
    elif top_score >= strong_score and coverage >= strong_coverage and (len(ordered) == 1 or margin > ambiguity_delta):
        category = "Strong candidate"
    elif top_score >= tentative_score and coverage >= tentative_coverage:
        category = "Tentative candidate"
    else:
        category = "Insufficient evidence"

    flags = []
    if coverage < strong_coverage:
        flags.append("incomplete_reference_peak_coverage")
    if len(top.get("unmatched_observed_peaks", [])):
        flags.append("unmatched_observed_peaks_present")
    if float(top.get("whole_pattern_similarity", 0)) < 0.5:
        flags.append("low_whole_pattern_similarity")
    if close:
        flags.append("competing_candidates_have_similar_scores")
    if top.get("reference_is_synthetic_fixture"):
        flags.append("synthetic_reference_fixture_only")
    if top.get("radiation_conversion_applied"):
        flags.append("reference_angles_converted_between_monochromatic_wavelengths")
    if top.get("reference_data_type") == "calculated_pattern":
        flags.append("calculated_reference_pattern_used")
    if float(top.get("effective_angular_tolerance_deg", 0)) >= 0.5:
        flags.append("broad_angular_tolerance_increases_match_uncertainty")
    return {
        "data_type": "mineral_identification_result", "Sample_ID": sample_id,
        "identification_category": category, "candidate_match_score": top_score,
        "score_is_probability": False, "score_interpretation": "Uncalibrated ranking score on a 0–1 scale.",
        "candidate_reference_id": top.get("reference_id"), "candidate_mineral_name": top.get("mineral_name"),
        "candidate_reference_data_type": top.get("reference_data_type"),
        "candidate_reference_is_synthetic_fixture": bool(top.get("reference_is_synthetic_fixture", False)),
        "candidate_reference_provenance": top.get("reference_provenance"),
        "matched_reference_peaks": top.get("matched_reference_peaks", []),
        "unmatched_observed_peaks": top.get("unmatched_observed_peaks", []),
        "unmatched_reference_peaks": top.get("unmatched_reference_peaks", []),
        "reference_coverage": coverage,
        "whole_pattern_similarity": float(top.get("whole_pattern_similarity", 0)),
        "competing_candidates": [{"reference_id": c.get("reference_id"), "mineral_name": c.get("mineral_name"),
                                  "candidate_match_score": float(c.get("candidate_match_score", 0)),
                                  "reference_coverage": float(c.get("reference_coverage", 0)),
                                  "whole_pattern_similarity": float(c.get("whole_pattern_similarity", 0)),
                                  "score_is_probability": False}
                                 for c in ordered[1:competing_candidate_limit + 1]],
        "uncertainty_indicators": flags,
        "reference_available": True,
        "interpretation": "A candidate category is a heuristic evidence summary, not a verified mineral identification or calibrated probability.",
    }
