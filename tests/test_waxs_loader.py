from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from app.services.waxs_loader import load_waxs_profile, inspect_waxs_dataset


def test_load_valid_profile(tmp_path: Path):
    path = tmp_path / "Sample_1.dat"
    np.savetxt(path, np.column_stack([np.linspace(5, 40, 20), np.arange(20)]))
    frame = load_waxs_profile(path)
    assert list(frame.columns) == ["two_theta", "intensity"]
    assert len(frame) == 20


def test_reject_non_increasing_axis(tmp_path: Path):
    path = tmp_path / "Sample_2.dat"
    np.savetxt(path, np.column_stack([np.arange(10, 0, -1), np.arange(10)]))
    with pytest.raises(ValueError, match="increasing"):
        load_waxs_profile(path)


def test_reject_extra_profile_columns(tmp_path: Path):
    path = tmp_path / "Sample_3.dat"
    np.savetxt(path, np.column_stack([np.arange(10), np.arange(10), np.arange(10)]))
    with pytest.raises(ValueError, match="exactly two"):
        load_waxs_profile(path)


def test_inspect_matches_metadata(tmp_path: Path):
    data_dir = tmp_path / "WAXS"
    data_dir.mkdir()
    np.savetxt(data_dir / "Sample_1.dat", np.column_stack([np.linspace(5, 40, 20), np.arange(20)]))
    metadata = tmp_path / "metadata.xlsx"
    pd.DataFrame({"Sample_ID": ["Sample_1.dat"], "Contaminants": ["none"]}).to_excel(metadata, index=False)
    result = inspect_waxs_dataset(data_dir, metadata)
    assert result["profile_count"] == 1
    assert result["matched_sample_count"] == 1
    assert result["unmatched_profiles"] == []
    assert result["unmatched_metadata_ids"] == []
    assert result["duplicate_metadata_ids"] == {}


def test_inspect_reports_unmatched_and_duplicate_metadata_ids(tmp_path: Path):
    data_dir = tmp_path / "WAXS"
    data_dir.mkdir()
    np.savetxt(data_dir / "Sample_1.dat", np.column_stack([np.linspace(5, 40, 20), np.arange(20)]))
    metadata = tmp_path / "metadata.xlsx"
    pd.DataFrame({"Sample_ID": ["Sample_1.dat", None, "Sample_1.dat", "Sample_2.dat"]}).to_excel(metadata, index=False)

    result = inspect_waxs_dataset(data_dir, metadata)

    assert result["matched_sample_count"] == 1
    assert result["unmatched_metadata_ids"] == ["Sample_2.dat"]
    assert result["duplicate_metadata_ids"] == {"Sample_1.dat": 2}
    assert result["blank_metadata_id_rows"] == 1
