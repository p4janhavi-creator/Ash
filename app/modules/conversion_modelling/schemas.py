from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Quantity(Contract):
    value: float | None = Field(default=None, allow_inf_nan=False)
    unit: str = Field(min_length=1)
    availability: Literal["measured", "provided", "unavailable"] = "unavailable"
    source: str | None = None
    uncertainty: float | None = Field(default=None, ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def source_for_value(self):
        if self.value is not None and (self.availability == "unavailable" or not self.source):
            raise ValueError("a supplied value must be marked measured/provided and include its source")
        if self.value is None and self.availability != "unavailable":
            raise ValueError("a missing value must be marked unavailable")
        return self


class ConversionRequest(Contract):
    sample_id: str = Field(min_length=1)
    feed_mass_kg: Quantity = Field(default_factory=lambda: Quantity(unit="kg"))
    gypsum_mass_fraction: Quantity = Field(default_factory=lambda: Quantity(unit="fraction"))
    temperature: Quantity = Field(default_factory=lambda: Quantity(unit="degC"))
    pressure: Quantity = Field(default_factory=lambda: Quantity(unit="kPa"))
    residence_time: Quantity = Field(default_factory=lambda: Quantity(unit="s"))
    liquid_to_solid_ratio: Quantity = Field(default_factory=lambda: Quantity(unit="kg/kg"))
    solution_chemistry: dict[str, Any] = Field(default_factory=dict)
    additives: dict[str, Any] = Field(default_factory=dict)
    pretreatment_state: dict[str, Any] = Field(default_factory=dict)
    process_configuration: dict[str, Any] = Field(default_factory=dict)
    product_quality_requirements: dict[str, Any] = Field(default_factory=dict)
    input_provenance: dict[str, Any] = Field(default_factory=dict)


class StoichiometricResult(Contract):
    reaction: str
    basis: str
    molar_masses_g_mol: dict[str, float]
    feed_gypsum_kg: float | None
    theoretical_hemihydrate_kg: float | None
    theoretical_released_water_kg: float | None
    theoretical_mass_yield: float
    mass_closure_error_g_mol: float
    status: Literal["calculated", "insufficient_data"]
    source: str
    limitations: list[str]


class ConversionResult(Contract):
    data_type: Literal["alpha_hh_conversion_model"] = "alpha_hh_conversion_model"
    sample_id: str
    status: Literal["stoichiometry_calculated_process_not_modelled", "insufficient_data"]
    stoichiometry: StoichiometricResult
    conversion_model_status: Literal["not_modelled"] = "not_modelled"
    actual_conversion_yield: None = None
    product_quality: dict[str, Any]
    missing_inputs: list[str]
    assumptions: list[str]
    input_provenance: dict[str, Any]
    model_version: str = "conversion-stoichiometry-0.1"


class MaterialBalanceResult(Contract):
    sample_id: str
    status: Literal["closed", "incomplete", "invalid_inputs"]
    feed_mass_kg: float | None
    theoretical_gypsum_mass_kg: float | None
    theoretical_non_gypsum_solids_kg: float | None
    theoretical_hemihydrate_kg: float | None
    theoretical_released_water_kg: float | None
    measured_output_mass_kg: float | None
    total_input_mass_kg: float | None
    total_output_mass_kg: float | None
    unaccounted_mass_kg: float | None
    closure_error_kg: float | None
    missing_streams: list[str]
    input_provenance: dict[str, Any]


class EnergyBalanceResult(Contract):
    status: Literal["calculated_from_configured_inputs", "incomplete"]
    sensible_heat_kj: float | None
    latent_heat_kj: float | None
    theoretical_heat_kj: float | None
    equipment_energy_kj: None = None
    missing_inputs: list[str]
    input_provenance: dict[str, Any]
