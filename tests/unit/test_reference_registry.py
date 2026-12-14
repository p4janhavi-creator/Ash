import json

import pytest

from app.modules.diffraction_intelligence.reference_registry import (
    ReferenceRegistry,
    normalise_mineral_name,
    validate_reference_pattern,
)
from app.modules.diffraction_intelligence.reference_schemas import (
    CalculatedDiffractionPattern,
    MineralReferenceMetadata,
    RadiationMetadata,
    ReferenceProvenance,
)


def source():
    return ReferenceProvenance(source_name="Synthetic fixture", license_name="test-only",
                               retrieval_method="unit test", notes="not a real reference")


def pattern():
    return CalculatedDiffractionPattern(
        reference_id="fixture:alpha", pattern_id="fixture:alpha:p1", mineral_name="  Alpha   mineral ",
        two_theta_deg=(10, 20, 30), intensity=(.2, 1, .1),
        radiation=RadiationMetadata(radiation_id="Cu-Ka1", wavelength_angstrom=1.5406),
        provenance=source(), synthetic_fixture=True, calculation_method="test fixture",
        radiation_model="monochromatic test line")


def test_empty_registry_is_explicit_and_round_trips(tmp_path):
    path = tmp_path / "registry.json"
    registry = ReferenceRegistry()
    registry.save(path)
    payload = json.loads(path.read_text())
    assert payload["pattern_count"] == 0
    assert "not a diffraction pattern" in payload["notice"]
    assert len(ReferenceRegistry.load(path).patterns) == 0


def test_registry_normalises_names_tracks_provenance_and_duplicate_ids():
    registry = ReferenceRegistry()
    metadata = registry.add_metadata(MineralReferenceMetadata(
        reference_id="fixture:alpha", mineral_name=" Alpha   mineral ", chemical_formula=" Al O2 ",
        aliases=("A phase",), provenance=source(), synthetic_fixture=True))
    registry.add_pattern(pattern())
    assert metadata.mineral_name == "Alpha mineral"
    assert metadata.chemical_formula == "AlO2"
    assert registry.find_by_name("a PHASE") == [metadata]
    assert registry.patterns_for_reference("fixture:alpha")[0].provenance.source_name == "Synthetic fixture"
    with pytest.raises(ValueError, match="duplicate diffraction"):
        registry.add_pattern(pattern())
    assert normalise_mineral_name(" Alpha   MINERAL ") == "alpha mineral"


def test_pattern_validation_rejects_missing_type_and_marks_synthetic():
    invalid = validate_reference_pattern({"reference_id": "r"})
    assert not invalid.valid and invalid.errors
    result = validate_reference_pattern(pattern().model_dump(mode="json"))
    assert result.valid and "synthetic fixture" in result.warnings[0]
