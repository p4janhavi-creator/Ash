from __future__ import annotations
import json,uuid,math
from fastapi.testclient import TestClient
from app.main import app
from app.api import routes

def _isolate(monkeypatch,tmp_path):
    for store,name in ((routes.sample_store,"samples"),(routes.measurement_store,"measurements"),(routes.assessment_store,"assessments"),
        (routes.scenario_store,"scenarios"),(routes.simulation_result_store,"simulations"),(routes.impact_store,"impacts"),
        (routes.workflow_service.store,"workflows"),(routes.workflow_service.report_service.store,"workflow-reports"),
        (routes.report_service.store,"reports"),(routes.optimisation_store,"optimisation")):
        monkeypatch.setattr(store,"root",tmp_path/name)

def _new_sample(c,label):
    sid=f"E2E-{label}-{uuid.uuid4().hex[:6]}"
    res=c.post("/api/v1/samples",json={"sample_id":sid,"material_category":"SYNTHETIC E2E ONLY","metadata":{"dataset_id":label,"synthetic":True}})
    assert res.status_code==200
    return sid

def _xrf(c,sample):
    res=c.post("/api/v1/xrf/ingest",json={"file_format":"csv","source_name":"independent synthetic XRF only.csv","sample_id":sample,"composition_type":"oxide",
        "content":f"sample_id,analyte,value,unit,composition_type\n{sample},CaO,40,wt%,oxide\n{sample},SO3,37,wt%,oxide\n"})
    assert res.status_code==200;return res.json()["records"][0]

def _profile(sample,peaks):
    x=[float(i)/10 for i in range(100,501)]
    y=[.01+sum(amp*math.exp(-.5*((t-center)/width)**2) for center,amp,width in peaks) for t in x]
    return {"sample_id":sample,"two_theta":x,"intensity":y,"source_reference":"generated synthetic signal","processing_configuration_id":"e2e-synthetic-v1"}

def test_scenario_a_full_evidence_workflow_and_report(monkeypatch,tmp_path,request):
    _isolate(monkeypatch,tmp_path);c=TestClient(app);s=_new_sample(c,"A")
    xrf=_xrf(c,s); profile=_profile(s,[(20,.8,.3),(35,.4,.55)])
    diffraction=c.post("/api/v1/diffraction/analyze",json=profile).json()
    assessment=c.post("/api/v1/feedstock/assess",json={"sample_id":s,"xrf_record":xrf,"diffraction_profile":profile}).json()
    workflow=c.post("/api/v1/workflow/run",json={"sample_id":s,"input_provenance":{"classification":"synthetic test only"},
        "feedstock":{"sample_id":s,"xrf_record":xrf,"diffraction_profile":profile},"pretreatment":{"sample_id":s},
        "conversion":{"sample_id":s,"feed_mass_kg":{"value":1,"unit":"kg","availability":"provided","source":"synthetic fixture"},"gypsum_mass_fraction":{"value":None,"unit":"fraction"}},
        "simulation":{"sample_id":s,"stages":[{"stage_id":"wash","stage_type":"washing"}],"streams":[]},
        "impact":{"sample_id":s,"system_boundary":"configured_process_boundary"}})
    assert assessment["classification"]!="Suitable based on available evidence"
    assert diffraction["identification"]["identification_category"]=="Insufficient evidence"
    assert workflow.status_code==200 and workflow.json()["execution_status"]=="partial"
    report_id=workflow.json()["results"]["technical_report"]["report_id"]
    assert c.get(f"/api/v1/reports/{report_id}").status_code==200

def test_scenario_b_xrf_only_and_scenario_c_diffraction_only(monkeypatch,tmp_path):
    _isolate(monkeypatch,tmp_path);c=TestClient(app)
    a=_new_sample(c,"B"); record=_xrf(c,a)
    xrf_only=c.post("/api/v1/feedstock/assess",json={"sample_id":a,"xrf_record":record}).json()
    assert xrf_only["dimensions"]["mineralogical_evidence"]["status"]=="unavailable_missing_diffraction"
    b=_new_sample(c,"C"); profile=_profile(b,[(18,.6,.25)])
    d=c.post("/api/v1/diffraction/analyze",json=profile)
    assessed=c.post("/api/v1/feedstock/assess",json={"sample_id":b,"diffraction_profile":profile}).json()
    assert d.status_code==200 and assessed["dimensions"]["chemical_composition_suitability"]["status"]=="not_assessed_missing_composition"

def test_scenario_d_unknown_mineralogy_e_has_explicit_conflict(monkeypatch,tmp_path):
    _isolate(monkeypatch,tmp_path);c=TestClient(app);s=_new_sample(c,"D")
    profile=_profile(s,[(22,.5,.3)])
    result=c.post("/api/v1/diffraction/analyze",json=profile).json()
    assert result["identification"]["candidate_reference_id"] is None
    # Conflicting duplicate XRF and analysis values are surfaced by Feedstock Assessment.
    record=_xrf(c,s);analysis=c.post("/api/v1/composition/analyze",json={"xrf_record":record}).json()
    analysis["converted_values"][0]["value_wt_percent"]+=7
    conflicted=c.post("/api/v1/feedstock/assess",json={"sample_id":s,"xrf_record":record,"composition_analysis":analysis})
    assert conflicted.status_code==200
    assert conflicted.json()["dimensions"]["measurement_quality"]["status"]=="conflicting_duplicate_measurement_inputs"

