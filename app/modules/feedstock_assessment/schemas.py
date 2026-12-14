"""Typed contracts for evidence aggregation and process-requirement decisions."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.composition_intelligence.schemas import CompositionAnalysisResult, XRFRecord
from app.modules.diffraction_intelligence.reference_schemas import RadiationMetadata


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvidenceProvenance(StrictModel):
    source_name: str = Field(min_length=1)
    source_uri: str | None = None
    source_sha256: str | None = None
    source_record_id: str | None = None
    collection_method: str = Field(min_length=1)


class FeedstockMetadata(StrictModel):
    sample_id: str = Field(min_length=1)
    material_category: str | None = None
    reported_contaminants: list[str] | None = None
    batch_id: str | None = None
    supplier: str | None = None
    source_provenance: EvidenceProvenance | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    values_are_independently_verified: bool = False


class PhysicalMeasurement(StrictModel):
    value: float | None = Field(allow_inf_nan=False)
    unit: str = Field(min_length=1)
    measurement_method: str | None = None
    provenance: EvidenceProvenance | None = None


class FeedstockRequirements(StrictModel):
    """Only externally justified criteria are configured; defaults set none."""
    requirement_set_id: str = "unconfigured"
    criteria: dict[str, "CriterionThreshold"] = Field(default_factory=dict)
    required_evidence: tuple[Literal["composition", "diffraction", "feedstock_metadata", "physical_measurements"], ...] = ()
    rationale: str | None = None


class CriterionThreshold(StrictModel):
    minimum: float | None = None
    maximum: float | None = None
    unit: str = Field(min_length=1)
    source_reference: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    allow_calculated_oxide_equivalent: bool = False

    @model_validator(mode="after")
    def valid_range(self):
        if self.minimum is None and self.maximum is None:
            raise ValueError("criterion must define a minimum and/or maximum")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("criterion minimum cannot exceed maximum")
        return self


class DiffractionProfileInput(StrictModel):
    sample_id: str = Field(min_length=1)
    two_theta: list[float] = Field(min_length=3, max_length=200_000)
    intensity: list[float] = Field(min_length=3, max_length=200_000)
    source_reference: str | None = None
    processing_configuration_id: str | None = None
    radiation: RadiationMetadata | None = None


class FeedstockAssessmentRequest(StrictModel):
    sample_id: str = Field(min_length=1)
    xrf_record: XRFRecord | None = None
    composition_analysis: CompositionAnalysisResult | None = None
    diffraction_profile: DiffractionProfileInput | None = None
    diffraction_analysis: DiffractionEvidence | None = None
    feedstock_metadata: FeedstockMetadata | None = None
    physical_measurements: dict[str, PhysicalMeasurement] = Field(default_factory=dict)
    requirements: FeedstockRequirements = Field(default_factory=FeedstockRequirements)


class DiffractionEvidence(StrictModel):
    data_type: Literal["diffraction_intelligence_analysis"]
    Sample_ID: str
    source_reference: str | None = None
    processing_configuration_id: str | None = None
    radiation: dict[str, Any] | None = None
    peak_detection: dict[str, Any] = Field(default_factory=dict)
    peak_features: list[dict[str, Any]] = Field(default_factory=list)
    profile_features: dict[str, Any] = Field(default_factory=dict)
    ranked_reference_candidates: list[dict[str, Any]] = Field(default_factory=list)
    identification: dict[str, Any] = Field(default_factory=dict)
    mixture_analysis: dict[str, Any] = Field(default_factory=dict)
    scientific_scope: str | None = None


FeedstockAssessmentRequest.model_rebuild()


class FeedstockAssessmentResult(StrictModel):
    data_type: Literal["feedstock_assessment"] = "feedstock_assessment"
    sample_id: str
    assessment_timestamp: datetime
    input_provenance: dict[str, Any]
    available_evidence: list[str]
    missing_evidence: list[str]
    derived_indicators: dict[str, Any]
    dimensions: dict[str, Any]
    classification: Literal[
        "Suitable based on available evidence",
        "Potentially suitable — additional verification required",
        "Conditional suitability",
        "Unsuitable based on identified constraints",
        "Insufficient evidence",
    ]
    supporting_evidence: list[str]
    contradicting_evidence: list[str]
    missing_information: list[str]
    assumptions: list[str]
    limitations: list[str]
    recommended_next_measurements: list[str]
    warnings: list[str]

