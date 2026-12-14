from __future__ import annotations
from uuid import uuid4
from typing import Any
from app.services.artifact_store import ArtifactStore
from pydantic import BaseModel,ConfigDict,Field

class ReportRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    sample_id:str=Field(min_length=1)
    title:str="Engineering assessment"
    sections:dict[str,Any]=Field(default_factory=dict)
    provenance:dict[str,Any]=Field(default_factory=dict)

class TechnicalReportService:
    def __init__(self): self.store=ArtifactStore("technical_reports")
    def generate(self, payload:ReportRequest|dict[str,Any])->dict[str,Any]:
        payload=payload.model_dump(mode="json") if isinstance(payload,ReportRequest) else ReportRequest.model_validate(payload).model_dump(mode="json")
        rid=str(uuid4()); sample=payload["sample_id"]
        lines=[f"# {payload['title']}", "",f"- Report ID: `{rid}`",f"- Sample ID: `{sample}`","",
               "## Evidence and results", ""]
        for section,value in payload["sections"].items():
            lines.extend([f"### {section.replace('_',' ').title()}","", "```json", __import__("json").dumps(value,indent=2,ensure_ascii=False),"```",""])
        lines += ["## Interpretation limits","","This report preserves supplied result classifications and provenance. Unavailable fields are not treated as zero. Simulated and theoretical values are not measured industrial outcomes. This is not a certified life-cycle assessment."]
        report={"data_type":"technical_report","report_id":rid,"sample_id":sample,"format":"markdown","content":"\n".join(lines),"provenance":payload["provenance"],"source_payload":payload}
        self.store.save(rid,report); return report
