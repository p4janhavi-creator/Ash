from __future__ import annotations
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Variable(Contract):
    name: str
    unit: str
    minimum: float
    maximum: float
    step: float
    source: str
    fixed: bool = False
    fixed_value: float | None = None
    applicability: str
    @model_validator(mode="after")
    def valid_bounds(self):
        if self.minimum > self.maximum or self.step <= 0: raise ValueError("invalid variable bounds or step")
        if self.fixed and (self.fixed_value is None or not self.minimum <= self.fixed_value <= self.maximum): raise ValueError("fixed_value must be configured within bounds")
        return self

class Objective(Contract):
    name: Literal["minimise_water", "minimise_energy", "minimise_material_loss", "minimise_cost", "maximise_conversion", "maximise_quality"]
    unit: str
    direction: Literal["minimise", "maximise"]
    coefficient_by_variable: dict[str, float] = Field(default_factory=dict)
    constant: float = 0
    source: str
    normalization_scale: float | None = Field(default=None, gt=0)
    weight: float | None = Field(default=None, ge=0)

class Constraint(Contract):
    name: str
    variable: str
    operator: Literal["<=", ">=", "=="]
    value: float
    unit: str
    source: str
    validation_status: Literal["validated", "provided_unvalidated"]

class OptimisationRequest(Contract):
    sample_id: str
    variables: list[Variable] = Field(default_factory=list)
    objectives: list[Objective] = Field(default_factory=list)
    constraints: list[Constraint] = Field(default_factory=list)
    mode: Literal["engineering", "prediction_based"] = "engineering"
    validated_model: dict[str, Any] | None = None
    maximum_evaluations: int = Field(default=10000, ge=1, le=1000000)
    input_provenance: dict[str, Any] = Field(default_factory=dict)

class OptimisationResult(Contract):
    data_type: Literal["process_optimisation"] = "process_optimisation"
    sample_id: str
    status: Literal["optimised", "not_optimised_insufficient_configuration", "prediction_objectives_disabled", "search_truncated"]
    candidates: list[dict[str, Any]]
    pareto_front: list[int]
    sensitivity: dict[str, Any]
    search_completeness: dict[str, Any]
    disabled_objectives: list[str]
    model_limitations: list[str]
    input_provenance: dict[str, Any]
    model_version: str = "bounded-grid-0.1"