def test_scenario_f_pretreatment_unknown_contaminant_has_no_benefit(monkeypatch,tmp_path):
    _isolate(monkeypatch,tmp_path);c=TestClient(app);s=_new_sample(c,"F")
    out=c.post("/api/v1/pretreatment/evaluate",json={"sample_id":s,"contaminant_information":None,
      "operation_catalog":[{"operation_id":"wash","operation_type":"washing","purpose":"test only","expected_benefit":"remove contaminant","required_inputs":["contaminant_identity","water"]}],"proposed_sequence":["wash"]}).json()
    assert out["status"]=="conditional" and out["operation_results"][0]["benefit_claimed"] is False

def test_scenario_g_stoichiometry_and_h_infeasible_optimisation(monkeypatch,tmp_path):
    _isolate(monkeypatch,tmp_path);c=TestClient(app);s=_new_sample(c,"GH")
    calc=c.post("/api/v1/conversion/model",json={"sample_id":s,"feed_mass_kg":{"value":3,"unit":"kg","availability":"provided","source":"independent synthetic scenario"},
      "gypsum_mass_fraction":{"value":1,"unit":"fraction","availability":"provided","source":"synthetic pure phase assumption"}}).json()
    assert calc["conversion_model_status"]=="not_modelled" and calc["actual_conversion_yield"] is None
    optim=c.post("/api/v1/optimisation/run",json={"sample_id":s,"variables":[{"name":"temperature","unit":"degC","minimum":10,"maximum":20,"step":5,"source":"synthetic bounds only","applicability":"test"}],
      "objectives":[{"name":"minimise_energy","unit":"kWh","direction":"minimise","coefficient_by_variable":{"temperature":1},"source":"synthetic objective"}],
      "constraints":[{"name":"impossible","variable":"temperature","operator":">=","value":50,"unit":"degC","source":"synthetic infeasible fixture","validation_status":"provided_unvalidated"}]}).json()
    assert all(not x["feasible"] for x in optim["candidates"]) and optim["pareto_front"]==[]

def test_scenario_i_known_stream_balance_j_factor_gap_and_k_independent_scenarios(monkeypatch,tmp_path):
    _isolate(monkeypatch,tmp_path);c=TestClient(app);s=_new_sample(c,"IJK")
    flow={"sample_id":s,"scenario_id":"flow-one","stages":[{"stage_id":"sep","stage_type":"solid_liquid_separation","input_stream_ids":["in"],"output_stream_ids":["solid","water"]}],"streams":[
      {"stream_id":"in","source_stage":"feedstock","destination_stage":"sep","stream_kind":"slurry","total_mass_kg":10,"solid_mass_kg":4,"liquid_mass_kg":6,"water_mass_kg":6},
      {"stream_id":"solid","source_stage":"sep","destination_stage":"solid_sink","stream_kind":"solid_residue","total_mass_kg":4,"solid_mass_kg":4,"liquid_mass_kg":0,"water_mass_kg":0},
      {"stream_id":"water","source_stage":"sep","destination_stage":"water_sink","stream_kind":"wastewater","total_mass_kg":6,"solid_mass_kg":0,"liquid_mass_kg":6,"water_mass_kg":6}]}
    run=c.post("/api/v1/simulation/run",json=flow).json()
    assert run["execution_status"]=="partial" and run["stages"][0]["balance_information"]["total_mass_kg"]["inlet_minus_outlet"]==0
    impact=c.post("/api/v1/impact/assess",json={"sample_id":s,"system_boundary":"configured_process_boundary","energy_kwh":{"value":9,"unit":"kWh","source":"synthetic meter","data_status":"measured"}}).json()
    assert next(v for v in impact["indicators"] if v["name"]=="electricity_ghg_emissions")["value"] is None
    scenarios=c.post("/api/v1/simulation/scenarios",json={"scenarios":[
      {"sample_id":s,"stages":[{"stage_id":"prep-a","stage_type":"feedstock_preparation"}],"streams":[],"configuration_snapshot":{"variant":"A"}},
      {"sample_id":s,"stages":[{"stage_id":"prep-b","stage_type":"size_reduction"}],"streams":[],"configuration_snapshot":{"variant":"B"}}]}).json()["scenarios"]
    assert len({x["scenario_id"] for x in scenarios})==2
    assert [x["input_snapshot"]["configuration_snapshot"]["variant"] for x in scenarios]==["A","B"]

def test_scenario_l_invalid_simulation_does_not_overwrite_prior_report(monkeypatch,tmp_path):
    _isolate(monkeypatch,tmp_path);c=TestClient(app);s=_new_sample(c,"L")
    report=c.post("/api/v1/reports/generate",json={"sample_id":s,"sections":{"prior":{"status":"complete"}}}).json()
    failed=c.post("/api/v1/simulation/run",json={"sample_id":s,"stages":[{"stage_id":"a","stage_type":"washing","input_stream_ids":["missing"]}],"streams":[]}).json()
    assert failed["execution_status"]=="invalid_configuration"
    assert c.get(f"/api/v1/reports/{report['report_id']}").json()["report_id"]==report["report_id"]
