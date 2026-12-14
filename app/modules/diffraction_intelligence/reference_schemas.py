"""Typed contracts for traceable mineral-reference records.

No reference is valid without an explicit data type, source provenance and a
non-empty diffraction pattern payload. Synthetic fixtures are marked as such
and are never represented as real mineral reference data.
"""

from __future__ import annotations

from typing import Annotated, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ReferenceProvenance(StrictRecord):
    source_name: str = Field(min_length=1)
    source_uri: str | None = None
    source_record_id: str | None = None
    license_name: str = Field(min_length=1)
    retrieved_at: str | None = None
    retrieval_method: str = Field(min_length=1)
    checksum_sha256: str | None = None
    notes: str | None = None


class RadiationMetadata(StrictRecord):
    radiation_id: str = Field(min_length=1)
    wavelength_angstrom: float = Field(gt=0)
    wavelength_uncertainty_angstrom: float = Field(default=0.0, ge=0)
    emission_line: str | None = None
    monochromatic: bool = True
    source_description: str | None = None
    source_uri: str | None = None


class MineralReferenceMetadata(StrictRecord):
    data_type: Literal["mineral_metadata"] = "mineral_metadata"
    reference_id: str = Field(min_length=1)
    mineral_name: str = Field(min_length=1)
    chemical_formula: str | None = None
    mineral_group: str | None = None
    aliases: tuple[str, ...] = ()
    provenance: ReferenceProvenance
    synthetic_fixture: bool = False


class CrystallographicStructureReference(StrictRecord):
    data_type: Literal["crystal_structure"] = "crystal_structure"
    structure_id: str = Field(min_length=1)
    reference_id: str = Field(min_length=1)
    source_name: str = Field(min_length=1)
    provenance: ReferenceProvenance
    space_group: str | None = None
    cell_a_angstrom: float | None = Field(default=None, gt=0)
    cell_b_angstrom: float | None = Field(default=None, gt=0)
    cell_c_angstrom: float | None = Field(default=None, gt=0)
    cell_alpha_deg: float | None = Field(default=None, gt=0, le=180)
    cell_beta_deg: float | None = Field(default=None, gt=0, le=180)
    cell_gamma_deg: float | None = Field(default=None, gt=0, le=180)
    cif_text: str | None = None
    synthetic_fixture: bool = False

    @model_validator(mode="after")
    def has_structure_content(self):
        cell = (self.cell_a_angstrom, self.cell_b_angstrom, self.cell_c_angstrom)
        if not self.cif_text and not all(v is not None for v in cell):
            raise ValueError("structure requires CIF text or all three cell lengths")
        return self


class _DiffractionPattern(StrictRecord):
    reference_id: str = Field(min_length=1)
    pattern_id: str = Field(min_length=1)
    mineral_name: str = Field(min_length=1)
    two_theta_deg: tuple[float, ...] = Field(min_length=3)
    intensity: tuple[float, ...] = Field(min_length=3)
    radiation: RadiationMetadata
    provenance: ReferenceProvenance
    synthetic_fixture: bool = False
    pattern_notes: str | None = None

    @field_validator("two_theta_deg", "intensity")
    @classmethod
    def finite_values(cls, values):
        array = np.asarray(values, dtype=float)
        if not np.isfinite(array).all():
            raise ValueError("pattern values must be finite")
        return tuple(float(v) for v in array)

    @model_validator(mode="after")
    def validate_pattern(self):
        if len(self.two_theta_deg) != len(self.intensity):
            raise ValueError("pattern axis and intensity must have equal lengths")
        x, y = np.asarray(self.two_theta_deg), np.asarray(self.intensity)
        if np.any(np.diff(x) <= 0):
            raise ValueError("pattern two_theta_deg must be strictly increasing")
        if not np.any(y != 0):
            raise ValueError("empty or all-zero pattern is not a valid diffraction reference")
        return self


class ExperimentalDiffractionPattern(_DiffractionPattern):
    data_type: Literal["experimental_pattern"] = "experimental_pattern"
    instrument: str | None = None
    specimen_preparation: str | None = None
    measurement_conditions: dict[str, str | float | int | bool] = Field(default_factory=dict)


class CalculatedDiffractionPattern(_DiffractionPattern):
    data_type: Literal["calculated_pattern"] = "calculated_pattern"
    structure_id: str | None = None
    calculation_method: str = Field(min_length=1)
    radiation_model: str = Field(min_length=1)


DiffractionReferencePattern = Annotated[
    ExperimentalDiffractionPattern | CalculatedDiffractionPattern,
    Field(discriminator="data_type"),
]


class ReferenceValidationResult(StrictRecord):
    data_type: Literal["reference_validation_result"] = "reference_validation_result"
    reference_id: str = Field(min_length=1)
    valid: bool
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    validated_pattern_type: Literal["experimental_pattern", "calculated_pattern"] | None = None

    @model_validator(mode="after")
    def consistency(self):
        if self.valid and self.errors:
            raise ValueError("a valid reference cannot include errors")
        if not self.valid and not self.errors:
            raise ValueError("an invalid reference must report at least one error")
        return self
