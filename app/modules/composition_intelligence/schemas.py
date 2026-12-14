"""Contracts for XRF composition inputs and analysis outputs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.modules.composition_intelligence.analytes import canonical_analyte


CompositionType = Literal["elemental", "oxide", "mixed"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CompositionProvenance(StrictModel):
    source_name: str = Field(min_length=1)
    source_uri: str | None = None
    source_sha256: str | None = None
    source_record_id: str | None = None
    ingestion_format: Literal["csv", "json", "api", "manual"]
    license_name: str | None = None
    notes: str | None = None


class XRFInstrumentMetadata(StrictModel):
    instrument: str | None = None
    instrument_model: str | None = None
    measurement_date: str | None = None
    method: str | None = None
    atmosphere: str | None = None
    preparation: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class AnalyteMeasurement(StrictModel):
    analyte: str = Field(min_length=1)
    value: float | None = Field(default=None, allow_inf_nan=False)
    unit: str = Field(min_length=1)
    missing_reason: str | None = None
    uncertainty: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    detection_limit: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    reported_as: str | None = None

    @field_validator("analyte", "unit")
    @classmethod
    def trim_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class XRFRecord(StrictModel):
    data_type: Literal["xrf_composition_measurements"] = "xrf_composition_measurements"
    sample_id: str = Field(min_length=1)
    composition_type: CompositionType
    measurements: list[AnalyteMeasurement] = Field(min_length=1)
    provenance: CompositionProvenance
    instrument_metadata: XRFInstrumentMetadata = Field(default_factory=XRFInstrumentMetadata)

    @field_validator("sample_id")
    @classmethod
    def trim_sample_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("sample_id must not be blank")
        return value

    @model_validator(mode="after")
    def unique_analytes(self):
        names = [canonical_analyte(item.analyte).casefold() for item in self.measurements]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            raise ValueError(f"duplicate analytes after normalisation: {', '.join(duplicates)}")
        return self


class CompositionAnalysisResult(StrictModel):
    data_type: Literal["composition_analysis"] = "composition_analysis"
    sample_id: str
    composition_type: CompositionType
    measured_values: list[dict[str, Any]]
    converted_values: list[dict[str, Any]]
    normalised_values: list[dict[str, Any]] | None
    transformation_history: list[dict[str, Any]] = Field(default_factory=list)
    derived_indicators: dict[str, Any]
    quality_report: dict[str, Any]
    instrument_metadata: XRFInstrumentMetadata
    provenance: CompositionProvenance
    warnings: list[str] = Field(default_factory=list)

