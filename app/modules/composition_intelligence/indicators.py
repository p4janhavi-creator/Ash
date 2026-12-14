"""Transparent measured versus calculated composition indicators."""

from __future__ import annotations

from typing import Any

from app.modules.composition_intelligence.analytes import canonical_analyte
from app.modules.composition_intelligence.normalisation import elemental_to_oxide_equivalent


TARGET_OXIDES = ("CaO", "SO3", "SiO2", "Al2O3", "Fe2O3", "MgO")
OXIDE_TO_ELEMENT = {"CaO": "Ca", "SO3": "S", "SiO2": "Si", "Al2O3": "Al", "Fe2O3": "Fe", "MgO": "Mg"}


def derive_composition_indicators(converted_values: list[dict[str, Any]]) -> dict[str, Any]:
    by_analyte = {row["canonical_analyte"]: row for row in converted_values}
    indicators = {}
    for oxide in TARGET_OXIDES:
        row = by_analyte.get(oxide)
        if row and row["value_wt_percent"] is not None:
            indicators[oxide] = {"value": row["value_wt_percent"], "unit": "wt_percent",
                                 "value_type": "converted_measured_oxide", "source_analyte": oxide,
                                 "method": "reported oxide concentration converted to mass percent"}
            continue
        element = OXIDE_TO_ELEMENT[oxide]
        source = by_analyte.get(element)
        if source and source["value_wt_percent"] is not None:
            derived = elemental_to_oxide_equivalent(element, source["value_wt_percent"])
            indicators[oxide] = {"value": derived["value_wt_percent_oxide_equivalent"],
                                 "unit": "wt_percent_oxide_equivalent",
                                 "value_type": "calculated_stoichiometric_oxide_equivalent",
                                 "source_analyte": element, "method": derived["method"],
                                 "assumption": derived["assumption"]}
        else:
            indicators[oxide] = {"value": None, "unit": None, "value_type": "unavailable",
                                 "source_analyte": oxide if row else element,
                                 "method": "not measured or derivable from a supported elemental analyte"}
    cao = indicators["CaO"]
    so3 = indicators["SO3"]
    if cao["value"] is None or so3["value"] is None:
        ratio = {"value": None, "unit": "mass_ratio", "status": "unavailable_missing_component"}
    elif cao["unit"] not in {"wt_percent", "wt_percent_oxide_equivalent"} or so3["unit"] not in {"wt_percent", "wt_percent_oxide_equivalent"}:
        ratio = {"value": None, "unit": "mass_ratio", "status": "incompatible_basis"}
    elif so3["value"] == 0:
        ratio = {"value": None, "unit": "mass_ratio", "status": "undefined_zero_SO3"}
    else:
        ratio = {"value": cao["value"] / so3["value"], "unit": "mass_ratio",
                 "status": "calculated_compatible_wt_percent_basis",
                 "numerator_value_type": cao["value_type"], "denominator_value_type": so3["value_type"]}
    all_other = []
    for name, row in by_analyte.items():
        if name not in TARGET_OXIDES and row["value_wt_percent"] is not None:
            all_other.append({"analyte": name, "value": row["value_wt_percent"], "unit": "wt_percent",
                              "value_type": "converted_measurement"})
    return {"major_oxide_indicators": indicators, "CaO_SO3_ratio": ratio,
            "other_available_analytes": all_other,
            "mineral_phase_inference_performed": False}
