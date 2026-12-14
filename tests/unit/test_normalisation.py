import numpy as np
import pytest
from scipy.integrate import trapezoid

from app.modules.diffraction_intelligence.normalisation import normalise_intensity


def test_maximum_normalisation_uses_max_and_preserves_input():
    axis = np.linspace(1.0, 4.0, 4)
    values = np.array([1.0, 2.0, 4.0, 2.0])
    original = values.copy()

    result = normalise_intensity(values, axis=axis, method="maximum")

    np.testing.assert_allclose(result, values / 4.0)
    np.testing.assert_array_equal(values, original)


def test_area_normalisation_has_unit_integral_and_accepts_signed_corrected_values():
    axis = np.linspace(1.0, 4.0, 4)
    values = np.array([-0.2, 2.0, 3.0, 1.0])

    result = normalise_intensity(values, axis=axis, method="area")

    assert trapezoid(result, axis) == pytest.approx(1.0)
    assert result.min() < 0


@pytest.mark.parametrize("method", ["maximum", "area"])
def test_normalisation_rejects_zero_or_nonpositive_denominator(method: str):
    with pytest.raises(ValueError, match="positive denominator"):
        normalise_intensity(np.zeros(5), axis=np.arange(5), method=method)


def test_normalisation_rejects_invalid_axis_method_and_values():
    with pytest.raises(ValueError, match="requires a two-theta axis"):
        normalise_intensity([1.0, 2.0], method="area")
    with pytest.raises(ValueError, match="strictly increasing"):
        normalise_intensity([1.0, 2.0], axis=[1.0, 1.0], method="area")
    with pytest.raises(ValueError, match="method"):
        normalise_intensity([1.0, 2.0], method="sum")
    with pytest.raises(ValueError, match="non-finite"):
        normalise_intensity([1.0, np.inf])
