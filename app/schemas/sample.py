from __future__ import annotations
from typing import Any,Literal
from pydantic import BaseModel,ConfigDict,Field
class SampleCreate(BaseModel):
    model_config=ConfigDict(extra="forbid")
    sample_id:str=Field(min_length=1,max_length=120)
    material_category:str|None=None
    batch_id:str|None=None
    supplier:str|None=None
    record_classification:Literal["real","synthetic","demo"]="real"
    metadata:dict[str,Any]=Field(default_factory=dict)
    source_provenance:dict[str,Any]=Field(default_factory=dict)
