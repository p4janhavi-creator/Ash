from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from app.schemas.dataset import WaxsInspectRequest
from app.schemas.composition import CompositionAnalysisRequest, XRFIngestionRequest, XRFIngestionResponse
from app.modules.composition_intelligence.service import CompositionIntelligenceService
from app.modules.composition_intelligence.xrf_ingestion import XRFIngestionError
from app.modules.feedstock_assessment.schemas import FeedstockAssessmentRequest
from app.modules.feedstock_assessment.service import FeedstockAssessmentService
from app.services.assessment_store import AssessmentResultStore
from app.services.waxs_loader import inspect_waxs_dataset
from app.modules.pretreatment.schemas import PretreatmentRequest, PretreatmentPlanner
from app.modules.conversion_modelling.schemas import ConversionRequest, Quantity
from app.modules.conversion_modelling.service import ConversionModellingService
from app.modules.process_optimisation.schemas import OptimisationRequest
from app.modules.process_optimisation.service import ProcessOptimisationService
from app.services.assessment_store import AssessmentResultStore as JsonResultStore
from app.modules.process_simulation.schemas import SimulationRequest, ScenarioSetRequest, ProcessSimulationService
from app.modules.impact_assessment.schemas import ImpactRequest, ImpactAssessmentService
from app.modules.engineering_pipeline.unified import WorkflowRequest, UnifiedWorkflowService
from app.services.artifact_store import ArtifactStore
from app.services.reporting import TechnicalReportService, ReportRequest
from uuid import uuid4
from app.schemas.sample import SampleCreate
from app.modules.diffraction_intelligence.diffraction_intelligence_service import DiffractionIntelligenceService
from app.modules.feedstock_assessment.schemas import DiffractionProfileInput
from app.services.dashboard_activity import aggregate_dashboard_activity

router = APIRouter()
composition_service = CompositionIntelligenceService()
assessment_service = FeedstockAssessmentService(composition_service=composition_service)
assessment_store = AssessmentResultStore()
pretreatment_service = PretreatmentPlanner()
conversion_service = ConversionModellingService()
optimisation_service = ProcessOptimisationService()
optimisation_store = JsonResultStore(Path(__file__).resolve().parents[2] / "data/processed/optimisation")
simulation_service = ProcessSimulationService()
scenario_store = ArtifactStore("simulation_scenarios")
simulation_result_store = ArtifactStore("simulation_results")
impact_service = ImpactAssessmentService()
impact_store = ArtifactStore("impact_results")
workflow_service = UnifiedWorkflowService()
report_service = TechnicalReportService()
sample_store=ArtifactStore("samples")
measurement_store=ArtifactStore("measurement_history")
diffraction_service=DiffractionIntelligenceService()


def _error(code: str, message: str, status_code: int):
    return JSONResponse(status_code=status_code,
                        content={"error": {"code": code, "message": message}})


@router.get("/datasets", tags=["datasets"])
def datasets():
    return {
        "datasets": [{
            "id": "gipscycle_waxs_2026",
            "modality": "WAXS",
            "expected_measurements": 1920,
            "purpose": "Contaminant detection in recycled gypsum",
            "limitations": [
                "Not an FGD-specific feedstock dataset",
                "Not a direct alpha-hemihydrate conversion dataset",
                "WAXS patterns are not elemental composition measurements",
            ],
            "source": "https://doi.org/10.5281/zenodo.21849209",
        }]
    }


@router.post("/samples",tags=["samples"])
def create_sample(request:SampleCreate):
    if sample_store.get(request.sample_id) is not None:
        return _error("sample_already_exists",f"Sample {request.sample_id!r} already exists",409)
    record={"data_type":"sample_record",**request.model_dump(mode="json")}
    sample_store.save(request.sample_id,record)
    return record


@router.get("/samples",tags=["samples"])
def list_samples():
    return {"samples":sample_store.list_all()}


@router.get("/dashboard/summary",tags=["overview"])
def dashboard_summary():
    return aggregate_dashboard_activity(samples=sample_store.list_all(),assessments=assessment_store.list_all(),
        simulations=simulation_result_store.list_all(),optimisations=optimisation_store.list_all(),
        impacts=impact_store.list_all(),reports=report_service.store.list_all()+workflow_service.report_service.store.list_all(),measurements=measurement_store.list_all(),
        workflows=workflow_service.store.list_all())


@router.get("/samples/{sample_id}",tags=["samples"])
def get_sample(sample_id:str):
    record=sample_store.get(sample_id)
    return record if record is not None else _error("sample_not_found",f"Sample {sample_id!r} was not found",404)


