"""Composition analysis facade joining ingestion, units, indicators and quality."""

from __future__ import annotations

from typing import Any

from app.modules.composition_intelligence.indicators import derive_composition_indicators
from app.modules.composition_intelligence.normalisation import normalise_composition
from app.modules.composition_intelligence.quality import composition_quality_report
from app.modules.composition_intelligence.schemas import CompositionAnalysisResult, XRFRecord
from app.modules.composition_intelligence.xrf_ingestion import ingest_xrf_csv, ingest_xrf_json


class CompositionIntelligenceService:
    def ingest(self, content: str, *, file_format: str, source_name: str,
              composition_type: str | None = None, units: dict[str, str] | None = None,
              sample_id: str | None = None, source_uri: str | None = None,
              license_name: str | None = None) -> list[XRFRecord]:
        if file_format.casefold() == "csv":
            return ingest_xrf_csv(content, source_name=source_name, composition_type=composition_type,
                                   units=units, sample_id=sample_id, source_uri=source_uri,
                                   license_name=license_name)
        if file_format.casefold() == "json":
            return ingest_xrf_json(content, source_name=source_name, source_uri=source_uri,
                                   license_name=license_name)
        raise ValueError("file_format must be 'csv' or 'json'")

    def analyse(self, record: XRFRecord | dict[str, Any], *, normalize_total: bool = False) -> CompositionAnalysisResult:
        item = record if isinstance(record, XRFRecord) else XRFRecord.model_validate(record)
        normalized = normalise_composition(item, normalize_total=normalize_total)
        indicators = derive_composition_indicators(normalized["converted_values"])
        quality = composition_quality_report(item, normalized)
        warnings = list(quality["warnings"])
        if any(value.get("value_type") == "calculated_stoichiometric_oxide_equivalent"
               for value in indicators["major_oxide_indicators"].values()):
            warnings.append("Some oxide indicators are stoichiometric equivalents calculated from elements, not measured oxide concentrations.")
        if any(value.get("value") is None for value in indicators["major_oxide_indicators"].values()):
            warnings.append("One or more major oxide indicators are unavailable from the supplied XRF measurements.")
        transformations = list(normalized["transformation_history"])
        transformations.extend({"operation": "stoichiometric_oxide_equivalent_calculation",
                                "source_element": value["source_analyte"], "target_oxide": oxide,
                                "method": value["method"], "assumption": value.get("assumption")}
                               for oxide, value in indicators["major_oxide_indicators"].items()
                               if value.get("value_type") == "calculated_stoichiometric_oxide_equivalent")
        return CompositionAnalysisResult(
            sample_id=item.sample_id, composition_type=item.composition_type,
            measured_values=normalized["measured_values"], converted_values=normalized["converted_values"],
            normalised_values=normalized["normalised_values"], transformation_history=transformations,
            derived_indicators=indicators,
            quality_report=quality, instrument_metadata=item.instrument_metadata,
            provenance=item.provenance, warnings=warnings)

