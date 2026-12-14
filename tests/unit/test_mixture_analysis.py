import numpy as np
import pytest
from scipy.integrate import trapezoid

from app.modules.diffraction_intelligence.mixture_analysis import fit_reference_mixtures
from app.modules.diffraction_intelligence.reference_matching import RadiationCompatibilityError
from tests.fixtures.synthetic_reference_fixtures import synthetic_reference


def unit_area(pattern):
    x = np.asarray(pattern.two_theta_deg)
    y = np.asarray(pattern.intensity)
    y = np.clip(y - np.min(y), 0, None)
    return x, y / trapezoid(y, x)


def test_nnls_selects_synthetic_mixture_and_recovers_model_weights():
    a = synthetic_reference("fixture:A", "Synthetic A", [12, 22, 33], [1, .7, .8])
    b = synthetic_reference("fixture:B", "Synthetic B", [18, 40, 52], [1, .6, .9])
    distractor = synthetic_reference("fixture:C", "Synthetic C", [14, 29, 48], [1, .5, .4])
    x, ya = unit_area(a); _, yb = unit_area(b); _, yc = unit_area(distractor)
    y = .35 * ya + .65 * yb + .001 * yc
    result = fit_reference_mixtures(x, y, [a, b, distractor], observed_radiation=a.radiation,
                                    max_phases=3, peak_position_tolerance_deg=.2)
    assert set(result["selected_references"]) == {"fixture:A", "fixture:B"}
    assert result["model_estimate_weights"]["fixture:A"] == pytest.approx(.35, abs=.04)
    assert result["model_estimate_weights"]["fixture:B"] == pytest.approx(.65, abs=.04)
    assert result["model_weights_are_phase_percentages"] is False
    assert result["residual"]["relative_l2"] < .08


def test_no_references_is_not_reported_as_a_valid_fit():
    x = np.linspace(5, 65, 100)
    result = fit_reference_mixtures(x, np.zeros_like(x), [],
                                    observed_radiation=synthetic_reference("f", "Synthetic", [20]).radiation)
    assert result["status"] == "no_reference_candidates"
    assert result["selected_references"] == []


def test_mixture_fit_rejects_unconvertible_radiation():
    ref = synthetic_reference("fixture:A", "Synthetic A", [20, 35, 50], wavelength=1.0)
    x = np.asarray(ref.two_theta_deg)
    incompatible = ref.radiation.model_copy(update={"wavelength_angstrom": 100.0})
    with pytest.raises(RadiationCompatibilityError, match="Bragg conversion"):
        fit_reference_mixtures(x, np.asarray(ref.intensity), [ref], observed_radiation=incompatible)
