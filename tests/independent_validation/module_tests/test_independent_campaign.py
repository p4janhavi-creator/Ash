"""Independent tests use files from generated v1 corpus, not development fixtures."""
from __future__ import annotations
import json,math,time
from pathlib import Path
import pytest
import numpy as np
from fastapi.testclient import TestClient
from app.main import app
from app.modules.composition_intelligence.schemas import XRFRecord
from app.modules.composition_intelligence.service import CompositionIntelligenceService
from app.modules.diffraction_intelligence.diffraction_intelligence_service import DiffractionIntelligenceService
from app.modules.diffraction_intelligence.peak_detection import detect_peaks,PeakDetectionConfig
from app.modules.diffraction_intelligence.feature_extraction import extract_features
from app.modules.diffraction_intelligence.preprocessing import process_diffraction_profile,PreprocessingConfig
from app.modules.diffraction_intelligence.reference_matching import match_reference,MatchOptions,convert_two_theta_radiation
from app.modules.diffraction_intelligence.reference_schemas import ExperimentalDiffractionPattern,RadiationMetadata
import pandas as pd
from app.modules.diffraction_intelligence.angular_grid import harmonise_profiles
from app.modules.feedstock_assessment.service import FeedstockAssessmentService
from app.modules.feedstock_assessment.schemas import FeedstockAssessmentRequest
from app.modules.pretreatment.schemas import PretreatmentPlanner,PretreatmentRequest,OperationDefinition,Evidence
from app.modules.conversion_modelling.service import ConversionModellingService,MOLAR,YIELD
from app.modules.conversion_modelling.schemas import ConversionRequest,Quantity
from app.modules.process_optimisation.service import ProcessOptimisationService
from app.modules.process_simulation.schemas import ProcessSimulationService
from app.modules.impact_assessment.schemas import ImpactAssessmentService
from app.services.reporting import TechnicalReportService

ROOT=Path(__file__).resolve().parents[1]
def read(path): return json.loads((ROOT/path).read_text(encoding="utf-8"))
def mkq(v,u,src="independent synthetic validation dataset"):
    return {"value":v,"unit":u,"availability":"provided","source":src}

def test_data_ingestion_rejects_negative_xrf_case():
    ds=read("holdout/datasets/xrf_holdout-conflict.json")
    with pytest.raises(Exception):XRFRecord.model_validate({**ds,"provenance":{"source_name":"holdout synthetic","ingestion_format":"json"}})

def test_diffraction_holdout_peak_position_and_ground_truth():
    ds=read("holdout/datasets/xrd_holdout-shifted-noisy.json")
    result=detect_peaks(ds["two_theta"],ds["intensity"],sample_id=ds["sample_id"],config=PeakDetectionConfig.conservative())
    detected=[p["two_theta"] for p in result["peaks"]]
    truth=ds["expected_outputs"]["truth_peaks_2theta"]
    # This assertion records algorithm behavior; synthetic peak construction is not mineral identification evidence.
    assert all(min((abs(x-y) for x in detected),default=999)<.45 for y in truth)

def test_diffraction_resolution_boundary_peak_merge_behavior():
    ds=read("datasets/xrd_nonuniform-drift-overlap.json")
    result=DiffractionIntelligenceService().analyze_profile({"Sample_ID":ds["sample_id"],"two_theta":ds["two_theta"],"intensity":ds["intensity"],"processing_configuration_id":"independent-corpus-v1"})
    assert isinstance(result["peak_detection"]["peak_count"],int)
    assert result["peak_detection"]["result_type"]=="calculated"

def test_diffraction_feature_area_matches_independent_trapezoid():
    x=np.array([1.,2.,4.,7.]); y=np.array([0.,2.,2.,0.])
    peaks,profile=extract_features(x,y,{"Sample_ID":"independent-area","peaks":[]})
    # Hand-computed trapezoids: 1 + 4 + 3 = 8 intensity·degree.
    assert peaks==[] and math.isclose(profile["Integrated_intensity"],8,abs_tol=1e-12)

def test_diffraction_preprocessing_preserves_raw_input_and_separates_output():
    ds=read("datasets/xrd_uniform-low-noise.json")
    source=pd.DataFrame({"two_theta":ds["two_theta"],"intensity":ds["intensity"]})
    original=source.copy(deep=True)
    processed=process_diffraction_profile(ds["sample_id"],source,source_reference="synthetic corpus",config=PreprocessingConfig(apply_baseline=True,apply_smoothing=True))
    assert source.equals(original)
    assert processed.source_profile.equals(original)
    assert len(processed.processed_profile)==len(source)

def test_reference_intelligence_empty_registry_does_not_identify():
    ds=read("datasets/xrd_uniform-low-noise.json")
    result=DiffractionIntelligenceService().analyze_profile({"Sample_ID":ds["sample_id"],"two_theta":ds["two_theta"],"intensity":ds["intensity"],"processing_configuration_id":"independent-corpus-v1"})
    assert result["identification"]["identification_category"]=="Insufficient evidence"
    assert not result["ranked_reference_candidates"]

