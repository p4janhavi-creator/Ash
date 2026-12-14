"""CSV/JSON XRF input parsing with retained missingness and provenance."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from collections import defaultdict
from typing import Any, Mapping

from pydantic import ValidationError

from app.modules.composition_intelligence.analytes import canonical_analyte
from app.modules.composition_intelligence.schemas import (
    AnalyteMeasurement,
    CompositionProvenance,
    CompositionType,
    XRFInstrumentMetadata,
    XRFRecord,
)


class XRFIngestionError(ValueError):
    """Input was not interpretable as a traceable XRF record."""


MISSING_TOKENS = {"", "na", "n/a", "null", "none", "nan", "<missing>"}
META_COLUMNS = {"sample_id", "sample id", "composition_type", "instrument", "instrument_model",
                "measurement_date", "method", "atmosphere", "preparation", "source_name",
                "source_uri", "license_name", "licence_name"}


def _as_value(raw: Any, *, location: str) -> float | None:
    if raw is None or (isinstance(raw, str) and raw.strip().casefold() in MISSING_TOKENS):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise XRFIngestionError(f"invalid numeric concentration at {location}: {raw!r}") from exc
    if not math.isfinite(value):
        raise XRFIngestionError(f"non-finite concentration at {location}: {raw!r}")
    return value


def _provenance(source_name: str, content: str, ingestion_format: str,
                *, source_uri: str | None = None, license_name: str | None = None) -> CompositionProvenance:
    if not source_name.strip():
        raise XRFIngestionError("source_name is required")
    return CompositionProvenance(source_name=source_name, source_uri=source_uri,
                                 source_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
                                 ingestion_format=ingestion_format, license_name=license_name)


def _measurement(analyte: str, raw: Any, unit: str, location: str) -> AnalyteMeasurement:
    if not unit or not str(unit).strip():
        raise XRFIngestionError(f"measurement unit is missing for analyte {analyte!r} at {location}")
    value = _as_value(raw, location=location)
    return AnalyteMeasurement(analyte=analyte,
                              value=value,
                              unit=str(unit).strip(),
                              missing_reason="source field is blank or marked missing" if value is None else None,
                              reported_as=str(analyte))


def ingest_xrf_csv(content: str, *, source_name: str, composition_type: CompositionType | None = None,
                   units: Mapping[str, str] | None = None, sample_id: str | None = None,
                   source_uri: str | None = None, license_name: str | None = None) -> list[XRFRecord]:
    """Parse long (`sample_id,analyte,value,unit`) or wide CSV.

    Wide files require a unit mapping for each analyte. Empty cells are kept
    as ``None``; non-numeric non-missing tokens produce an error.
    """
    try:
        reader = csv.DictReader(io.StringIO(content))
        if not reader.fieldnames:
            raise XRFIngestionError("CSV header is missing")
        fields = [field.strip() for field in reader.fieldnames]
        normalized = {field.casefold(): field for field in fields}
        rows = list(reader)
    except csv.Error as exc:
        raise XRFIngestionError(f"invalid CSV: {exc}") from exc
    if not rows:
        raise XRFIngestionError("CSV contains no measurement rows")
    prov = _provenance(source_name, content, "csv", source_uri=source_uri, license_name=license_name)
    long_form = "analyte" in normalized and "value" in normalized
    groups: dict[str, dict[str, Any]] = defaultdict(lambda: {"measurements": [], "metadata": {}})
    if long_form:
        for row_number, raw_row in enumerate(rows, start=2):
            row = {str(k).strip().casefold(): v for k, v in raw_row.items() if k is not None}
            sid = str(row.get("sample_id") or sample_id or "").strip()
            if not sid:
                raise XRFIngestionError(f"sample_id is missing at CSV row {row_number}")
            analyte = str(row.get("analyte") or "").strip()
            if not analyte:
                raise XRFIngestionError(f"analyte is missing at CSV row {row_number}")
            unit = row.get("unit") or (units or {}).get(canonical_analyte(analyte)) or (units or {}).get(analyte)
            value = row.get("value")
            groups[sid]["measurements"].append(_measurement(analyte, value, str(unit or ""), f"CSV row {row_number}"))
            group_type = row.get("composition_type") or composition_type
            if group_type:
                existing = groups[sid].get("composition_type")
                if existing and existing != group_type:
                    raise XRFIngestionError(f"composition type varies within sample {sid!r}")
                groups[sid]["composition_type"] = group_type
            for name in ("instrument", "instrument_model", "measurement_date", "method", "atmosphere", "preparation"):
                if row.get(name):
                    groups[sid]["metadata"][name] = row[name]
    else:
        sample_col = normalized.get("sample_id") or normalized.get("sample id")
        for row_number, raw_row in enumerate(rows, start=2):
            row = {str(k).strip(): v for k, v in raw_row.items() if k is not None}
            sid = str((row.get(sample_col) if sample_col else None) or sample_id or "").strip()
            if not sid:
                raise XRFIngestionError(f"sample_id is missing at CSV row {row_number}")
            ctype = row.get(normalized.get("composition_type", "")) or composition_type
            if not ctype:
                raise XRFIngestionError("composition_type is required for wide CSV")
            groups[sid]["composition_type"] = ctype
            for name, raw_value in row.items():
                if name == sample_col or name.casefold() in META_COLUMNS:
                    if name.casefold() in {"instrument", "instrument_model", "measurement_date", "method", "atmosphere", "preparation"} and raw_value:
                        groups[sid]["metadata"][name.casefold()] = raw_value
                    continue
                unit = (units or {}).get(canonical_analyte(name), (units or {}).get(name))
                if unit is None:
                    raise XRFIngestionError(f"unit mapping is required for wide CSV analyte {name!r}")
                groups[sid]["measurements"].append(_measurement(name, raw_value, unit, f"CSV row {row_number}"))
    records = []
    for sid, group in groups.items():
        ctype = group.get("composition_type") or composition_type
        if ctype not in {"elemental", "oxide", "mixed"}:
            raise XRFIngestionError(f"composition_type missing or invalid for sample {sid!r}")
        try:
            records.append(XRFRecord(sample_id=sid, composition_type=ctype,
                                     measurements=group["measurements"], provenance=prov,
                                     instrument_metadata=XRFInstrumentMetadata(**group["metadata"])))
        except ValidationError as exc:
            raise XRFIngestionError(f"invalid XRF record for sample {sid!r}: {exc}") from exc
    return records


def ingest_xrf_json(content: str, *, source_name: str, source_uri: str | None = None,
                    license_name: str | None = None) -> list[XRFRecord]:
    """Parse one or more canonical XRF records from JSON text."""
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise XRFIngestionError(f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    entries = payload if isinstance(payload, list) else [payload]
    if not entries:
        raise XRFIngestionError("JSON contains no XRF records")
    prov = _provenance(source_name, content, "json", source_uri=source_uri, license_name=license_name)
    records = []
    for index, item in enumerate(entries):
        if not isinstance(item, dict):
            raise XRFIngestionError(f"JSON record {index} must be an object")
        record = dict(item)
        record["provenance"] = record.get("provenance") or prov.model_dump(mode="python")
        try:
            records.append(XRFRecord.model_validate(record))
        except ValidationError as exc:
            raise XRFIngestionError(f"invalid XRF JSON record {index}: {exc}") from exc
    return records
