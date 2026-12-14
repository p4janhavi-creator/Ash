import numpy as np
import pytest

from app.modules.diffraction_intelligence.reference_matching import (
    MatchOptions,
    RadiationCompatibilityError,
    convert_two_theta_radiation,
    match_reference,
    rank_references,
)
from app.modules.diffraction_intelligence.confidence import report_identification
from app.modules.diffraction_intelligence.reference_schemas import RadiationMetadata
from tests.fixtures.synthetic_reference_fixtures import synthetic_observation, synthetic_reference


def test_synthetic_correct_candidate_ranks_first_with_noise_and_shift():
    true_ref = synthetic_reference("fixture:A", "Synthetic phase A", [12, 20, 34, 49], [1, .7, .9, .5])
    other = synthetic_reference("fixture:B", "Synthetic phase B", [14, 23, 37, 53], [1, .7, .9, .5])
    x, y, peaks = synthetic_observation(true_ref, shift=.08, noise_sd=.001, seed=3)
    ranked = rank_references(x, y, peaks, references=[other, true_ref],
                             observed_radiation=true_ref.radiation,
                             options=MatchOptions(calibration_offset_deg=.08))
    assert ranked[0]["reference_id"] == "fixture:A"
    assert ranked[0]["score_is_probability"] is False
    assert ranked[0]["reference_is_synthetic_fixture"] is True
    assert ranked[0]["reference_coverage"] == pytest.approx(1)


def test_angular_calibration_and_unmatched_observed_peak_reporting():
    ref = synthetic_reference("fixture:A", "Synthetic phase A", [15, 30, 45])
    x, y, peaks = synthetic_observation(ref, shift=.2)
    peaks.append({"peak_id": 99, "peak_index": 500, "two_theta": 40.2, "height": .3})
    result = match_reference(x, y, peaks, ref, observed_radiation=ref.radiation,
                             options=MatchOptions(calibration_offset_deg=.2))
    assert len(result["matched_reference_peaks"]) == 3
    assert len(result["unmatched_observed_peaks"]) == 1
    assert result["unmatched_observed_peaks"][0]["two_theta_deg"] == pytest.approx(40)


def test_known_monochromatic_wavelength_conversion_uses_bragg_law():
    source = RadiationMetadata(radiation_id="A", wavelength_angstrom=1.0)
    target = RadiationMetadata(radiation_id="B", wavelength_angstrom=1.2)
    converted = convert_two_theta_radiation([30], source, target)
    expected = np.rad2deg(2 * np.arcsin(1.2 * np.sin(np.deg2rad(15))))
    assert converted[0] == pytest.approx(expected)
    nonmono = RadiationMetadata(radiation_id="multi", wavelength_angstrom=1.0, monochromatic=False)
    with pytest.raises(RadiationCompatibilityError, match="monochromatic"):
        convert_two_theta_radiation([30], nonmono, target)


def test_radiation_mismatch_is_converted_or_rejected_when_not_convertible():
    ref = synthetic_reference("fixture:A", "Synthetic phase A", [20, 35, 50], wavelength=1.0)
    target = RadiationMetadata(radiation_id="line B", wavelength_angstrom=1.1)
    tx = convert_two_theta_radiation(ref.two_theta_deg, ref.radiation, target)
    shifted = ref.model_copy(update={"two_theta_deg": tuple(tx), "radiation": target})
    x, y, peaks = synthetic_observation(shifted)
    result = match_reference(x, y, peaks, ref, observed_radiation=target)
    assert result["radiation_conversion_applied"] is True
    impossible = RadiationMetadata(radiation_id="impossible", wavelength_angstrom=100)
    with pytest.raises(RadiationCompatibilityError):
        match_reference(x, y, peaks, ref, observed_radiation=impossible)


def test_overlapping_reference_peaks_are_reported_without_forcing_a_phase_claim():
    ref = synthetic_reference("fixture:overlap", "Synthetic overlap", [30, 30.2, 45], width=.35)
    x, y, peaks = synthetic_observation(ref)
    result = match_reference(x, y, peaks, ref, observed_radiation=ref.radiation)
    assert result["candidate_match_score"] >= 0
    assert result["reference_peak_count"] >= 2
    assert "overlapping peaks can merge" in result["limitations"][-1]


def test_missing_observed_reference_peak_reduces_reference_coverage():
    ref = synthetic_reference("fixture:missing", "Synthetic missing-peak phase", [15, 30, 45])
    x = np.asarray(ref.two_theta_deg)
    y = np.asarray(ref.intensity).copy()
    missing = np.exp(-0.5 * ((x - 30) / .22 / (2 * np.sqrt(2 * np.log(2)))) ** 2)
    y -= missing
    y = np.clip(y, 0, None)
    peaks = [{"peak_id": i, "two_theta": p, "height": 1.0} for i, p in enumerate((15, 45))]
    result = match_reference(x, y, peaks, ref, observed_radiation=ref.radiation)
    assert result["reference_coverage"] == pytest.approx(2 / 3, abs=.02)


def test_unrelated_synthetic_profile_is_insufficient_and_duplicates_are_ambiguous():
    reference = synthetic_reference("fixture:A", "Synthetic A", [12, 25, 38])
    unrelated = synthetic_reference("fixture:far", "Synthetic far phase", [18, 43, 57])
    x, y, peaks = synthetic_observation(unrelated)
    candidate = match_reference(x, y, peaks, reference, observed_radiation=reference.radiation)
    no_match = report_identification([candidate], sample_id="synthetic-no-match")
    assert no_match["identification_category"] == "Insufficient evidence"

    duplicate = synthetic_reference("fixture:A-copy", "Synthetic A copy", [12, 25, 38])
    a = match_reference(x, y, peaks, reference, observed_radiation=reference.radiation)
    b = match_reference(x, y, peaks, duplicate, observed_radiation=duplicate.radiation)
    ambiguous = report_identification([a, b], sample_id="synthetic-ambiguous")
    assert ambiguous["identification_category"] == "Ambiguous identification"
    assert "competing_candidates_have_similar_scores" in ambiguous["uncertainty_indicators"]
