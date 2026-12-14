from __future__ import annotations
import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.api import routes
from app.services.assessment_store import AssessmentResultStore

def isolate(monkeypatch,tmp_path):
    roots=((routes.sample_store,"samples"),(routes.measurement_store,"measurements"),(routes.assessment_store,"assessments"),
      (routes.simulation_result_store,"simulations"),(routes.optimisation_store,"optimisations"),(routes.impact_store,"impacts"),
      (routes.report_service.store,"reports"),(routes.workflow_service.report_service.store,"workflow-reports"),(routes.workflow_service.store,"workflows"))
    for store,name in roots:monkeypatch.setattr(store,"root",tmp_path/name)

def summary():return TestClient(app).get("/api/v1/dashboard/summary").json()

def sample(sid,classification="real",category="gypsum"):
    return {"sample_id":sid,"record_classification":classification,"material_category":category,"metadata":{},"source_provenance":{"source":"operator entry"}}

def test_dashboard_empty_application_has_zero_real_and_retained_categories(monkeypatch,tmp_path):
    isolate(monkeypatch,tmp_path);out=summary()
    assert out["total_samples"]==0 and out["recent_samples"]==[] and out["recent_activity"]==[]
    for key in ("completed_assessments","available_diffraction_results","available_composition_results","simulation_runs","optimisation_runs","impact_assessments","technical_reports"):
        assert out[key]==0
    assert out["synthetic_demo"]["counters"]["samples"]==0 and out["orphaned"]["artifact_count"]==0

def test_dashboard_one_registered_sample_without_analysis(monkeypatch,tmp_path):
    isolate(monkeypatch,tmp_path);routes.sample_store.save("R1",sample("R1"));out=summary()
    assert out["total_samples"]==1 and out["recent_samples"][0]["sample_id"]=="R1"
    assert out["available_diffraction_results"]==0 and out["available_composition_results"]==0

def test_dashboard_sample_with_diffraction_composition_and_assessment(monkeypatch,tmp_path):
    isolate(monkeypatch,tmp_path);routes.sample_store.save("R2",sample("R2"))
    routes.measurement_store.save("d1",{"sample_id":"R2","measurement_type":"diffraction_analysis","record":{"identification":{"status":"none"}}})
    routes.measurement_store.save("c1",{"sample_id":"R2","measurement_type":"composition_analysis","record":{"provenance":{"source_name":"instrument export"}}})
    routes.assessment_store.save("R2",{"sample_id":"R2","classification":"Potentially suitable — additional verification required"})
    out=summary();assert out["available_diffraction_results"]==1 and out["available_composition_results"]==1 and out["completed_assessments"]==1

def test_dashboard_multiple_samples_partition_activity_per_owner(monkeypatch,tmp_path):
    isolate(monkeypatch,tmp_path)
    for sid in ("R-A","R-B"):routes.sample_store.save(sid,sample(sid))
    routes.measurement_store.save("d-a",{"sample_id":"R-A","measurement_type":"diffraction_analysis"})
    routes.measurement_store.save("c-b",{"sample_id":"R-B","measurement_type":"composition_analysis"})
    routes.workflow_service.store.save("w-a",{"workflow_id":"w-a","sample_id":"R-A","execution_status":"partial"})
    out=summary();assert out["total_samples"]==2 and out["available_diffraction_results"]==1 and out["available_composition_results"]==1
    assert all(item["sample_id"] in {"R-A","R-B"} for item in out["recent_activity"])

def test_dashboard_synthetic_workflow_without_registered_sample_is_synthetic_not_real(monkeypatch,tmp_path):
    isolate(monkeypatch,tmp_path)
    routes.workflow_service.store.save("w-syn",{"workflow_id":"w-syn","sample_id":"SYN-workflow-9","execution_status":"partial","input_provenance":{"fixture":"synthetic software run"}})
    out=summary();assert out["total_samples"]==0 and out["recent_activity"]==[]
    assert out["synthetic_demo"]["counters"]["workflows"]==1 and out["orphaned"]["artifact_count"]==0