@router.get("/samples/{sample_id}/measurements",tags=["samples"])
def get_sample_measurements(sample_id:str):
    return {"sample_id":sample_id,"measurements":measurement_store.list_for_sample(sample_id)}


class DiffractionAnalyzeRequest(DiffractionProfileInput):
    pass


@router.post("/diffraction/analyze",tags=["diffraction"])
def analyze_diffraction(request:DiffractionAnalyzeRequest):
    try:
        result=diffraction_service.analyze_profile({"Sample_ID":request.sample_id,"two_theta":request.two_theta,
            "intensity":request.intensity,"source_reference":request.source_reference,
            "processing_configuration_id":request.processing_configuration_id},observed_radiation=request.radiation)
        measurement_store.save(f"diffraction-{uuid4()}",{"sample_id":request.sample_id,"measurement_type":"diffraction_analysis","record":result})
        return result
    except (ValueError,TypeError) as exc:
        return _error("diffraction_analysis_error",str(exc),422)


@router.post("/waxs/inspect", tags=["analysis"])
def inspect_waxs(request: WaxsInspectRequest):
    data_dir = Path(request.data_dir).expanduser()
    metadata_file = Path(request.metadata_file).expanduser()
    if not data_dir.is_dir():
        raise HTTPException(status_code=400, detail="WAXS data directory does not exist")
    if not metadata_file.is_file():
        raise HTTPException(status_code=400, detail="Metadata workbook does not exist")
    try:
        return inspect_waxs_dataset(data_dir, metadata_file)
    except (ValueError, OSError) as exc:
        return _error("waxs_inspection_error", str(exc), 422)


@router.post("/xrf/ingest", tags=["composition"])
def ingest_xrf(request: XRFIngestionRequest):
    try:
        records = composition_service.ingest(
            request.content, file_format=request.file_format, source_name=request.source_name,
            composition_type=request.composition_type, units=request.units, sample_id=request.sample_id,
            source_uri=request.source_uri, license_name=request.license_name)
        for record in records:
            measurement_store.save(f"measurement-{uuid4()}",{"sample_id":record.sample_id,"measurement_type":"xrf_record","record":record.model_dump(mode="json")})
        return XRFIngestionResponse(records=records)
    except (XRFIngestionError, ValueError) as exc:
        return _error("xrf_ingestion_error", str(exc), 422)


@router.post("/composition/analyze", tags=["composition"])
def analyze_composition(request: CompositionAnalysisRequest):
    try:
        result=composition_service.analyse(request.xrf_record, normalize_total=request.normalize_total)
        measurement_store.save(f"analysis-{uuid4()}",{"sample_id":result.sample_id,"measurement_type":"composition_analysis","record":result.model_dump(mode="json")})
        return result
    except (ValueError, TypeError) as exc:
        return _error("composition_analysis_error", str(exc), 422)


@router.post("/feedstock/assess", tags=["feedstock assessment"])
def assess_feedstock(request: FeedstockAssessmentRequest):
    try:
        result = assessment_service.assess(request)
        assessment_store.save(result.sample_id, result)
        return result
    except (ValueError, TypeError) as exc:
        return _error("feedstock_assessment_error", str(exc), 422)


@router.get("/feedstock/assessments/{sample_id}", tags=["feedstock assessment"])
def get_feedstock_assessment(sample_id: str):
    result = assessment_store.get(sample_id)
    if result is None:
        return _error("assessment_not_found", f"No assessment stored for sample {sample_id!r}", 404)
    return result


@router.post("/pretreatment/evaluate", tags=["pretreatment"])
def evaluate_pretreatment(request: PretreatmentRequest):
    try:
        return pretreatment_service.evaluate(request)
    except (ValueError, TypeError) as exc:
        return _error("pretreatment_evaluation_error", str(exc), 422)


@router.post("/conversion/model", tags=["conversion"])
def model_conversion(request: ConversionRequest):
    try:
        return conversion_service.model(request)
    except (ValueError, TypeError) as exc:
        return _error("conversion_model_error", str(exc), 422)


class MaterialBalanceRequest(ConversionRequest):
    measured_output_mass_kg: Quantity = Quantity(unit="kg")
    total_input_mass_kg: Quantity = Quantity(unit="kg")
    total_output_mass_kg: Quantity = Quantity(unit="kg")


@router.post("/conversion/mass-balance", tags=["conversion"])
def conversion_mass_balance(request: MaterialBalanceRequest):
    try:
        return conversion_service.material_balance(request.sample_id, feed_mass_kg=request.feed_mass_kg,
            gypsum_mass_fraction=request.gypsum_mass_fraction, measured_output_mass_kg=request.measured_output_mass_kg,
            total_input_mass_kg=request.total_input_mass_kg, total_output_mass_kg=request.total_output_mass_kg,
            input_provenance=request.input_provenance)
    except (ValueError, TypeError) as exc:
        return _error("material_balance_error", str(exc), 422)


