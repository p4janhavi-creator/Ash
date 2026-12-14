"""Audit diffraction dataset labels without changing source metadata."""

from __future__ import annotations

import re
from typing import Any

import pandas as pd


REQUIRED_COLUMNS = (
    "Number",
    "Sample_ID",
    "Base Material",
    "Contaminants",
    "wt_contaminants_[%]",
)
COLUMN_ROLES = {
    "Number": "record_sequence",
    "Sample_ID": "sample_identifier",
    "Base Material": "feedstock_category",
    "Contaminants": "added_contaminant_category",
    "wt_contaminants_[%]": "nominal_preparation_concentration_wt_percent",
}
MISSING_CONTAMINANT_LABEL = "NO_ADDED_CONTAMINANT_OR_PURE_REFERENCE"


def _normalise_category(value: Any, *, field: str) -> str:
    if pd.isna(value):
        if field == "Contaminants":
            return MISSING_CONTAMINANT_LABEL
        return "MISSING"

    source = str(value).strip()
    if field == "Base Material" and source == "FDG_gypsum":
        return "FGD_GYPSUM"
    return re.sub(r"[^A-Za-z0-9]+", "_", source).strip("_").upper()


def _category_counts(series: pd.Series, *, field: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value, count in series.value_counts(dropna=False, sort=False).items():
        key = "<missing>" if pd.isna(value) else str(value)
        counts[key] = int(count)
    return dict(sorted(counts.items()))


def _class_imbalance(counts: dict[str, int]) -> dict[str, Any]:
    if not counts:
        return {"class_count": 0, "minimum_support": None, "maximum_support": None, "max_to_min_ratio": None}
    values = list(counts.values())
    minimum = min(values)
    maximum = max(values)
    return {
        "class_count": len(counts),
        "minimum_support": minimum,
        "maximum_support": maximum,
        "max_to_min_ratio": round(maximum / minimum, 4) if minimum else None,
    }


def audit_label_metadata(metadata: pd.DataFrame) -> dict[str, Any]:
    """Summarise label availability, balance, and key conflicts.

    Original category strings are reported unchanged. Normalised labels are
    additional derived values and are never written back to ``metadata``.
    """
    missing_columns = [column for column in REQUIRED_COLUMNS if column not in metadata.columns]
    if missing_columns:
        raise ValueError(f"Metadata is missing required columns: {', '.join(missing_columns)}")

    label_fields = ("Base Material", "Contaminants")
    labels: dict[str, Any] = {}
    for field in label_fields:
        source_counts = _category_counts(metadata[field], field=field)
        normalised_counts: dict[str, int] = {}
        mapping: dict[str, str] = {}
        for value in metadata[field].drop_duplicates().tolist():
            original = "<missing>" if pd.isna(value) else str(value)
            normalised = _normalise_category(value, field=field)
            mapping[original] = normalised
        for value, count in metadata[field].value_counts(dropna=False, sort=False).items():
            normalised = _normalise_category(value, field=field)
            normalised_counts[normalised] = normalised_counts.get(normalised, 0) + int(count)
        labels[field] = {
            "role": COLUMN_ROLES[field],
            "original_category_counts": source_counts,
            "normalised_category_counts": dict(sorted(normalised_counts.items())),
            "normalisation_map": dict(sorted(mapping.items())),
            "class_imbalance": _class_imbalance(normalised_counts),
            "missing_count": int(metadata[field].isna().sum()),
        }

    numeric = pd.to_numeric(metadata["wt_contaminants_[%]"], errors="coerce")
    concentration = {
        "column": "wt_contaminants_[%]",
        "role": COLUMN_ROLES["wt_contaminants_[%]"],
        "missing_count": int(metadata["wt_contaminants_[%]"].isna().sum()),
        "non_numeric_count": int((metadata["wt_contaminants_[%]"].notna() & numeric.isna()).sum()),
        "unique_non_null_count": int(numeric.nunique(dropna=True)),
        "minimum": float(numeric.min()) if numeric.notna().any() else None,
        "maximum": float(numeric.max()) if numeric.notna().any() else None,
    }

    id_values = metadata["Sample_ID"].astype("string").str.strip()
    duplicate_ids = id_values[id_values.notna() & id_values.duplicated(keep=False)]
    duplicate_id_values = sorted(set(duplicate_ids.astype(str)))
    conflict_ids: list[str] = []
    if duplicate_id_values:
        for sample_id, rows in metadata.loc[id_values.isin(duplicate_id_values)].groupby("Sample_ID", dropna=False):
            if any(rows[field].nunique(dropna=False) > 1 for field in label_fields):
                conflict_ids.append(str(sample_id))

    duplicate_label_combinations = (
        metadata.groupby(list(label_fields) + ["wt_contaminants_[%]"], dropna=False)
        .size()
        .reset_index(name="record_count")
    )
    repeated_combinations = int((duplicate_label_combinations["record_count"] > 1).sum())

    columns = {
        column: {
            "role": COLUMN_ROLES.get(column, "unclassified_metadata"),
            "dtype": str(metadata[column].dtype),
            "missing_count": int(metadata[column].isna().sum()),
            "unique_non_null_count": int(metadata[column].nunique(dropna=True)),
        }
        for column in metadata.columns
    }

    return {
        "record_count": int(len(metadata)),
        "columns": columns,
        "labels": labels,
        "nominal_concentration": concentration,
        "integrity": {
            "blank_sample_id_count": int(id_values.isna().sum() + id_values.eq("").sum()),
            "unique_sample_id_count": int(id_values.nunique(dropna=True)),
            "duplicate_sample_ids": duplicate_id_values,
            "conflicting_duplicate_label_ids": sorted(conflict_ids),
            "repeated_label_combinations_count": repeated_combinations,
            "note": "Repeated label combinations are design categories, not verified physical replicate groups.",
        },
        "label_semantics": {
            "feedstock_categories_are_mineral_phase_ground_truth": False,
            "contaminant_categories_are_added_contaminant_labels": True,
            "missing_contaminant_semantics": MISSING_CONTAMINANT_LABEL,
            "concentration_is_measured_assay": False,
            "concentration_is_nominal_preparation_target": True,
            "mineral_phase_label_columns": [],
            "elemental_composition_label_columns": [],
            "conversion_outcome_label_columns": [],
        },
        "prediction_task_assessment": {
            "candidate_contaminant_category_classification": "Potentially supported as a screening benchmark; labels denote prepared contaminant categories and nulls represent pure references/no added contaminant, not a measured absence assay.",
            "candidate_nominal_concentration_regression": "Potentially supported only as prediction of nominal preparation target; it is not an independently measured concentration.",
            "base_material_classification": "Available as a dataset-category task, but not as mineral-phase identification or industrial feedstock suitability.",
            "mineral_phase_identification": "Not supervised by this workbook; phase ground-truth labels are absent.",
            "alpha_hh_conversion_or_product_quality": "Unsupported; no paired conversion conditions or product outcome labels are present.",
            "evaluation_grouping": "No explicit batch, subsample, or physical-replicate group identifier is present in the workbook. A leakage-safe split needs source-level group IDs or an independently verified replicate map.",
        },
    }
