import pytest
from pydantic import ValidationError

from app.modules.diffraction_intelligence.reference_schemas import (
    CalculatedDiffractionPattern,
    ExperimentalDiffractionPattern,
    MineralReferenceMetadata,
    RadiationMetadata,
    ReferenceProvenance,
    ReferenceValidationResult,
)


def provenance():
    return ReferenceProvenance(source_name="test fixture", license_name="test-only",
                               retrieval_method="unit test", notes="synthetic fixture")


def radiation(wavelength=1.5406):
    return RadiationMetadata(radiation_id="Cu-Ka1", wavelength_angstrom=wavelength)


def test_patterns_are_distinct_types_with_explicit_provenance():
    common = dict(reference_id="synthetic:quartz", pattern_id="p1", mineral_name="Synthetic quartz",
                  two_theta_deg=(10, 20, 30), intensity=(0.1, 1, 0.2), radiation=radiation(),
                  provenance=provenance(), synthetic_fixture=True)
    experimental = ExperimentalDiffractionPattern(**common, instrument="fixture instrument")
    calculated = CalculatedDiffractionPattern(**common, calculation_method="fixture", radiation_model="monochromatic")
    assert experimental.data_type == "experimental_pattern"
    assert calculated.data_type == "calculated_pattern"
    assert experimental.provenance.source_name == "test fixture"


@pytest.mark.parametrize("changes", [
    {"two_theta_deg": (), "intensity": ()},
    {"intensity": (0, 0, 0)},
    {"two_theta_deg": (10, 20, 19)},
    {"intensity": (1, 2)},
])
def test_invalid_or_empty_patterns_are_rejected(changes):
    data = dict(reference_id="r", pattern_id="p", mineral_name="m", two_theta_deg=(10, 20, 30),
                intensity=(1, .5, .2), radiation=radiation(), provenance=provenance(),
                calculation_method="test", radiation_model="single line")
    data.update(changes)
    with pytest.raises(ValidationError):
        CalculatedDiffractionPattern(**data)


def test_metadata_requires_provenance_and_validation_result_consistency():
    ref = MineralReferenceMetadata(reference_id="synthetic:m", mineral_name="Synthetic M", provenance=provenance(), synthetic_fixture=True)
    assert ref.data_type == "mineral_metadata"
    with pytest.raises(ValidationError):
        ReferenceValidationResult(reference_id="x", valid=False)
