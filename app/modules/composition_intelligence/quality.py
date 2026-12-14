"""Transparent analytical coverage and composition quality diagnostics."""

from __future__ import annotations

from typing import Any

from app.modules.composition_intelligence.analytes import OXIDES, ELEMENTS, analyte_kind, canonical_analyte
from app.modules.composition_intelligence.schemas import XRFRecord


MAJOR_OXIDES = ("CaO", "SO3", "SiO2", "Al2O3", "Fe2O3", "MgO")
MAJOR_ELEMENTS = ("Ca", "S", "Si", "Al", "Fe", "Mg")


def composition_quality_report(record: XRFRecord, normalisation: dict[str, Any]) -> dict[str, Any]:
    measured = normalisation["measured_values"]
    converted = normalisation["converted_values"]
    expected = MAJOR_OXIDES if record.composition_type == "oxide" else MAJOR_ELEMENTS if record.composition_type == "elemental" else ()
    present = {canonical_analyte(item["analyte"]) for item in measured if item["value"] is not None}
    invalid = list(normalisation["invalid_measurements"])
    missing = list(normalisation["missing_analytes"])
    unknown = list(normalisation["unknown_analytes"])
    valid_numeric_count = sum(row["value_wt_percent"] is not None for row in converted)
    original_units = sorted({str(row["unit"]) for row in measured})
    canonical_units = sorted({row["canonical_unit"] for row in converted})
    analyte_kinds = {analyte_kind(row["canonical_analyte"]) for row in converted}
    declared_mismatch = ((record.composition_type == "oxide" and "elemental" in analyte_kinds)
                         or (record.composition_type == "elemental" and "oxide" in analyte_kinds))
    warnings = ["A total close to 100% is not proof of chemical accuracy or reference-material validation."]
    if missing:
        warnings.append("Missing analytes remain unavailable; they were not replaced with zero.")
    if unknown:
        warnings.append("Unknown analytes were retained and flagged; their chemical interpretation is not configured.")
    if len(analyte_kinds & {"elemental", "oxide"}) > 1 or record.composition_type == "mixed":
        warnings.append("Elemental and oxide values may overlap chemically; total composition closure is not interpretable.")
    if declared_mismatch:
        warnings.append("Declared composition_type does not match one or more analyte types.")
    if invalid:
        warnings.append("One or more measurements have invalid values or units and were excluded from converted totals.")
    total = normalisation["total_wt_percent_available"]
    if len(analyte_kinds & {"elemental", "oxide"}) > 1 or record.composition_type == "mixed" or declared_mismatch:
        total_status = "not_interpretable_mixed_basis"
    elif missing or invalid or unknown:
        total_status = "partial_or_invalid_total"
    elif total > 100.0:
        total_status = "inconsistent_exceeds_100_wt_percent"
        warnings.append("Converted sum exceeds 100 wt%; review analyte duplication, units and reporting basis.")
    elif total < 100.0:
        total_status = "open_or_incomplete_total"
    else:
        total_status = "sum_equals_100_not_chemically_verified"
    return {
        "measurement_count": len(measured),
        "valid_numeric_measurement_count": valid_numeric_count,
        "measurement_completeness_fraction": valid_numeric_count / len(measured) if measured else 0.0,
        "expected_major_analytes": list(expected),
        "present_major_analytes": sorted(present & set(expected)),
        "missing_major_analytes": sorted(set(expected) - present),
        "analytical_coverage_fraction": len(present & set(expected)) / len(expected) if expected else None,
        "missing_analytes": missing,
        "unknown_analytes": unknown,
        "invalid_measurements": invalid,
        "original_units": original_units,
        "canonical_units": canonical_units,
        "units_harmonised": all(row["value_wt_percent"] is not None or row["conversion_status"] == "missing_value" for row in converted),
        "total_wt_percent_available": total,
        "total_status": total_status,
        "warnings": warnings,
        "chemical_verification_status": "not_verified_by_total_check",
    }