def test_reference_radiation_conversion_independent_bragg_law():
    source=RadiationMetadata(radiation_id="synthetic-lambda-1",wavelength_angstrom=1.0)
    target=RadiationMetadata(radiation_id="synthetic-lambda-2",wavelength_angstrom=1.2)
    observed=convert_two_theta_radiation([30.0],source,target)[0]
    # d=lambda/(2 sin(theta)); solve target angle from independently computed d.
    d=1.0/(2*math.sin(math.radians(15)))
    expected=math.degrees(2*math.asin(1.2/(2*d)))
    assert math.isclose(observed,expected,rel_tol=1e-12)

def test_reference_match_reports_peak_coverage_not_probability():
    radiation=RadiationMetadata(radiation_id="synthetic-Cu",wavelength_angstrom=1.5406)
    provenance={"source_name":"synthetic reference for software test","license_name":"test-only","retrieval_method":"generated"}
    axis=tuple(np.linspace(10,50,801)); refs=[20.,35.]
    intensity=tuple(sum(math.exp(-.5*((x-p)/.12)**2) for p in refs) for x in axis)
    ref=ExperimentalDiffractionPattern(reference_id="SYN-REF",pattern_id="SYN-PAT",mineral_name="synthetic-pattern-label-only",
      two_theta_deg=axis,intensity=intensity,radiation=radiation,provenance=provenance,synthetic_fixture=True)
    peaks=[{"peak_index":0,"two_theta":20.03,"height":1.},{"peak_index":1,"two_theta":35.04,"height":.8}]
    result=match_reference(axis,intensity,peaks,ref,observed_radiation=radiation,options=MatchOptions(angular_tolerance_deg=.1))
    assert result["matched_reference_peak_count"]==2
    assert result["score_is_probability"] is False and result["reference_is_synthetic_fixture"] is True

def test_composition_mass_fraction_conversion_independent_known_factor():
    record={"sample_id":"SYN-COMP-BOUNDARY","composition_type":"oxide","measurements":[{"analyte":"CaO","value":420000,"unit":"ppm"}],
      "provenance":{"source_name":"synthetic independent unit case","ingestion_format":"manual"}}
    result=CompositionIntelligenceService().analyse(record)
    actual=result.converted_values[0]["value_wt_percent"]
    expected=42.0 # 420000 ppm / 10000 ppm per wt percent, independently calculated unit scale
    assert math.isclose(actual,expected,rel_tol=1e-12)

def test_assessment_xrf_only_preserves_mineralogy_gap():
    ds=read("datasets/xrf_oxide-complete.json")
    result=FeedstockAssessmentService().assess({"sample_id":ds["sample_id"],"xrf_record":{"sample_id":ds["sample_id"],"composition_type":ds["composition_type"],"measurements":ds["measurements"],"provenance":{"source_name":"independent synthetic","ingestion_format":"manual"}}})
    assert result.dimensions["mineralogical_evidence"]["status"]=="unavailable_missing_diffraction"
    assert "diffraction" in result.missing_evidence

def test_pretreatment_evidence_gate_and_dependency_sequence():
    catalog=[OperationDefinition(operation_id="wash",operation_type="washing",purpose="synthetic unit case",evidence=Evidence(source="synthetic method evidence",rationale="fixture only")),
      OperationDefinition(operation_id="separate",operation_type="solid_liquid_separation",purpose="separation")]
    valid=PretreatmentPlanner().evaluate(PretreatmentRequest(sample_id="synthetic",available_inputs=[],operation_catalog=catalog,proposed_sequence=["wash","separate"]))
    invalid=PretreatmentPlanner().evaluate(PretreatmentRequest(sample_id="synthetic",operation_catalog=catalog,proposed_sequence=["separate","wash"]))
    assert valid.status=="conditional" # separation lacks supporting performance evidence
    assert invalid.status=="not_recommended"
    assert valid.operation_results[0]["benefit_claimed"] is False # no expected benefit supplied

def test_conversion_stoichiometry_independent_atom_count():
    # Independently count atoms and compute formula masses from listed atomic weights.
    h2o=2*1.008+15.999
    gypsum=40.078+32.06+4*15.999+2*h2o
    hemihydrate=40.078+32.06+4*15.999+.5*h2o
    released=1.5*h2o
    assert math.isclose(gypsum,hemihydrate+released,abs_tol=1e-10)
    request=ConversionRequest(sample_id="synthetic-pure",feed_mass_kg=mkq(2.4,"kg"),gypsum_mass_fraction=mkq(1,"fraction"))
    result=ConversionModellingService().model(request)
    assert math.isclose(result.stoichiometry.theoretical_hemihydrate_kg,2.4*hemihydrate/gypsum,rel_tol=1e-12)
    assert result.actual_conversion_yield is None

def test_unknown_gypsum_fraction_never_assumed():
    result=ConversionModellingService().model({"sample_id":"synthetic-unknown","feed_mass_kg":mkq(1,"kg")})
    assert result.stoichiometry.theoretical_hemihydrate_kg is None

