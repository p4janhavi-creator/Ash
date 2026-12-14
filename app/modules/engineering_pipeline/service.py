from __future__ import annotations
from typing import Any
from app.modules.feedstock_assessment.schemas import FeedstockAssessmentRequest
from app.modules.feedstock_assessment.service import FeedstockAssessmentService
from app.modules.pretreatment.schemas import PretreatmentRequest, PretreatmentPlanner
from app.modules.conversion_modelling.schemas import ConversionRequest, Quantity
from app.modules.conversion_modelling.service import ConversionModellingService
from app.modules.process_optimisation.schemas import OptimisationRequest
from app.modules.process_optimisation.service import ProcessOptimisationService

class EngineeringPipelineService:
    def __init__(self):
        self.feedstock = FeedstockAssessmentService()
        self.pretreatment = PretreatmentPlanner()
        self.conversion = ConversionModellingService()
        self.optimisation = ProcessOptimisationService()

    def run(self, *, sample_id: str, feedstock: FeedstockAssessmentRequest | dict[str, Any] | None = None,
            pretreatment: PretreatmentRequest | dict[str, Any] | None = None,
            conversion: ConversionRequest | dict[str, Any] | None = None,
            optimisation: OptimisationRequest | dict[str, Any] | None = None) -> dict[str, Any]:
        outputs = {"sample_id": sample_id, "model_version": "engineering-pipeline-0.1", "input_provenance": {},
                   "feedstock_assessment": None, "pretreatment": None, "conversion": None, "optimisation": None,
                   "material_balance": None, "energy_balance": None,
                   "unavailable_values": [], "warnings": []}
        if feedstock is not None:
            item = feedstock if isinstance(feedstock, FeedstockAssessmentRequest) else FeedstockAssessmentRequest.model_validate(feedstock)
            if item.sample_id != sample_id: raise ValueError("feedstock sample_id mismatch")
            outputs["feedstock_assessment"] = self.feedstock.assess(item).model_dump(mode="json")
            outputs["input_provenance"]["feedstock"] = outputs["feedstock_assessment"]["input_provenance"]
        if pretreatment is not None:
            item = pretreatment if isinstance(pretreatment, PretreatmentRequest) else PretreatmentRequest.model_validate(pretreatment)
            if item.sample_id != sample_id: raise ValueError("pretreatment sample_id mismatch")
            outputs["pretreatment"] = self.pretreatment.evaluate(item).model_dump(mode="json")
        else:
            outputs["unavailable_values"].append("pretreatment_route_not_configured")
        if conversion is not None:
            item = conversion if isinstance(conversion, ConversionRequest) else ConversionRequest.model_validate(conversion)
            if item.sample_id != sample_id: raise ValueError("conversion sample_id mismatch")
            outputs["conversion"] = self.conversion.model(item).model_dump(mode="json")
            outputs["material_balance"] = self.conversion.material_balance(sample_id,
                feed_mass_kg=item.feed_mass_kg, gypsum_mass_fraction=item.gypsum_mass_fraction,
                input_provenance=item.input_provenance).model_dump(mode="json")
            unavailable = lambda unit: Quantity(unit=unit)
            outputs["energy_balance"] = self.conversion.energy_balance(
                mass_kg=item.feed_mass_kg, heat_capacity_kj_kg_k=unavailable("kJ/kg/K"),
                initial_temperature_c=unavailable("degC"), final_temperature_c=unavailable("degC"),
                provenance=item.input_provenance).model_dump(mode="json")
        else:
            outputs["unavailable_values"].append("conversion_inputs_not_supplied")
        if optimisation is not None:
            item = optimisation if isinstance(optimisation, OptimisationRequest) else OptimisationRequest.model_validate(optimisation)
            if item.sample_id != sample_id: raise ValueError("optimisation sample_id mismatch")
            outputs["optimisation"] = self.optimisation.run(item).model_dump(mode="json")
        else:
            outputs["unavailable_values"].append("optimisation_not_configured")
        outputs["warnings"].append("Outputs are conditional engineering calculations; no unconfigured treatment route or process performance is inferred.")
        return outputs