@router.post("/optimisation/run", tags=["optimisation"])
def run_optimisation(request: OptimisationRequest):
    try:
        result = optimisation_service.run(request)
        optimisation_store.save(result.sample_id, result)
        return result
    except (ValueError, TypeError) as exc:
        return _error("optimisation_error", str(exc), 422)


@router.get("/optimisation/results/{sample_id}", tags=["optimisation"])
def get_optimisation_result(sample_id: str):
    result = optimisation_store.get(sample_id)
    if result is None:
        return _error("optimisation_result_not_found", f"No optimisation stored for sample {sample_id!r}", 404)
    return result


@router.post("/simulation/run", tags=["process simulation"])
def run_simulation(request: SimulationRequest):
    try:
        scenario_id=request.scenario_id or str(uuid4())
        if simulation_result_store.get(scenario_id) is not None:
            return _error("scenario_already_exists",f"Scenario {scenario_id!r} already exists; saved scenarios are immutable",409)
        result=simulation_service.simulate(request.model_copy(update={"scenario_id":scenario_id}))
        simulation_result_store.save(result.scenario_id,result)
        return result
    except (ValueError,TypeError) as exc:
        return _error("simulation_error",str(exc),422)


@router.post("/simulation/scenarios", tags=["process simulation"])
def create_simulation_scenarios(request: ScenarioSetRequest):
    requested_ids=[item.scenario_id for item in request.scenarios if item.scenario_id]
    if len(requested_ids)!=len(set(requested_ids)):
        return _error("duplicate_scenario_id","Scenario identifiers in one request must be unique",422)
    for scenario_id in requested_ids:
        if scenario_store.get(scenario_id) is not None:
            return _error("scenario_already_exists",f"Scenario {scenario_id!r} already exists; saved scenarios are immutable",409)
    results=[]
    try:
        for scenario in request.scenarios:
            sid=scenario.scenario_id or str(uuid4())
            immutable=scenario.model_copy(update={"scenario_id":sid})
            result=simulation_service.simulate(immutable)
            record={"scenario_id":sid,"sample_id":result.sample_id,"input_snapshot":immutable.model_dump(mode="json"),"result":result.model_dump(mode="json")}
            scenario_store.save(sid,record); simulation_result_store.save(sid,result); results.append(record)
        return {"data_type":"simulation_scenarios","scenarios":results}
    except (ValueError,TypeError) as exc:
        return _error("scenario_simulation_error",str(exc),422)


@router.get("/simulation/scenarios/{scenario_id}", tags=["process simulation"])
def get_simulation_scenario(scenario_id:str):
    result=scenario_store.get(scenario_id)
    return result if result is not None else _error("scenario_not_found",f"Scenario {scenario_id!r} was not found",404)


@router.get("/simulation/results/{sample_id}", tags=["process simulation"])
def get_simulation_results(sample_id:str):
    rows=simulation_result_store.list_for_sample(sample_id)
    return {"sample_id":sample_id,"results":rows}


@router.post("/impact/assess", tags=["impact assessment"])
def assess_impact(request:ImpactRequest):
    try:
        result=impact_service.assess(request); impact_store.save(str(uuid4()),result); return result
    except (ValueError,TypeError) as exc:
        return _error("impact_assessment_error",str(exc),422)


@router.get("/impact/results/{sample_id}", tags=["impact assessment"])
def get_impact_results(sample_id:str):
    return {"sample_id":sample_id,"results":impact_store.list_for_sample(sample_id)}


@router.post("/workflow/run", tags=["unified workflow"])
def run_workflow(request:WorkflowRequest):
    try:
        return workflow_service.run(request)
    except (ValueError,TypeError) as exc:
        return _error("workflow_error",str(exc),422)


@router.get("/workflow/{workflow_id}", tags=["unified workflow"])
def get_workflow(workflow_id:str):
    result=workflow_service.store.get(workflow_id)
    return result if result is not None else _error("workflow_not_found",f"Workflow {workflow_id!r} was not found",404)


@router.post("/reports/generate", tags=["reports"])
def generate_technical_report(payload:ReportRequest):
    try: return report_service.generate(payload)
    except (ValueError,TypeError) as exc: return _error("report_generation_error",str(exc),422)


@router.get("/reports/{report_id}", tags=["reports"])
def get_technical_report(report_id:str):
    result=report_service.store.get(report_id) or workflow_service.report_service.store.get(report_id)
    return result if result is not None else _error("report_not_found",f"Report {report_id!r} was not found",404)