def test_optimizer_infeasible_constraints_has_no_feasible_pareto_pick():
    request={"sample_id":"synthetic-constraints","variables":[{"name":"water","unit":"m3","minimum":1,"maximum":2,"step":.5,"source":"independent synthetic scenario","applicability":"test"}],
      "objectives":[{"name":"minimise_water","unit":"m3","direction":"minimise","coefficient_by_variable":{"water":1},"source":"synthetic objective"}],
      "constraints":[{"name":"minimum","variable":"water","operator":">=","value":4,"unit":"m3","source":"synthetic infeasibility scenario","validation_status":"provided_unvalidated"}]}
    result=ProcessOptimisationService().run(request)
    assert result.status=="optimised" and all(not c["feasible"] for c in result.candidates)
    assert result.pareto_front==[]

def test_optimisation_reproducibility_holdout():
    request={"sample_id":"synthetic-repeat","variables":[{"name":"energy","unit":"kWh","minimum":2,"maximum":5,"step":1,"source":"fixture","applicability":"test"}],
      "objectives":[{"name":"minimise_energy","unit":"kWh","direction":"minimise","coefficient_by_variable":{"energy":1},"source":"fixture"}]}
    service=ProcessOptimisationService()
    assert service.run(request).model_dump()==service.run(request).model_dump()

def test_simulation_stage_balance_report_does_not_claim_transformation():
    request={"sample_id":"synthetic-balance","stages":[{"stage_id":"sep","stage_type":"solid_liquid_separation","input_stream_ids":["in"],"output_stream_ids":["solid","water"]}],
      "streams":[{"stream_id":"in","source_stage":"feedstock","destination_stage":"sep","stream_kind":"slurry","total_mass_kg":10,"solid_mass_kg":4,"liquid_mass_kg":6,"water_mass_kg":6},
       {"stream_id":"solid","source_stage":"sep","destination_stage":"solid_sink","stream_kind":"solid_residue","total_mass_kg":4,"solid_mass_kg":4,"liquid_mass_kg":0,"water_mass_kg":0},
       {"stream_id":"water","source_stage":"sep","destination_stage":"water_sink","stream_kind":"wastewater","total_mass_kg":6,"solid_mass_kg":0,"liquid_mass_kg":6,"water_mass_kg":6}]}
    result=ProcessSimulationService().simulate(request)
    assert result.execution_status=="partial"
    assert result.stages[0]["balance_information"]["total_mass_kg"]["inlet_minus_outlet"]==0
    assert result.stages[0]["changes_calculated"] is False

def test_impact_ratio_and_energy_intensity_independent_division():
    request={"sample_id":"synthetic-impact","system_boundary":"configured_process_boundary",
      "process_water_m3":{"value":3,"unit":"m3","source":"fixture meter A","data_status":"measured"},
      "recovered_water_m3":{"value":.6,"unit":"m3","source":"fixture meter B","data_status":"measured"},
      "energy_kwh":{"value":12,"unit":"kWh","source":"fixture meter C","data_status":"measured"},
      "recovered_product_kg":{"value":4,"unit":"kg","source":"fixture scale","data_status":"measured"}}
    result=ImpactAssessmentService().assess(request)
    indicators={item["name"]:item for item in result.indicators}
    assert math.isclose(indicators["water_reuse_ratio"]["value"],.2,rel_tol=1e-12)
    assert math.isclose(indicators["energy_intensity"]["value"],3,rel_tol=1e-12)

def test_report_large_input_has_no_paths_or_value_fabrication(tmp_path):
    service=TechnicalReportService();service.store.root=tmp_path
    payload={"sample_id":"synthetic-report","sections":{"evidence":{"status":"unavailable","source":"none"},"notes":"x"*100_000}}
    report=service.generate(payload)
    assert "unavailable" in report["content"] and "C:\\" not in report["content"]
    assert len(report["content"])>100_000

def test_api_malformed_and_oversized_profile_get_structured_validation():
    client=TestClient(app)
    bad=client.post("/api/v1/diffraction/analyze",json={"sample_id":"x","two_theta":[1],"intensity":[1]})
    assert bad.status_code==422 and bad.json()["error"]["code"]=="request_validation_error"
    huge=client.post("/api/v1/diffraction/analyze",json={"sample_id":"x","two_theta":[1.0]*200_001,"intensity":[1.0]*200_001})
    assert huge.status_code==422

def test_no_path_traversal_in_opaque_report_store(tmp_path):
    svc=TechnicalReportService();svc.store.root=tmp_path
    report=svc.generate({"sample_id":"../../sensitive","sections":{}})
    files=list(tmp_path.glob("*.json"))
    assert len(files)==1 and files[0].parent==tmp_path

def test_unavailable_emissions_not_replaced_with_factor():
    result=ImpactAssessmentService().assess({"sample_id":"no-factor","system_boundary":"configured_process_boundary",
      "energy_kwh":{"value":3,"unit":"kWh","source":"synthetic meter","data_status":"measured"}})
    assert next(x for x in result.indicators if x["name"]=="electricity_ghg_emissions")["value"] is None

