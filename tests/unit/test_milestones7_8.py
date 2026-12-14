import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.modules.process_simulation.schemas import ProcessSimulationService
from app.modules.impact_assessment.schemas import ImpactAssessmentService, ImpactRequest
from app.modules.engineering_pipeline.unified import UnifiedWorkflowService
from app.services.reporting import TechnicalReportService

def test_simulation_flags_unmodelled_stage_and_preserves_unknowns():
    request={"sample_id":"synthetic-a","scenario_id":"case-a","stages":[{"stage_id":"wash","stage_type":"washing","input_stream_ids":[],"output_stream_ids":["effluent"]}],
        "streams":[{"stream_id":"effluent","source_stage":"wash","destination_stage":"outside","total_mass_kg":None,"status":"simulated"}]}
    result=ProcessSimulationService().simulate(request)
    assert result.execution_status=="invalid_configuration"
    assert result.streams[0].total_mass_kg is None
    request["streams"][0]["destination_stage"]="waste_sink"
    result=ProcessSimulationService().simulate(request)
    assert result.execution_status=="partial"
    assert result.stages[0]["changes_calculated"] is False

def test_simulation_detects_cycles_and_bad_upstream_links():
    req={"sample_id":"s","stages":[
        {"stage_id":"a","stage_type":"washing","input_stream_ids":["ba"],"output_stream_ids":["ab"]},
        {"stage_id":"b","stage_type":"drying","input_stream_ids":["ab"],"output_stream_ids":["ba"]}],
        "streams":[{"stream_id":"ab","source_stage":"a","destination_stage":"b"},{"stream_id":"ba","source_stage":"b","destination_stage":"a"}]}
    assert ProcessSimulationService().simulate(req).execution_status=="invalid_configuration"

def test_impact_indicators_calculate_only_from_traced_inputs():
    req={"sample_id":"s","system_boundary":"configured_process_boundary",
         "freshwater_input_m3":{"value":2,"unit":"m3","source":"meter-1","data_status":"measured"},
         "process_water_m3":{"value":4,"unit":"m3","source":"meter-2","data_status":"measured"},
         "recovered_water_m3":{"value":1,"unit":"m3","source":"flow-meter-3","data_status":"measured"},
         "energy_kwh":{"value":10,"unit":"kWh","source":"meter-4","data_status":"measured"},
         "recovered_product_kg":{"value":2,"unit":"kg","source":"scale-1","data_status":"measured"},
         "electricity_emission_factor":{"value":.2,"unit":"kg CO2e/kWh","geographic_scope":"fixture region","source":"synthetic fixture","publication_version":"v1","applicability":"test only","calculation_method":"multiply"}}
    result=ImpactAssessmentService().assess(req)
    values={i["name"]:i["value"] for i in result.indicators}
    assert values["water_reuse_ratio"]==.25
    assert values["energy_intensity"]==5
    assert values["electricity_ghg_emissions"]==2
    assert result.status=="calculated_with_configured_data"

def test_impact_missing_values_and_factor_requirements():
    result=ImpactAssessmentService().assess({"sample_id":"s","system_boundary":"feedstock_receipt_to_recovered_product"})
    assert result.status=="partial"
    assert next(x for x in result.indicators if x["name"]=="energy_intensity")["value"] is None
    with pytest.raises(ValueError): ImpactRequest.model_validate({"sample_id":"s","system_boundary":"configured_process_boundary","electricity_emission_factor":{"value":.2,"unit":"kg CO2e/kWh"}})

def test_workflow_records_partial_stages_and_report():
    workflow=UnifiedWorkflowService()
    result=workflow.run({"sample_id":"synthetic","input_provenance":{"fixture":"synthetic software data"}})
    assert result["execution_status"]=="partial"
    assert result["results"]["technical_report"]["report_id"]
    assert workflow.store.get(result["workflow_id"])["sample_id"]=="synthetic"

def test_report_keeps_unavailable_and_provenance():
    report=TechnicalReportService().generate({"sample_id":"s","sections":{"energy":{"value":None,"status":"unavailable"}},"provenance":{"origin":"fixture"}})
    assert "unavailable" in report["content"]
    assert report["provenance"]["origin"]=="fixture"

