import numpy as np
import pandas as pd
import pytest

from app.modules.diffraction_intelligence.preprocessing import (
    PreprocessingConfig,
    process_diffraction_profile,
    process_diffraction_profiles,
)


def _profile() -> pd.DataFrame:
    axis = np.linspace(0.0, 40.0, 201)
    intensity = 5.0 + 0.01 * axis + np.exp(-0.5 * ((axis - 12.0) / 0.25) ** 2)
    return pd.DataFrame({"two_theta": axis, "intensity": intensity})


def test_pipeline_runs_selected_stages_and_retains_provenance():
    profile = _profile()
    original = profile.copy(deep=True)
    config = PreprocessingConfig(
        target_grid=tuple(np.linspace(5.0, 39.0, 170)),
        interpolation_method="pchip",
        asls_lambda=1e5,
        smoothing_window_length=5,
        normalization_method="area",
    )

    result = process_diffraction_profile(
        "Sample_1.dat",
        profile,
        source_reference="data/raw/waxs/extracted/WAXS/Sample_1.dat",
        config=config,
    )

    assert result.sample_id == result.metadata["Sample_ID"] == "Sample_1.dat"
    assert result.metadata["source_reference"].endswith("Sample_1.dat")
    assert result.metadata["stage_status"]["grid_harmonisation"] == "completed"
    assert result.metadata["normalisation_is_phase_abundance"] is False
    assert len(result.processed_profile) == 170
    assert {"estimated_baseline", "background_corrected_intensity", "smoothed_intensity", "normalised_intensity"}.issubset(result.processed_profile.columns)
    pd.testing.assert_frame_equal(profile, original)


def test_pipeline_can_run_individual_stages_without_grid_or_baseline():
    result = process_diffraction_profile(
        "Sample_2.dat",
        _profile(),
        source_reference="source://sample-2",
        config=PreprocessingConfig(
            apply_baseline=False,
            apply_smoothing=False,
            normalization_method=None,
        ),
    )

    assert result.metadata["stage_status"]["grid_harmonisation"] == "skipped_native_grid_retained"
    assert result.metadata["stage_status"]["baseline_correction"] == "skipped"
    assert result.metadata["stage_status"]["noise_reduction"] == "skipped"
    assert result.metadata["stage_status"]["normalisation"] == "skipped"
    assert "estimated_baseline" not in result.processed_profile.columns
    assert "normalised_intensity" not in result.processed_profile.columns


def test_batch_pipeline_reports_excluded_sample_ids():
    good = _profile()
    too_short = pd.DataFrame({"two_theta": [0.0, 1.0], "intensity": [1.0, 2.0]})
    results, report = process_diffraction_profiles(
        {"Sample_1.dat": good, "Sample_2.dat": too_short},
        source_references={"Sample_1.dat": "source-1", "Sample_2.dat": "source-2"},
        config=PreprocessingConfig(apply_baseline=False, apply_smoothing=False, normalization_method=None),
    )

    assert list(results) == ["Sample_1.dat"]
    assert report["excluded_profile_count"] == 1
    assert report["exclusions"][0]["Sample_ID"] == "Sample_2.dat"
    assert "at least 10" in report["exclusions"][0]["reason"]


def test_pipeline_validates_sample_identifier_and_source():
    with pytest.raises(ValueError, match="Sample_ID"):
        process_diffraction_profile(" ", _profile(), source_reference="source", config=PreprocessingConfig())
    with pytest.raises(ValueError, match="source_reference"):
        process_diffraction_profile("Sample_1.dat", _profile(), source_reference="", config=PreprocessingConfig())


def test_pipeline_is_deterministic_for_identical_input_and_configuration():
    profile = _profile()
    config = PreprocessingConfig(
        target_grid=tuple(np.linspace(5.0, 39.0, 170)),
        asls_lambda=1e5,
        asls_iterations=6,
        smoothing_window_length=5,
        normalization_method="area",
    )
    first = process_diffraction_profile(
        "Sample_9.dat", profile, source_reference="source-9", config=config
    )
    second = process_diffraction_profile(
        "Sample_9.dat", profile, source_reference="source-9", config=config
    )

    pd.testing.assert_frame_equal(first.processed_profile, second.processed_profile)
    assert first.metadata == second.metadata
