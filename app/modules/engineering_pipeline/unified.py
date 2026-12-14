from __future__ import annotations
from datetime import datetime,timezone
from uuid import uuid4
from typing import Any
from pydantic import BaseModel,ConfigDict,Field
from app.modules.engineering_pipeline.service import EngineeringPipelineService
from app.modules.process_simulation.schemas import SimulationRequest,ProcessSimulationService
from app.modules.impact_assessment.schemas import ImpactRequest,ImpactAssessmentService
from app.services.artifact_store import ArtifactStore
from app.services.reporting import TechnicalReportService

class WorkflowRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    sample_id:str
    configuration_snapshot:dict[str,Any]=Field(default_factory=dict)
    input_provenance:dict[str,Any]=Field(default_factory=dict)
    feedstock:dict[str,Any]|None=None
    pretreatment:dict[str,Any]|None=None
    conversion:dict[str,Any]|None=None
    optimisation:dict[str,Any]|None=None
    simulation:SimulationRequest|None=None
    impact:ImpactRequest|None=None

class UnifiedWorkflowService:
    def __init__(self):
        self.engineering=EngineeringPipelineService(); self.simulator=ProcessSimulationService(); self.impact_service=ImpactAssessmentService()
        self.store=ArtifactStore("workflows")
        self.report_service=TechnicalReportService()
    def run(self,request:WorkflowRequest|dict[str,Any])->dict[str,Any]:
        req=request if isinstance(request,WorkflowRequest) else WorkflowRequest.model_validate(request)
        wid=str(uuid4()); start=datetime.now(timezone.utc).isoformat(); stages=[]; outputs={}
        base=self.engineering.run(sample_id=req.sample_id,feedstock=req.feedstock,pretreatment=req.pretreatment,
                                  conversion=req.conversion,optimisation=req.optimisation)
        outputs.update(base)
        for key in ("feedstock_assessment","pretreatment","conversion","material_balance","energy_balance","optimisation"):
            status="completed" if outputs.get(key) is not None else "skipped_missing_optional_input"
            stages.append({"stage":key,"status":status})
        if req.simulation:
            if req.simulation.sample_id!=req.sample_id: raise ValueError("simulation sample_id mismatch")
            sim=self.simulator.simulate(req.simulation)
            outputs["simulation"]=sim.model_dump(mode="json"); stages.append({"stage":"simulation","status":sim.execution_status})
        else:
            outputs["simulation"]=None; stages.append({"stage":"simulation","status":"skipped_missing_optional_input"})
        if req.impact:
            if req.impact.sample_id!=req.sample_id: raise ValueError("impact sample_id mismatch")
            impact=self.impact_service.assess(req.impact)
            outputs["impact_assessment"]=impact.model_dump(mode="json"); stages.append({"stage":"impact_assessment","status":impact.status})
        else:
            outputs["impact_assessment"]=None; stages.append({"stage":"impact_assessment","status":"skipped_missing_optional_input"})
        status="partial" if any(s["status"].startswith("skipped") or s["status"]=="partial" for s in stages) else "complete"
        result={"data_type":"unified_workflow","workflow_id":wid,"sample_id":req.sample_id,"execution_status":status,
            "started_at":start,"completed_at":datetime.now(timezone.utc).isoformat(),"configuration_snapshot":req.configuration_snapshot,
            "module_versions":{"engineering_pipeline":"0.1","process_simulation":"0.1","impact_assessment":"0.1"},
            "input_provenance":req.input_provenance,"stages":stages,"results":outputs,
            "warnings":["Optional inputs may be absent; unavailable values are not treated as zero."]}
        stages.insert(0,{"stage":"data_ingestion","status":"provenance_supplied" if req.input_provenance else "skipped_missing_optional_input"})
        stages.insert(1,{"stage":"diffraction_and_composition","status":"feedstock_payload_supplied" if req.feedstock else "skipped_missing_optional_input"})
        report=self.report_service.generate({"sample_id":req.sample_id,"title":"Integrated Engineering Workflow",
            "sections":outputs,"provenance":req.input_provenance})
        outputs["technical_report"]={"report_id":report["report_id"],"format":"markdown"}
        stages.append({"stage":"technical_report","status":"completed"})
        result["results"]=outputs; result["stages"]=stages
        result["execution_status"]="partial" if any(s["status"].startswith("skipped") or s["status"]=="partial" for s in stages) else status
        self.store.save(wid,result); return result