def test_simulation_impact_workflow_report_api(monkeypatch,tmp_path):
    from app.api import routes
    for store,name in ((routes.simulation_result_store,"sim"),(routes.scenario_store,"scenario"),(routes.impact_store,"impact"),
                       (routes.workflow_service.store,"workflow"),(routes.workflow_service.report_service.store,"workflow-report"),
                       (routes.report_service.store,"report")):
        monkeypatch.setattr(store,"root",tmp_path/name)
    client=TestClient(app)
    sim={"sample_id":"api-s","stages":[{"stage_id":"feed","stage_type":"feedstock_preparation"}],"streams":[]}
    response=client.post("/api/v1/simulation/run",json=sim)
    assert response.status_code==200 and response.json()["execution_status"]=="partial"
    scenarios=client.post("/api/v1/simulation/scenarios",json={"scenarios":[sim]})
    assert scenarios.status_code==200
    sid=scenarios.json()["scenarios"][0]["scenario_id"]
    assert client.get(f"/api/v1/simulation/scenarios/{sid}").status_code==200
    assert client.get("/api/v1/simulation/results/api-s").json()["results"]
    impact=client.post("/api/v1/impact/assess",json={"sample_id":"api-s","system_boundary":"configured_process_boundary"})
    assert impact.status_code==200
    assert client.get("/api/v1/impact/results/api-s").status_code==200
    workflow=client.post("/api/v1/workflow/run",json={"sample_id":"api-s"})
    assert workflow.status_code==200
    wid=workflow.json()["workflow_id"]
    assert client.get(f"/api/v1/workflow/{wid}").status_code==200
    report=client.post("/api/v1/reports/generate",json={"sample_id":"api-s","sections":{"impact":impact.json()}})
    assert report.status_code==200
    assert client.get(f"/api/v1/reports/{report.json()['report_id']}").status_code==200

def test_synthetic_ingestion_to_integrated_report(monkeypatch,tmp_path):
    from app.api import routes
    for store,name in ((routes.assessment_store,"assessment"),(routes.sample_store,"sample"),(routes.measurement_store,"measurements"),
                       (routes.workflow_service.store,"workflow"),(routes.workflow_service.report_service.store,"workflow-report")):
        monkeypatch.setattr(store,"root",tmp_path/name)
    client=TestClient(app); sample="SYNTHETIC-E2E-01"
    created=client.post("/api/v1/samples",json={"sample_id":sample,"material_category":"SYNTHETIC TEST FIXTURE",
        "metadata":{"fixture":True},"source_provenance":{"label":"software-only; not measured"}})
    assert created.status_code==200
    imported=client.post("/api/v1/xrf/ingest",json={"file_format":"csv","source_name":"synthetic fixture only.csv",
        "sample_id":sample,"composition_type":"oxide","content":f"sample_id,analyte,value,unit,composition_type\n{sample},CaO,42,wt%,oxide\n{sample},SO3,40,wt%,oxide\n"})
    assert imported.status_code==200
    xrf=imported.json()["records"][0]
    profile={"sample_id":sample,"two_theta":[10,11,12,13,14],"intensity":[1,3,12,3,1],
             "source_reference":"synthetic software fixture only","processing_configuration_id":"synthetic-fixture-v1"}
    diffraction=client.post("/api/v1/diffraction/analyze",json=profile)
    assert diffraction.status_code==200
    history=client.get(f"/api/v1/samples/{sample}/measurements")
    assert history.status_code==200 and {row["measurement_type"] for row in history.json()["measurements"]}=={"xrf_record","diffraction_analysis"}
    assessment=client.post("/api/v1/feedstock/assess",json={"sample_id":sample,"xrf_record":xrf,"diffraction_profile":profile})
    assert assessment.status_code==200 and assessment.json()["classification"]!="Suitable based on available evidence"
    flow={"sample_id":sample,"scenario_id":"fixture-flow","stages":[{"stage_id":"feed-prep","stage_type":"feedstock_preparation",
          "input_stream_ids":["feed"],"output_stream_ids":["out"]}],"streams":[
          {"stream_id":"feed","source_stage":"feedstock","destination_stage":"feed-prep","total_mass_kg":1,"status":"configured","provenance":{"fixture":"synthetic"}},
          {"stream_id":"out","source_stage":"feed-prep","destination_stage":"product_sink","total_mass_kg":1,"status":"simulated","provenance":{"fixture":"synthetic"}}]}
    impact={"sample_id":sample,"system_boundary":"configured_process_boundary","freshwater_input_m3":{"value":.01,"unit":"m3","source":"synthetic fixture","data_status":"configured"}}
    workflow=client.post("/api/v1/workflow/run",json={"sample_id":sample,"input_provenance":{"fixture":"synthetic software fixture only"},
        "feedstock":{"sample_id":sample,"xrf_record":xrf,"diffraction_profile":profile},"pretreatment":{"sample_id":sample},
        "conversion":{"sample_id":sample,"feed_mass_kg":{"value":1,"unit":"kg","availability":"provided","source":"synthetic fixture"},
                       "gypsum_mass_fraction":{"value":.5,"unit":"fraction","availability":"provided","source":"synthetic fixture"}},
        "optimisation":{"sample_id":sample},"simulation":flow,"impact":impact})
    assert workflow.status_code==200
    body=workflow.json(); assert body["execution_status"]=="partial"
    assert body["results"]["technical_report"]["report_id"]
    assert body["results"]["conversion"]["conversion_model_status"]=="not_modelled"
    report_id=body["results"]["technical_report"]["report_id"]
    report=routes.workflow_service.report_service.store.get(report_id)
    assert "synthetic software fixture only" in report["content"]
