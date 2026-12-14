from __future__ import annotations
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Contract(BaseModel):
    model_config=ConfigDict(extra="forbid")

StageType=Literal["feedstock_preparation","washing","solid_liquid_separation","drying","size_reduction","classification","conversion","product_separation","product_recovery","water_recovery","waste_handling"]
StreamKind=Literal["feedstock","solid","wet_solids","process_water","recycled_water","slurry","reaction_slurry","separated_product","wastewater","solid_residue","waste","mixed"]

class MaterialStream(Contract):
    stream_id:str=Field(min_length=1)
    source_stage:str=Field(min_length=1)
    destination_stage:str=Field(min_length=1)
    stream_kind:StreamKind|None=None
    total_mass_kg:float|None=Field(default=None,ge=0,allow_inf_nan=False)
    solid_mass_kg:float|None=Field(default=None,ge=0,allow_inf_nan=False)
    liquid_mass_kg:float|None=Field(default=None,ge=0,allow_inf_nan=False)
    water_mass_kg:float|None=Field(default=None,ge=0,allow_inf_nan=False)
    composition:dict[str,Any]|None=None
    temperature_c:float|None=Field(default=None,allow_inf_nan=False)
    provenance:dict[str,Any]=Field(default_factory=dict)
    status:Literal["measured","calculated","simulated","configured"]="configured"

class ProcessStage(Contract):
    stage_id:str=Field(min_length=1)
    stage_type:StageType
    input_stream_ids:list[str]=Field(default_factory=list)
    output_stream_ids:list[str]=Field(default_factory=list)
    operating_parameters:dict[str,Any]=Field(default_factory=dict)
    model:dict[str,Any]|None=None
    assumptions:list[str]=Field(default_factory=list)

class SimulationRequest(Contract):
    sample_id:str=Field(min_length=1)
    scenario_id:str|None=None
    stages:list[ProcessStage]=Field(min_length=1,max_length=100)
    streams:list[MaterialStream]=Field(default_factory=list,max_length=1000)
    configuration_snapshot:dict[str,Any]=Field(default_factory=dict)
    provenance:dict[str,Any]=Field(default_factory=dict)

class ScenarioSetRequest(Contract):
    scenarios:list[SimulationRequest]=Field(min_length=1,max_length=50)

class SimulationResult(Contract):
    data_type:Literal["process_simulation"]="process_simulation"
    sample_id:str
    scenario_id:str
    execution_status:Literal["complete_for_configured_models","partial","invalid_configuration"]
    stages:list[dict[str,Any]]
    streams:list[MaterialStream]
    stream_totals:dict[str,Any]
    warnings:list[str]
    configuration_snapshot:dict[str,Any]
    provenance:dict[str,Any]
    model_version:str="process-simulation-0.1"

