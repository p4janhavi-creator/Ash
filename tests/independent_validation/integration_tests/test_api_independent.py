from __future__ import annotations
import json,uuid
from fastapi.testclient import TestClient
from app.main import app
from app.api import routes

def test_unique_api_sample_xrf_composition_and_assessment_history(monkeypatch,tmp_path):
    monkeypatch.setattr(routes.sample_store,"root",tmp_path/"samples")
    monkeypatch.setattr(routes.measurement_store,"root",tmp_path/"measurements")
    monkeypatch.setattr(routes.assessment_store,"root",tmp_path/"assessments")
    c=TestClient(app); sample="IV-API-"+uuid.uuid4().hex[:8]
    created=c.post("/api/v1/samples",json={"sample_id":sample,"metadata":{"dataset":"independent synthetic test"}})
    assert created.status_code==200
    dup=c.post("/api/v1/samples",json={"sample_id":sample})
    assert dup.status_code==409 and "C:\\" not in dup.text
    xrf=c.post("/api/v1/xrf/ingest",json={"file_format":"csv","source_name":"independent synthetic.csv","sample_id":sample,"composition_type":"oxide",
        "content":f"sample_id,analyte,value,unit,composition_type\n{sample},CaO,40,wt%,oxide\n{sample},SO3,38,wt%,oxide\n"})
    assert xrf.status_code==200
    record=xrf.json()["records"][0]
    analysis=c.post("/api/v1/composition/analyze",json={"xrf_record":record,"normalize_total":True})
    assert analysis.status_code==200 and analysis.json()["normalised_values"] is not None
    assessment=c.post("/api/v1/feedstock/assess",json={"sample_id":sample,"xrf_record":record})
    assert assessment.status_code==200
    history=c.get(f"/api/v1/samples/{sample}/measurements")
    assert {x["measurement_type"] for x in history.json()["measurements"]}=={"xrf_record","composition_analysis"}
    assert c.get("/api/v1/samples/not-a-real-sample").status_code==404

def test_api_invalid_unit_oversize_and_malformed_requests_are_structured():
    c=TestClient(app)
    invalid=c.post("/api/v1/xrf/ingest",json={"file_format":"csv","source_name":"x","content":"sample_id,analyte,value,unit\ns,SiO2,4,bananas"})
    assert invalid.status_code==422 and invalid.json()["error"]["code"] in {"xrf_ingestion_error","request_validation_error"}
    large=c.post("/api/v1/xrf/ingest",json={"file_format":"csv","source_name":"large","content":"x"*5_000_001})
    assert large.status_code==422 and large.json()["error"]["code"]=="request_validation_error"
    malformed=c.post("/api/v1/impact/assess",content="{invalid",headers={"Content-Type":"application/json"})
    assert malformed.status_code==422
    assert "Traceback" not in malformed.text and "C:\\Users" not in malformed.text

def test_api_repeated_immutable_scenario_and_cross_sample_isolation(monkeypatch,tmp_path):
    monkeypatch.setattr(routes.scenario_store,"root",tmp_path/"scenario")
    monkeypatch.setattr(routes.simulation_result_store,"root",tmp_path/"result")
    c=TestClient(app); sid="immutable-"+uuid.uuid4().hex[:8]
    req={"sample_id":"sample-A","scenario_id":sid,"stages":[{"stage_id":"prep","stage_type":"feedstock_preparation"}],"streams":[]}
    first=c.post("/api/v1/simulation/scenarios",json={"scenarios":[req]})
    assert first.status_code==200
    duplicate=c.post("/api/v1/simulation/scenarios",json={"scenarios":[req]})
    assert duplicate.status_code==409
    assert c.get("/api/v1/simulation/results/sample-B").json()["results"]==[]

def test_endpoint_path_parameter_is_not_used_as_filesystem_path():
    c=TestClient(app)
    response=c.get("/api/v1/reports/%2E%2E%2Fsecrets")
    assert response.status_code in {404,422}
    assert "C:\\Users" not in response.text
