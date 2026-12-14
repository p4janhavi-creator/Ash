import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.modules.pretreatment.schemas import PretreatmentPlanner, PretreatmentRequest, OperationDefinition, Evidence
from app.modules.conversion_modelling.schemas import ConversionRequest, Quantity
from app.modules.conversion_modelling.service import ConversionModellingService, MOLAR
from app.modules.process_optimisation.schemas import OptimisationRequest
from app.modules.process_optimisation.service import ProcessOptimisationService
from app.modules.engineering_pipeline.service import EngineeringPipelineService

def q(value, unit, source="fixture:synthetic"):
    return Quantity(value=value, unit=unit, availability="provided", source=source)

def test_pretreatment_unconfigured_and_dependencies():
    service=PretreatmentPlanner()
    assert service.evaluate(PretreatmentRequest(sample_id="s")).status == "not_assessable"
    req=PretreatmentRequest(sample_id="s", operation_catalog=[OperationDefinition(operation_id="dry",operation_type="drying",purpose="dry")], proposed_sequence=["dry"])
    assert service.evaluate(req).status == "not_recommended"

def test_pretreatment_missing_evidence_is_conditional():
    op=OperationDefinition(operation_id="wash",operation_type="washing",purpose="configured wash",required_inputs=["water"],expected_benefit="configured purpose")
    result=PretreatmentPlanner().evaluate(PretreatmentRequest(sample_id="s",operation_catalog=[op],proposed_sequence=["wash"]))
    assert result.status == "conditional" and result.missing_inputs == ["water"]
    assert result.operation_results[0]["benefit_claimed"] is False

def test_gypsum_stoichiometry_and_source():
    result=ConversionModellingService().model(ConversionRequest(sample_id="s",feed_mass_kg=q(1,"kg"),gypsum_mass_fraction=q(1,"fraction")))
    st=result.stoichiometry
    assert st.status == "calculated"
    assert st.mass_closure_error_g_mol == pytest.approx(0, abs=1e-10)
    assert st.theoretical_hemihydrate_kg == pytest.approx(MOLAR["CaSO4·0.5H2O"]/MOLAR["CaSO4·2H2O"])
    assert st.theoretical_released_water_kg == pytest.approx(MOLAR["1.5H2O"]/MOLAR["CaSO4·2H2O"])
    assert result.actual_conversion_yield is None and result.conversion_model_status == "not_modelled"

def test_unknown_gypsum_fraction_keeps_theoretical_product_unavailable():
    result=ConversionModellingService().model(ConversionRequest(sample_id="s",feed_mass_kg=q(2,"kg")))
    assert result.stoichiometry.theoretical_hemihydrate_kg is None
    assert result.missing_inputs == ["gypsum_mass_fraction"]

def test_material_balance_and_energy_inputs():
    service=ConversionModellingService()
    bal=service.material_balance("s",feed_mass_kg=q(1,"kg"),gypsum_mass_fraction=q(.5,"fraction"))
    assert bal.status == "incomplete" and bal.closure_error_kg is None
    energy=service.energy_balance(mass_kg=q(2,"kg"),heat_capacity_kj_kg_k=q(1,"kJ/kg/K"),initial_temperature_c=q(20,"degC"),final_temperature_c=q(30,"degC"))
    assert energy.theoretical_heat_kj == 20 and energy.equipment_energy_kj is None

def test_optimisation_bounds_constraints_and_pareto():
    req={"sample_id":"s","variables":[{"name":"water","unit":"L","minimum":1,"maximum":3,"step":1,"source":"fixture config","applicability":"synthetic"}],
         "objectives":[{"name":"minimise_water","unit":"L","direction":"minimise","coefficient_by_variable":{"water":1},"source":"configured model"}],
         "constraints":[{"name":"availability","variable":"water","operator":"<=","value":2,"unit":"L","source":"fixture","validation_status":"provided_unvalidated"}]}
    result=ProcessOptimisationService().run(req)
    assert result.status == "optimised" and result.search_completeness["complete"]
    assert result.candidates[0]["feasible"] and not result.candidates[-1]["feasible"]
    assert result.pareto_front

def test_prediction_objective_disabled_and_empty_configuration():
    result=ProcessOptimisationService().run({"sample_id":"s","mode":"prediction_based","objectives":[{"name":"maximise_conversion","unit":"fraction","direction":"maximise","source":"unconfigured"}]})
    assert result.status == "prediction_objectives_disabled" and result.candidates == []

def test_optimisation_truncation_and_prediction_model_contract():
    base={"sample_id":"s","mode":"prediction_based",
          "variables":[{"name":"temperature","unit":"degC","minimum":1,"maximum":3,"step":1,"source":"fixture","applicability":"synthetic"}],
          "objectives":[{"name":"maximise_conversion","unit":"fraction","direction":"maximise","source":"model output"}],
          "validated_model":{"validated":True,"version":"v1","scope":"fixture only","validation_evidence":"synthetic unit contract","model_type":"linear_objective_equations",
              "objectives":{"maximise_conversion":{"unit":"fraction","constant":0,"coefficient_by_variable":{"temperature":0.1},"validation_evidence":"held-out fixture"}}},
          "maximum_evaluations":2}
    result=ProcessOptimisationService().run(base)
    assert result.status == "search_truncated" and result.search_completeness["complete"] is False
    assert len(result.candidates)==2

def test_partial_pipeline_and_api_validation(tmp_path,monkeypatch):
    output=EngineeringPipelineService().run(sample_id="s")
    assert output["conversion"] is None and "conversion_inputs_not_supplied" in output["unavailable_values"]
    from app.api import routes
    monkeypatch.setattr(routes.optimisation_store,"root",tmp_path)
    client=TestClient(app)
    response=client.post("/api/v1/conversion/model",json={"sample_id":"s"})
    assert response.status_code == 200 and response.json()["conversion_model_status"] == "not_modelled"
    bad=client.post("/api/v1/pretreatment/evaluate",json={"sample_id":"s","proposed_sequence":["missing"]})
    assert bad.status_code == 200 and bad.json()["status"] == "not_recommended"
    opt=client.post("/api/v1/optimisation/run",json={"sample_id":"api-test"})
    assert opt.status_code == 200 and opt.json()["status"] == "not_optimised_insufficient_configuration"
    mass=client.post("/api/v1/conversion/mass-balance",json={"sample_id":"api-test"})
    assert mass.status_code == 200 and mass.json()["status"] == "incomplete"
