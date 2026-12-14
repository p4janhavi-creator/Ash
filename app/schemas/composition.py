"""API request/response contracts for XRF composition endpoints."""

from typing import Literal
from pydantic import BaseModel, Field

from app.modules.composition_intelligence.schemas import CompositionType, XRFRecord


class XRFIngestionRequest(BaseModel):
    file_format: Literal["csv", "json"]
    content: str = Field(min_length=1, max_length=5_000_000)
    source_name: str = Field(min_length=1)
    source_uri: str | None = None
    license_name: str | None = None
    composition_type: CompositionType | None = None
    sample_id: str | None = None
    units: dict[str, str] | None = None


class XRFIngestionResponse(BaseModel):
    data_type: str = "xrf_ingestion_result"
    records: list[XRFRecord]


class CompositionAnalysisRequest(BaseModel):
    xrf_record: XRFRecord
    normalize_total: bool = False
