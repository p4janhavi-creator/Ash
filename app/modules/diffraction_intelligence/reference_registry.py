"""Validated, persistent registry for independently sourced references."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.modules.diffraction_intelligence.reference_schemas import (
    CalculatedDiffractionPattern,
    CrystallographicStructureReference,
    ExperimentalDiffractionPattern,
    MineralReferenceMetadata,
    ReferenceValidationResult,
)


PATTERN_TYPES = {
    "experimental_pattern": ExperimentalDiffractionPattern,
    "calculated_pattern": CalculatedDiffractionPattern,
}


def normalise_mineral_name(name: str) -> str:
    """Canonical lookup key without changing the original display name."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("mineral name must be a non-empty string")
    return re.sub(r"\s+", " ", name).strip().casefold()


def normalise_formula(formula: str | None) -> str | None:
    """Whitespace-normalised formula text; deliberately does not reinterpret chemistry."""
    if formula is None:
        return None
    return re.sub(r"\s+", "", formula.strip()) or None


def validate_reference_pattern(data: dict[str, Any]) -> ReferenceValidationResult:
    """Validate one pattern record and report provenance/type warnings."""
    reference_id = str(data.get("reference_id") or "unknown-reference")
    data_type = data.get("data_type")
    model = PATTERN_TYPES.get(data_type)
    if model is None:
        return ReferenceValidationResult(reference_id=reference_id, valid=False,
                                        errors=(f"unsupported or missing diffraction data_type: {data_type!r}",))
    try:
        record = model.model_validate(data)
    except ValidationError as exc:
        return ReferenceValidationResult(reference_id=reference_id, valid=False,
                                        errors=tuple(e["msg"] for e in exc.errors()),
                                        validated_pattern_type=data_type)
    warnings = []
    if record.provenance.license_name.casefold() in {"unknown", "unspecified", "unverified"}:
        warnings.append("source license is recorded as unknown or unverified")
    if record.synthetic_fixture:
        warnings.append("synthetic fixture only; not an acquired mineral reference")
    return ReferenceValidationResult(reference_id=reference_id, valid=True,
                                     warnings=tuple(warnings), validated_pattern_type=data_type)


class ReferenceRegistry:
    """In-memory registry with explicit JSON persistence and duplicate guards."""

    schema_version = "1.0"

    def __init__(self) -> None:
        self.metadata: dict[str, MineralReferenceMetadata] = {}
        self.structures: dict[str, CrystallographicStructureReference] = {}
        self.patterns: dict[str, ExperimentalDiffractionPattern | CalculatedDiffractionPattern] = {}

    def add_metadata(self, record: MineralReferenceMetadata | dict[str, Any]) -> MineralReferenceMetadata:
        item = record if isinstance(record, MineralReferenceMetadata) else MineralReferenceMetadata.model_validate(record)
        if item.reference_id in self.metadata:
            raise ValueError(f"duplicate mineral reference ID: {item.reference_id}")
        item = item.model_copy(update={"mineral_name": " ".join(item.mineral_name.split()),
                                      "chemical_formula": normalise_formula(item.chemical_formula),
                                      "aliases": tuple(" ".join(alias.split()) for alias in item.aliases)})
        self.metadata[item.reference_id] = item
        return item

    def add_structure(self, record: CrystallographicStructureReference | dict[str, Any]) -> CrystallographicStructureReference:
        item = record if isinstance(record, CrystallographicStructureReference) else CrystallographicStructureReference.model_validate(record)
        if item.structure_id in self.structures:
            raise ValueError(f"duplicate structure ID: {item.structure_id}")
        self.structures[item.structure_id] = item
        return item

    def add_pattern(self, record: ExperimentalDiffractionPattern | CalculatedDiffractionPattern | dict[str, Any]):
        if isinstance(record, (ExperimentalDiffractionPattern, CalculatedDiffractionPattern)):
            item = record
        elif isinstance(record, dict):
            data_type = record.get("data_type")
            model = PATTERN_TYPES.get(data_type)
            if model is None:
                raise ValueError(f"unsupported or missing diffraction data_type: {data_type!r}")
            item = model.model_validate(record)
        else:
            raise TypeError("pattern must be a typed pattern or mapping")
        validation = validate_reference_pattern(item.model_dump(mode="json"))
        if not validation.valid:
            raise ValueError("invalid diffraction reference: " + "; ".join(validation.errors))
        if item.pattern_id in self.patterns:
            raise ValueError(f"duplicate diffraction pattern ID: {item.pattern_id}")
        self.patterns[item.pattern_id] = item
        return item

    def find_by_name(self, name: str) -> list[MineralReferenceMetadata]:
        key = normalise_mineral_name(name)
        return [item for item in self.metadata.values()
                if key == normalise_mineral_name(item.mineral_name)
                or any(key == normalise_mineral_name(alias) for alias in item.aliases)]

    def patterns_for_reference(self, reference_id: str):
        return [p for p in self.patterns.values() if p.reference_id == reference_id]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "data_type": "mineral_reference_registry",
            "reference_count": len(self.metadata),
            "structure_count": len(self.structures),
            "pattern_count": len(self.patterns),
            "mineral_references": [v.model_dump(mode="json") for v in self.metadata.values()],
            "structure_references": [v.model_dump(mode="json") for v in self.structures.values()],
            "diffraction_patterns": [v.model_dump(mode="json") for v in self.patterns.values()],
            "notice": "An empty registry contains no mineral references and is not a diffraction pattern.",
        }

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "ReferenceRegistry":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("data_type") != "mineral_reference_registry" or data.get("schema_version") != cls.schema_version:
            raise ValueError("unsupported registry data type or schema version")
        registry = cls()
        for item in data.get("mineral_references", []):
            registry.add_metadata(item)
        for item in data.get("structure_references", []):
            registry.add_structure(item)
        for item in data.get("diffraction_patterns", []):
            registry.add_pattern(item)
        return registry