class ProcessSimulationService:
    ALLOWED_INPUTS={
        "feedstock_preparation":{"feedstock","solid"},"washing":{"feedstock","solid","slurry","process_water","recycled_water"},
        "solid_liquid_separation":{"slurry","reaction_slurry"},"drying":{"solid","wet_solids"},
        "size_reduction":{"solid","wet_solids"},"classification":{"solid","wet_solids"},
        "conversion":{"solid","wet_solids","slurry"},"product_separation":{"slurry","reaction_slurry"},
        "product_recovery":{"separated_product","wet_solids"},"water_recovery":{"wastewater","process_water"},
        "waste_handling":{"wastewater","solid_residue","waste","mixed"}}
    def simulate(self,request:SimulationRequest|dict[str,Any])->SimulationResult:
        req=request if isinstance(request,SimulationRequest) else SimulationRequest.model_validate(request)
        stage_ids=[s.stage_id for s in req.stages]; stream_ids=[s.stream_id for s in req.streams]
        errors=[]; warnings=[]
        if len(set(stage_ids))!=len(stage_ids): errors.append("stage identifiers must be unique")
        if len(set(stream_ids))!=len(stream_ids): errors.append("stream identifiers must be unique")
        stages={s.stage_id:s for s in req.stages}; streams={s.stream_id:s for s in req.streams}
        for s in req.stages:
            for sid in s.input_stream_ids:
                if sid not in streams: errors.append(f"{s.stage_id}: missing input stream {sid}")
                elif streams[sid].destination_stage!=s.stage_id: errors.append(f"{sid}: destination does not match consuming stage {s.stage_id}")
            for sid in s.output_stream_ids:
                if sid not in streams: errors.append(f"{s.stage_id}: missing output stream {sid}")
                elif streams[sid].source_stage!=s.stage_id: errors.append(f"{sid}: source does not match producing stage {s.stage_id}")
        for stream in req.streams:
            if stream.destination_stage not in stages and not stream.destination_stage.endswith("_sink"): errors.append(f"{stream.stream_id}: destination stage is not configured")
            if stream.source_stage not in stages and stream.source_stage!="feedstock": errors.append(f"{stream.stream_id}: source stage is not configured or feedstock")
            if stream.destination_stage in stages:
                destination=stages[stream.destination_stage]
                if stream.stream_id not in destination.input_stream_ids: errors.append(f"{stream.stream_id}: destination stage does not declare this input")
                if stream.stream_kind and stream.stream_kind not in self.ALLOWED_INPUTS[destination.stage_type]:
                    errors.append(f"{stream.stream_id}: {stream.stream_kind} is incompatible with {destination.stage_type}")
                if not stream.stream_kind: warnings.append(f"{stream.stream_id}: stream compatibility is unassessed because stream_kind is unavailable")
            if stream.source_stage in stages and stream.stream_id not in stages[stream.source_stage].output_stream_ids:
                errors.append(f"{stream.stream_id}: source stage does not declare this output")
        # Topological sort checks cycles without reordering the user snapshot.
        incoming={sid:0 for sid in stage_ids}; edges={sid:[] for sid in stage_ids}
        for stream in req.streams:
            if stream.source_stage in stages and stream.destination_stage in stages:
                edges[stream.source_stage].append(stream.destination_stage); incoming[stream.destination_stage]+=1
        queue=[s for s,n in incoming.items() if n==0]; visited=[]
        while queue:
            current=queue.pop(0); visited.append(current)
            for nxt in edges[current]:
                incoming[nxt]-=1
                if incoming[nxt]==0: queue.append(nxt)
        if len(visited)!=len(stage_ids): errors.append("process graph contains a cycle")
        stage_results=[]; incomplete=False
        for stage in req.stages:
            missing=[]
            if not stage.input_stream_ids: missing.append("upstream_material_streams")
            for sid in stage.input_stream_ids:
                stream=streams.get(sid)
                if stream and stream.total_mass_kg is None: missing.append(f"{sid}.total_mass_kg")
            model=stage.model or {}
            if not stage.output_stream_ids:
                missing.append("stage_output_streams")
            for sid in stage.output_stream_ids:
                stream=streams.get(sid)
                if stream and stream.total_mass_kg is None: missing.append(f"{sid}.total_mass_kg")
            status="invalid" if errors else ("incomplete" if missing else "outputs_supplied_transformation_not_modelled")
            incomplete |= status!="configured_outputs"
            balances={}
            for quantity in ("total_mass_kg","water_mass_kg","solid_mass_kg","liquid_mass_kg"):
                inputs=[streams[sid] for sid in stage.input_stream_ids if sid in streams]
                outputs=[streams[sid] for sid in stage.output_stream_ids if sid in streams]
                if len(inputs)==len(stage.input_stream_ids) and len(outputs)==len(stage.output_stream_ids) and inputs and outputs and all(getattr(x,quantity) is not None for x in inputs+outputs):
                    balances[quantity]={"inlet_sum":sum(getattr(x,quantity) for x in inputs),"outlet_sum":sum(getattr(x,quantity) for x in outputs),
                        "inlet_minus_outlet":sum(getattr(x,quantity) for x in inputs)-sum(getattr(x,quantity) for x in outputs),
                        "status":"reported_difference_no_closure_tolerance_or_stage_transformation_model"}
                else: balances[quantity]={"inlet_sum":None,"outlet_sum":None,"inlet_minus_outlet":None,"status":"unavailable_incomplete_streams"}
            stage_results.append({"stage_id":stage.stage_id,"stage_type":stage.stage_type,"status":status,
                                  "missing_inputs":missing,"changes_calculated":False,
                                  "balance_information":balances,
                                  "resource_inputs":stage.operating_parameters.get("resource_inputs",{}),
                                  "limitations":["Stage transformations are not inferred; stream values are supplied, and no validated stage model is currently registered."],
                                  "assumptions":stage.assumptions})
        totals={stream.stream_id:{name:getattr(stream,name) for name in ("total_mass_kg","solid_mass_kg","liquid_mass_kg","water_mass_kg")} for stream in req.streams}
        if any(value is None for stream in totals.values() for value in stream.values()): warnings.append("Some stream quantities are unavailable; no zero values were substituted.")
        if not errors: warnings.append("Simulation records configured/measured streams; no unconfigured conversion, separation or recovery performance is assumed.")
        scenario=req.scenario_id or "scenario-1"
        return SimulationResult(sample_id=req.sample_id,scenario_id=scenario,
            execution_status="invalid_configuration" if errors else ("partial" if incomplete else "complete_for_configured_models"),
            stages=stage_results,streams=req.streams,stream_totals=totals,warnings=errors+warnings,
            configuration_snapshot=req.configuration_snapshot,provenance=req.provenance)
