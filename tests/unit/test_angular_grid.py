import numpy as np
import pytest

from app.modules.diffraction_intelligence.angular_grid import characterise_grid_axes


def test_characterise_groups_identical_axes_and_reports_gaps():
    axis = np.array([0.0, 0.1, 0.2, 0.3])
    shifted = np.array([0.05, 0.15, 0.25, 0.35])

    result = characterise_grid_axes({"Sample_1.dat": axis, "Sample_2.dat": axis.copy(), "Sample_3.dat": shifted})

    assert result["profile_count"] == 3
    assert result["unique_grid_count"] == 2
    assert sorted(grid["profile_count"] for grid in result["grids"]) == [1, 2]
    assert result["profile_summary"]["duplicate_positions_total"] == 0
    assert result["profile_summary"]["large_gap_count_total"] == 0


def test_characterise_flags_missing_angular_region():
    result = characterise_grid_axes({"Sample_1.dat": [0.0, 0.1, 0.2, 0.5, 0.6]})

    assert result["grids"][0]["large_gap_count"] == 1


def test_characterise_rejects_duplicate_or_nonfinite_axis():
    with pytest.raises(ValueError, match="strictly increasing"):
        characterise_grid_axes({"Sample_1.dat": [0.0, 0.1, 0.1]})
    with pytest.raises(ValueError, match="non-finite"):
        characterise_grid_axes({"Sample_1.dat": [0.0, np.nan, 0.2]})
