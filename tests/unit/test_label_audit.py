import pandas as pd
import pytest

from app.modules.diffraction_intelligence.label_audit import (
    MISSING_CONTAMINANT_LABEL,
    audit_label_metadata,
)


def test_audit_preserves_source_labels_and_maps_transposed_fgd_label():
    metadata = pd.DataFrame(
        {
            "Number": [1, 2, 3, 4],
            "Sample_ID": ["Sample_1.dat", "Sample_2.dat", "Sample_3.dat", "Sample_4.dat"],
            "Base Material": ["FDG_gypsum", "FDG_gypsum", "Stucco", "Stucco"],
            "Contaminants": ["Asbestos", None, "Siloxane", "Siloxane"],
            "wt_contaminants_[%]": [0.1, 0.0, 0.2, 0.2],
        }
    )
    original = metadata.copy(deep=True)

    result = audit_label_metadata(metadata)

    assert result["record_count"] == 4
    assert result["labels"]["Base Material"]["original_category_counts"] == {
        "FDG_gypsum": 2,
        "Stucco": 2,
    }
    assert result["labels"]["Base Material"]["normalisation_map"]["FDG_gypsum"] == "FGD_GYPSUM"
    assert result["labels"]["Contaminants"]["normalisation_map"]["<missing>"] == MISSING_CONTAMINANT_LABEL
    assert result["labels"]["Contaminants"]["missing_count"] == 1
    assert result["nominal_concentration"]["minimum"] == 0.0
    assert result["nominal_concentration"]["maximum"] == 0.2
    assert result["integrity"]["duplicate_sample_ids"] == []
    assert result["label_semantics"]["mineral_phase_label_columns"] == []
    pd.testing.assert_frame_equal(metadata, original)


def test_audit_detects_duplicate_sample_id_with_conflicting_labels():
    metadata = pd.DataFrame(
        {
            "Number": [1, 2],
            "Sample_ID": ["Sample_1.dat", "Sample_1.dat"],
            "Base Material": ["Natural_gypsum", "Stucco"],
            "Contaminants": [None, "Asbestos"],
            "wt_contaminants_[%]": [0.0, 0.1],
        }
    )

    result = audit_label_metadata(metadata)

    assert result["integrity"]["duplicate_sample_ids"] == ["Sample_1.dat"]
    assert result["integrity"]["conflicting_duplicate_label_ids"] == ["Sample_1.dat"]


def test_audit_requires_expected_metadata_fields():
    with pytest.raises(ValueError, match="Contaminants"):
        audit_label_metadata(pd.DataFrame({"Sample_ID": ["Sample_1.dat"]}))
