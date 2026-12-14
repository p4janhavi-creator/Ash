from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(Contract):
    source: str = Field(min_length=1)
    source_uri: str | None = None
    rationale: str = Field(min_length=1)


class OperationDefinition(Contract):
    operation_id: str = Field(min_length=1)
    operation_type: Literal["physical_separation", "washing", "solid_liquid_separation", "drying", "size_reduction", "classification", "custom"]
    purpose: str = Field(min_length=1)
    required_inputs: list[str] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)
    expected_benefit: str | None = None
    potential_material_losses: str | None = None
    water_requirement: dict[str, Any] | None = None
    energy_requirement: dict[str, Any] | None = None
    waste_streams: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    evidence: Evidence | None = None


class PretreatmentRequest(Contract):
    sample_id: str = Field(min_length=1)
    feedstock_assessment: dict[str, Any] | None = None
    xrf_composition: dict[str, Any] | None = None
    mineralogical_evidence: dict[str, Any] | None = None
    contaminant_information: dict[str, Any] | None = None
    physical_properties: dict[str, Any] = Field(default_factory=dict)
    target_product_specifications: dict[str, Any] = Field(default_factory=dict)
    process_constraints: dict[str, Any] = Field(default_factory=dict)
    available_inputs: list[str] = Field(default_factory=list)
    operation_catalog: list[OperationDefinition] = Field(default_factory=list)
    proposed_sequence: list[str] = Field(default_factory=list)
    input_provenance: dict[str, Any] = Field(default_factory=dict)


class PretreatmentResult(Contract):
    data_type: Literal["pretreatment_evaluation"] = "pretreatment_evaluation"
    sample_id: str
    status: Literal["recommended", "conditional", "not_recommended", "not_assessable"]
    sequence: list[str]
    operation_results: list[dict[str, Any]]
    material_flow: dict[str, Any]
    unresolved_risks: list[str]
    missing_inputs: list[str]
    explanations: list[str]
    input_provenance: dict[str, Any]
    model_version: str = "pretreatment-0.1"


class PretreatmentPlanner:
    """Validates configured routes; it does not infer treatment efficacy."""
    DEPENDENCIES = {"washing": (), "solid_liquid_separation": ("washing",), "drying": ("solid_liquid_separation",), "classification": ("size_reduction",)}

    def evaluate(self, request: PretreatmentRequest | dict[str, Any]) -> PretreatmentResult:
        req = request if isinstance(request, PretreatmentRequest) else PretreatmentRequest.model_validate(request)
        by_id = {op.operation_id: op for op in req.operation_catalog}
        errors: list[str] = []
        missing: set[str] = set()
        risks: list[str] = []
        rows: list[dict[str, Any]] = []
        if len(by_id) != len(req.operation_catalog):
            errors.append("Operation identifiers must be unique.")
        if len(set(req.proposed_sequence)) != len(req.proposed_sequence):
            errors.append("An operation may occur only once in this configured sequence.")
        seen_types: set[str] = set()
        for op_id in req.proposed_sequence:
            op = by_id.get(op_id)
            if op is None:
                errors.append(f"Operation {op_id!r} is absent from the operation catalog.")
                continue
            deps = self.DEPENDENCIES.get(op.operation_type, ())
            absent = [d for d in deps if d not in seen_types]
            if absent:
                errors.append(f"{op.operation_id}: prerequisite operation(s) not earlier in sequence: {', '.join(absent)}.")
            unavailable = [name for name in op.required_inputs if name not in req.available_inputs]
            missing.update(unavailable)
            evidenced = op.evidence is not None
            if not evidenced:
                risks.append(f"{op.operation_id}: effectiveness and benefit are unverified; no removal or improvement is claimed.")
            risks.extend(f"{op.operation_id}: {risk}" for risk in op.risks)
            rows.append({"operation_id": op.operation_id, "operation_type": op.operation_type,
                         "status": "conditional" if unavailable or not evidenced else "configured_with_evidence",
                         "missing_inputs": unavailable, "evidence": op.evidence.model_dump(mode="json") if op.evidence else None,
                         "parameters": op.parameters, "benefit_claimed": bool(evidenced and op.expected_benefit)})
            seen_types.add(op.operation_type)
        if errors:
            status = "not_recommended"
        elif not req.proposed_sequence:
            status = "not_assessable"
        elif missing or any(row["status"] == "conditional" for row in rows):
            status = "conditional"
        else:
            status = "recommended"
        explanations = errors or (["No treatment route was configured; no route was inferred without evidenced criteria."] if not rows else [])
        return PretreatmentResult(sample_id=req.sample_id, status=status, sequence=req.proposed_sequence,
                                  operation_results=rows,
                                  material_flow={"quantitative_flow": "unavailable", "reason": "No sourced operation yields or stream measurements were supplied."},
                                  unresolved_risks=risks, missing_inputs=sorted(missing), explanations=explanations,
                                  input_provenance=req.input_provenance)