def test_dashboard_orphaned_analysis_and_report_are_retained_and_disclosed(monkeypatch,tmp_path):
    isolate(monkeypatch,tmp_path)
    routes.measurement_store.save("orphan-d",{"sample_id":"lost-sample","measurement_type":"diffraction_analysis"})
    routes.report_service.store.save("historic-1",{"report_id":"historic-1","sample_id":"lost-sample","content":"historic, not discarded"})
    out=summary();assert out["available_diffraction_results"]==0 and out["technical_reports"]==0
    assert out["orphaned"]["counters"]["diffraction_results"]==1 and out["orphaned"]["counters"]["technical_reports"]==1
    assert out["orphaned"]["artifact_count"]==2 and out["limitations"]
    assert routes.report_service.store.get("historic-1")["content"]=="historic, not discarded"

def test_dashboard_mixed_real_synthetic_and_orphan_activity(monkeypatch,tmp_path):
    isolate(monkeypatch,tmp_path);routes.sample_store.save("R3",sample("R3"));routes.sample_store.save("S3",sample("S3","synthetic","synthetic fixture"))
    routes.measurement_store.save("real-d",{"sample_id":"R3","measurement_type":"diffraction_analysis"})
    routes.measurement_store.save("synth-c",{"sample_id":"S3","measurement_type":"composition_analysis"})
    routes.impact_store.save("orphan-impact",{"sample_id":"unknown","status":"partial"})
    out=summary();assert out["total_samples"]==1 and out["available_diffraction_results"]==1 and out["available_composition_results"]==0
    assert out["synthetic_demo"]["counters"]["samples"]==1 and out["synthetic_demo"]["counters"]["composition_results"]==1
    assert out["orphaned"]["counters"]["impact_assessments"]==1

def test_dashboard_historical_direct_and_workflow_reports_remain_retrievable(monkeypatch,tmp_path):
    isolate(monkeypatch,tmp_path);routes.sample_store.save("R4",sample("R4"))
    historic={"report_id":"old-direct","sample_id":"R4","content":"direct report"}
    workflow={"report_id":"old-workflow","sample_id":"R4","content":"workflow report"}
    routes.report_service.store.save("old-direct",historic);routes.workflow_service.report_service.store.save("old-workflow",workflow)
    c=TestClient(app);out=c.get("/api/v1/dashboard/summary").json()
    assert out["technical_reports"]==2
    assert c.get("/api/v1/reports/old-direct").json()["content"]=="direct report"
    assert c.get("/api/v1/reports/old-workflow").json()["content"]=="workflow report"

def test_dashboard_counters_after_complete_real_sample_workflow(monkeypatch,tmp_path):
    isolate(monkeypatch,tmp_path);c=TestClient(app);sid="LIVE-"+uuid.uuid4().hex[:8]
    assert c.post("/api/v1/samples",json={"sample_id":sid,"material_category":"gypsum"}).status_code==200
    workflow=c.post("/api/v1/workflow/run",json={"sample_id":sid,"input_provenance":{"operator":"registered sample"}})
    assert workflow.status_code==200
    sim=c.post("/api/v1/simulation/run",json={"sample_id":sid,"stages":[{"stage_id":"prep","stage_type":"feedstock_preparation"}],"streams":[]})
    assert sim.status_code==200
    c.post("/api/v1/optimisation/run",json={"sample_id":sid})
    c.post("/api/v1/impact/assess",json={"sample_id":sid,"system_boundary":"configured_process_boundary"})
    out=c.get("/api/v1/dashboard/summary").json()
    assert out["total_samples"]==1 and out["simulation_runs"]==1 and out["optimisation_runs"]==1
    assert out["impact_assessments"]==1 and out["technical_reports"]==1 and out["synthetic_demo"]["counters"]["workflows"]==0

