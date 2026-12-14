"""Explicit concentration-unit conversions and opt-in total normalisation."""

from __future__ import annotations

import math
import re
from typing import Any

from app.modules.composition_intelligence.analytes import analyte_kind, canonical_analyte
from app.modules.composition_intelligence.schemas import AnalyteMeasurement, XRFRecord


class UnitConversionError(ValueError):
    pass


def normalise_unit(unit: str) -> str:
    key = re.sub(r"[\s_]+", "", unit.strip().casefold())
    aliases = {
        "wt%": "wt_percent", "weight%": "wt_percent", "mass%": "wt_percent",
        "masspercent": "wt_percent", "weightpercent": "wt_percent", "%": "wt_percent",
        "wtpercent": "wt_percent", "ppm": "ppm", "mg/kg": "mg_per_kg",
        "mgkg-1": "mg_per_kg", "mgkg−1": "mg_per_kg", "g/kg": "g_per_kg",
        "gkg-1": "g_per_kg", "fraction": "mass_fraction", "massfraction": "mass_fraction",
        "1": "mass_fraction",
    }
    if key not in aliases:
        raise UnitConversionError(f"unsupported concentration unit {unit!r}")
    return aliases[key]


def to_wt_percent(value: float, unit: str) -> tuple[float, str]:
    """Convert mass concentration to wt%; no volume or molar conversions guessed."""
    if not math.isfinite(value):
        raise UnitConversionError("concentration must be finite")
    canonical = normalise_unit(unit)
    factors = {"wt_percent": 1.0, "ppm": 1e-4, "mg_per_kg": 1e-4,
               "g_per_kg": 0.1, "mass_fraction": 100.0}
    return value * factors[canonical], canonical


ELEMENT_TO_OXIDE = {
    "Ca": ("CaO", 40.078, 56.077),
    "S": ("SO3", 32.06, 80.06),
    "Si": ("SiO2", 28.085, 60.083),
    "Al": ("Al2O3", 2 * 26.9815385, 101.961276),
    "Fe": ("Fe2O3", 2 * 55.845, 159.6882),
    "Mg": ("MgO", 24.305, 40.3044),
}


def elemental_to_oxide_equivalent(analyte: str, value_wt_percent: float) -> dict[str, Any]:
    """Calculate stoichiometric oxide-equivalent mass; this is not a measured oxide."""
    element = canonical_analyte(analyte)
    if element not in ELEMENT_TO_OXIDE:
        raise UnitConversionError(f"no configured stoichiometric oxide conversion for {analyte!r}")
    oxide, element_molar_mass, oxide_molar_mass = ELEMENT_TO_OXIDE[element]
    return {"source_element": element, "oxide": oxide,
            "value_wt_percent_oxide_equivalent": value_wt_percent * oxide_molar_mass / element_molar_mass,
            "method": "stoichiometric molar-mass conversion assuming all element is represented by the named oxide",
            "value_type": "calculated_oxide_equivalent", "assumption": "oxygen mass is supplied by oxidation; not directly measured by XRF"}


def normalise_composition(record: XRFRecord, *, normalize_total: bool = False) -> dict[str, Any]:
    """Preserve measured values and return converted values plus opt-in closure.

    Total closure is refused for missing/invalid/negative values, unknown
    analytes, or mixed elemental/oxide composition. Missing values remain null.
    """
    measured = []
    converted = []
    invalid = []
    missing = []
    unknown = []
    kinds = set()
    valid_sum = 0.0
    transformation_history = []
    for item in record.measurements:
        analyte = canonical_analyte(item.analyte)
        kind = analyte_kind(analyte)
        if kind == "unknown":
            unknown.append(analyte)
        elif kind in {"elemental", "oxide"}:
            kinds.add(kind)
        original = item.model_dump(mode="python")
        original["canonical_analyte"] = analyte
        measured.append(original)
        if item.value is None:
            missing.append(analyte)
            converted.append({"canonical_analyte": analyte, "value_wt_percent": None,
                              "original_unit": item.unit, "canonical_unit": "wt_percent",
                              "conversion_status": "missing_value", "missing_reason": item.missing_reason})
            continue
        if item.value < 0:
            invalid.append({"analyte": analyte, "reason": "negative concentration", "value": item.value})
            converted.append({"canonical_analyte": analyte, "value_wt_percent": None,
                              "original_unit": item.unit, "canonical_unit": "wt_percent",
                              "conversion_status": "invalid_negative_value"})
            continue
        try:
            value, unit = to_wt_percent(item.value, item.unit)
        except UnitConversionError as exc:
            invalid.append({"analyte": analyte, "reason": str(exc), "value": item.value, "unit": item.unit})
            converted.append({"canonical_analyte": analyte, "value_wt_percent": None,
                              "original_unit": item.unit, "canonical_unit": "wt_percent",
                              "conversion_status": "invalid_unit"})
            continue
        valid_sum += value
        converted.append({"canonical_analyte": analyte, "value_wt_percent": value,
                          "original_value": item.value, "original_unit": item.unit,
                          "canonical_unit": "wt_percent", "unit_conversion": unit,
                          "conversion_status": "converted" if unit != "wt_percent" else "unit_already_canonical",
                          "value_type": "converted_measurement"})
        transformation_history.append({"operation": "unit_conversion" if unit != "wt_percent" else "unit_already_canonical",
                                       "analyte": analyte, "original_value": item.value,
                                       "original_unit": item.unit, "converted_value_wt_percent": value,
                                       "method": f"mass concentration conversion using {unit} to wt_percent"})
    normalization_blockers = list(missing)
    normalization_blockers.extend(item["analyte"] for item in invalid)
    normalization_blockers.extend(unknown)
    if len(kinds) > 1 or record.composition_type == "mixed":
        normalization_blockers.append("mixed_elemental_and_oxide_basis")
    if ((record.composition_type == "oxide" and "elemental" in kinds)
            or (record.composition_type == "elemental" and "oxide" in kinds)):
        normalization_blockers.append("declared_composition_type_mismatch")
    normalized = None
    if normalize_total:
        if normalization_blockers:
            raise ValueError("cannot normalize incomplete or incompatible composition; blockers: " + ", ".join(sorted(set(normalization_blockers))))
        if valid_sum <= 0:
            raise ValueError("cannot normalize a zero or negative total")
        if valid_sum > 100.0:
            raise ValueError("cannot normalize a total exceeding 100 wt%; review composition and units first")
        normalized = [{"canonical_analyte": row["canonical_analyte"],
                       "value_normalised_percent": row["value_wt_percent"] / valid_sum * 100.0,
                       "normalization_basis_total_wt_percent": valid_sum,
                       "value_type": "calculated_normalised_composition"}
                      for row in converted]
        transformation_history.append({"operation": "closed_total_normalisation", "basis": "sum of all converted measurements",
                                       "input_unit": "wt_percent", "output_unit": "normalised_percent",
                                       "explicitly_requested": True})
    return {"measured_values": measured, "converted_values": converted,
            "normalised_values": normalized, "invalid_measurements": invalid,
            "missing_analytes": sorted(set(missing)), "unknown_analytes": sorted(set(unknown)),
            "total_wt_percent_available": valid_sum,
            "transformation_history": transformation_history}
