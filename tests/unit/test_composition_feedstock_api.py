from fastapi.testclient import TestClient

from app.main import app
from app.api import routes
from app.services.assessment_store import AssessmentResultStore


def test_xrf_ingestion_and_composition_analysis_api(tmp_path, monkeypatch):
    from app.api import routes
    monkeypatch.setattr(routes.measurement_store,"root",tmp_path)
    client = TestClient(app)
    ingested = client.post("/api/v1/xrf/ingest", json={
        "file_format": "csv", "source_name": "synthetic-api.csv", "composition_type": "oxide",
        "content": "sample_id,analyte,value,unit,composition_type\nAPI-1,CaO,42,wt%,oxide\nAPI-1,SO3,40,wt%,oxide\n"})
    assert ingested.status_code == 200
    record = ingested.json()["records"][0]
    assert record["provenance"]["source_sha256"]
    analyzed = client.post("/api/v1/composition/analyze", json={"xrf_record": record})
    assert analyzed.status_code == 200
    assert analyzed.json()["derived_indicators"]["CaO_SO3_ratio"]["value"] == 42 / 40


def test_feedstock_assess_and_retrieve_persisted_result(tmp_path, monkeypatch):
    from app.api import routes
    monkeypatch.setattr(routes, "assessment_store", AssessmentResultStore(tmp_path))
    monkeypatch.setattr(routes.measurement_store,"root",tmp_path/"measurements")
    client = TestClient(app)
    payload = {"sample_id": "API-FEED", "xrf_record": {
        "sample_id": "API-FEED", "composition_type": "oxide",
        "measurements": [{"analyte": "CaO", "value": 40, "unit": "wt%"}],
        "provenance": {"source_name": "synthetic API fixture", "ingestion_format": "manual"}}}
    assessed = client.post("/api/v1/feedstock/assess", json=payload)
    assert assessed.status_code == 200
    assert assessed.json()["classification"] == "Potentially suitable — additional verification required"
    retrieved = client.get("/api/v1/feedstock/assessments/API-FEED")
    assert retrieved.status_code == 200
    assert retrieved.json()["sample_id"] == "API-FEED"
    missing = client.get("/api/v1/feedstock/assessments/missing")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "assessment_not_found"


def test_api_validation_errors_are_structured():
    response = TestClient(app).post("/api/v1/xrf/ingest", json={"file_format": "excel"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_error"
    assert response.json()["error"]["details"]
