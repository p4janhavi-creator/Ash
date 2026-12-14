"""Classify persisted activity without mutating historical artifacts."""
from __future__ import annotations
import re
from collections import Counter
from typing import Any,Iterable

ACTIVITY_TYPES=("feedstock_assessment","diffraction","composition","simulation","optimisation","impact_assessment","technical_report","workflow")
SYNTHETIC_MARKER=re.compile(r"(^|[^a-z])(synthetic|demo|fixture)([^a-z]|$)",re.IGNORECASE)

def _marked_synthetic(value:Any,key:str="",depth:int=0)->bool:
    if depth>7:return False
    if isinstance(value,dict):
        for k,v in value.items():
            normalized=str(k).casefold()
            if normalized in {"synthetic","is_synthetic","demo","is_demo","fixture"} and v is True:return True
            if normalized in {"synthetic","demo","fixture","synthetic_data","demo_data","test_fixture"} and v not in (None,False,"",[],{}):return True
            if _marked_synthetic(v,str(k),depth+1):return True
    elif isinstance(value,(list,tuple)):
        return any(_marked_synthetic(item,key,depth+1) for item in value)
    elif isinstance(value,str) and (key.casefold() in {"sample_id","material_category","source_name","source_reference","source","label","notes","classification","record_classification","dataset_id"}):
        return bool(SYNTHETIC_MARKER.search(value))
    return False

def sample_classification(sample:dict[str,Any])->str:
    explicit=sample.get("record_classification")
    if explicit in {"synthetic","demo"}:return "synthetic_demo"
    if explicit=="real":return "registered_real"
    return "synthetic_demo" if _marked_synthetic(sample) else "registered_real"

def classify_artifact(record:dict[str,Any],registered_samples:dict[str,dict[str,Any]])->str:
    sample_id=record.get("sample_id")
    if not isinstance(sample_id,str) or not sample_id:
        # Ingestion records can wrap the XRF payload; try the record identity.
        nested=record.get("record")
        sample_id=nested.get("sample_id") if isinstance(nested,dict) else None
    if _marked_synthetic(record):return "synthetic_demo"
    if isinstance(sample_id,str) and sample_id in registered_samples:
        return sample_classification(registered_samples[sample_id])
    return "orphaned"

def _activity_row(activity_type:str,record:dict[str,Any])->dict[str,Any]:
    result={"activity_type":activity_type,"sample_id":record.get("sample_id"),"status":record.get("execution_status") or record.get("status") or record.get("classification") or "recorded"}
    timestamp=record.get("completed_at") or record.get("assessment_timestamp") or record.get("created_at")
    if timestamp:result["timestamp"]=timestamp
    identifier=record.get("workflow_id") or record.get("scenario_id") or record.get("report_id") or record.get("sample_id")
    if identifier:result["activity_id"]=identifier
    return result

def aggregate_dashboard_activity(*,samples:Iterable[dict[str,Any]],assessments:Iterable[dict[str,Any]],
    measurements:Iterable[dict[str,Any]],simulations:Iterable[dict[str,Any]],optimisations:Iterable[dict[str,Any]],
    impacts:Iterable[dict[str,Any]],reports:Iterable[dict[str,Any]],workflows:Iterable[dict[str,Any]])->dict[str,Any]:
    sample_rows=list(samples); registered={row["sample_id"]:row for row in sample_rows if isinstance(row.get("sample_id"),str)}
    real_samples=[row for row in registered.values() if sample_classification(row)=="registered_real"]
    synthetic_samples=[row for row in registered.values() if sample_classification(row)=="synthetic_demo"]
    sources={
      "feedstock_assessment":[("feedstock_assessment",x) for x in assessments],
      "diffraction":[("diffraction",x) for x in measurements if x.get("measurement_type")=="diffraction_analysis"],
      "composition":[("composition",x) for x in measurements if x.get("measurement_type")=="composition_analysis"],
      "simulation":[("simulation",x) for x in simulations],
      "optimisation":[("optimisation",x) for x in optimisations],
      "impact_assessment":[("impact_assessment",x) for x in impacts],
      "technical_report":[("technical_report",x) for x in reports],
      "workflow":[("workflow",x) for x in workflows],
    }
    counts={kind:Counter() for kind in ("registered_real","synthetic_demo","orphaned")}
    activity={kind:[] for kind in counts}
    assessment_real=[]
    for category,entries in sources.items():
        for kind,record in entries:
            ownership=classify_artifact(record,registered)
            counts[ownership][category]+=1
            activity[ownership].append(_activity_row(kind,record))
            if category=="feedstock_assessment" and ownership=="registered_real":assessment_real.append(record)
    sort_key=lambda row:row.get("timestamp","")
    for rows in activity.values():rows.sort(key=sort_key,reverse=True)
    def counters(group):return {"samples":len(real_samples) if group=="registered_real" else len(synthetic_samples) if group=="synthetic_demo" else 0,
      "feedstock_assessments":counts[group]["feedstock_assessment"],
      "incomplete_assessments":sum(1 for x in assessment_real if x.get("classification")=="Insufficient evidence") if group=="registered_real" else 0,
      "diffraction_results":counts[group]["diffraction"],"composition_results":counts[group]["composition"],
      "simulation_runs":counts[group]["simulation"],"optimisation_runs":counts[group]["optimisation"],
      "impact_assessments":counts[group]["impact_assessment"],"technical_reports":counts[group]["technical_report"],"workflows":counts[group]["workflow"]}
    orphan_count=sum(counts["orphaned"].values())
    return {"total_samples":len(real_samples),"completed_assessments":counts["registered_real"]["feedstock_assessment"],
      "incomplete_assessments":counters("registered_real")["incomplete_assessments"],
      "available_diffraction_results":counts["registered_real"]["diffraction"],"available_composition_results":counts["registered_real"]["composition"],
      "simulation_runs":counts["registered_real"]["simulation"],"optimisation_runs":counts["registered_real"]["optimisation"],
      "impact_assessments":counts["registered_real"]["impact_assessment"],"technical_reports":counts["registered_real"]["technical_report"],
      "recent_samples":[row for row in sample_rows if sample_classification(row)=="registered_real"][-8:],
      "recent_activity":activity["registered_real"][:10],
      "synthetic_demo":{"counters":counters("synthetic_demo"),"recent_activity":activity["synthetic_demo"][:10]},
      "orphaned":{"counters":counters("orphaned"),"artifact_count":orphan_count,"recent_activity":activity["orphaned"][:10]},
      "limitations":["Legacy artifacts without an explicit sample registration or synthetic/demo marker are retained and counted as orphaned."] if orphan_count else []}
