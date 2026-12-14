"""Small explicit analyte vocabulary; unrecognised names remain untrusted inputs."""

from __future__ import annotations

import re


OXIDES = {"CaO", "SO3", "SiO2", "Al2O3", "Fe2O3", "MgO", "Na2O", "K2O", "TiO2", "P2O5", "MnO", "Cr2O3", "ZnO"}
ELEMENTS = {"Ca", "S", "Si", "Al", "Fe", "Mg", "Na", "K", "Ti", "P", "Mn", "Cr", "Zn", "Cl", "F"}
OTHER_KNOWN = {"LOI", "H2O", "CO2", "SO4"}
KNOWN_ANALYTES = OXIDES | ELEMENTS | OTHER_KNOWN

ALIASES = {
    "calcium": "Ca", "sulfur": "S", "sulphur": "S", "silicon": "Si", "aluminium": "Al", "aluminum": "Al",
    "iron": "Fe", "magnesium": "Mg", "sodium": "Na", "potassium": "K", "titanium": "Ti",
    "phosphorus": "P", "manganese": "Mn", "loss on ignition": "LOI", "loss_on_ignition": "LOI",
    "calcium oxide": "CaO", "sulfur trioxide": "SO3", "sulphur trioxide": "SO3", "silicon dioxide": "SiO2",
    "aluminium oxide": "Al2O3", "aluminum oxide": "Al2O3", "iron(iii) oxide": "Fe2O3", "ferric oxide": "Fe2O3",
    "magnesium oxide": "MgO", "sodium oxide": "Na2O", "potassium oxide": "K2O", "titanium dioxide": "TiO2",
}


def canonical_analyte(name: str) -> str:
    """Map common spellings and Unicode subscripts to a stable symbol/formula."""
    clean = re.sub(r"\s+", " ", name.strip().replace("₀", "0").replace("₁", "1").replace("₂", "2").replace("₃", "3").replace("₄", "4")).strip()
    if clean.casefold() in ALIASES:
        return ALIASES[clean.casefold()]
    upper = clean.upper().replace(" ", "")
    lookup = {item.upper(): item for item in KNOWN_ANALYTES}
    return lookup.get(upper, clean)


def analyte_kind(name: str) -> str:
    canonical = canonical_analyte(name)
    if canonical in OXIDES:
        return "oxide"
    if canonical in ELEMENTS:
        return "elemental"
    if canonical in OTHER_KNOWN:
        return "other_known"
    return "unknown"
