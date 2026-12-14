"""Composable diffraction preprocessing with per-profile provenance."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

import numpy as np
import pandas as pd

from app.modules.diffraction_intelligence.angular_grid import harmonise_profile
from app.modules.diffraction_intelligence.baseline_correction import correct_asls_baseline
from app.modules.diffraction_intelligence.noise_reduction import smooth_savgol
from app.modules.diffraction_intelligence.normalisation import normalise_intensity


@dataclass(frozen=True)
class PreprocessingConfig:
    target_grid: tuple[float, ...] | None = None
    interpolation_method: str = "linear"
    apply_baseline: bool = True
    asls_lambda: float = 1e5
    asls_asymmetry: float = 0.01
    asls_iterations: int = 10
    apply_smoothing: bool = True
    smoothing_window_length: int = 5
    smoothing_polynomial_order: int = 2
    normalization_method: str | None = "area"
    processing_version: str = "0.2.0"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProcessedProfile:
    sample_id: str
    source_reference: str
    source_profile: pd.DataFrame
    processed_profile: pd.DataFrame
    metadata: dict[str, Any]


def process_diffraction_profile(
    sample_id: str,
    profile: pd.DataFrame,
    *,
    source_reference: str,
    config: PreprocessingConfig,
) -> ProcessedProfile:
    """Process one profile and retain source and derived arrays separately."""
    if not isinstance(sample_id, str) or not sample_id.strip():
        raise ValueError("Sample_ID must be a non-empty string")
    if not isinstance(source_reference, str) or not source_reference.strip():
        raise ValueError("source_reference must be a non-empty string")
    if not isinstance(profile, pd.DataFrame) or list(profile.columns) != ["two_theta", "intensity"]:
        raise ValueError("Profile must contain exactly the columns two_theta and intensity")
    source = profile.copy(deep=True)
    source_x = source["two_theta"].to_numpy(dtype=float)
    source_y = source["intensity"].to_numpy(dtype=float)
    if source_y.size < 10:
        raise ValueError("Profile must contain at least 10 measurements")
    if not np.isfinite(source_x).all() or not np.isfinite(source_y).all():
        raise ValueError("Profile contains non-finite values")
    if np.any(np.diff(source_x) <= 0):
        raise ValueError("Profile two_theta axis must be strictly increasing")

    if config.target_grid is not None:
        aligned = harmonise_profile(source, config.target_grid, method=config.interpolation_method)
        target_x = aligned["two_theta"].to_numpy()
        aligned_y = aligned["intensity"].to_numpy()
        grid_status = "completed"
    else:
        target_x = source_x.copy()
        aligned_y = source_y.copy()
        grid_status = "skipped_native_grid_retained"

    if config.apply_baseline:
        baseline, corrected = correct_asls_baseline(
            aligned_y,
            lam=config.asls_lambda,
            asymmetry=config.asls_asymmetry,
            iterations=config.asls_iterations,
        )
        baseline_status = "completed"
    else:
        baseline = None
        corrected = aligned_y.copy()
        baseline_status = "skipped"

    if config.apply_smoothing:
        smoothed = smooth_savgol(
            corrected,
            window_length=config.smoothing_window_length,
            polynomial_order=config.smoothing_polynomial_order,
        )
        smoothing_status = "completed"
    else:
        smoothed = None
        smoothing_status = "skipped"

    if config.normalization_method is not None:
        normalization_input = smoothed if smoothed is not None else corrected
        normalised = normalise_intensity(
            normalization_input,
            axis=target_x,
            method=config.normalization_method,
        )
        normalization_status = "completed"
    else:
        normalised = None
        normalization_status = "skipped"

    data: dict[str, Any] = {
        "two_theta": target_x,
        "interpolated_raw_intensity": aligned_y,
        "background_corrected_intensity": corrected,
    }
    if baseline is not None:
        data["estimated_baseline"] = baseline
    if smoothed is not None:
        data["smoothed_intensity"] = smoothed
    if normalised is not None:
        data["normalised_intensity"] = normalised

    processed = pd.DataFrame(data)
    metadata = {
        "Sample_ID": sample_id,
        "source_reference": source_reference,
        "processing_version": config.processing_version,
        "result_type": "processed",
        "source_point_count": int(source_y.size),
        "source_two_theta_min": float(source_x[0]),
        "source_two_theta_max": float(source_x[-1]),
        "target_point_count": int(target_x.size),
        "target_two_theta_min": float(target_x[0]),
        "target_two_theta_max": float(target_x[-1]),
        "two_theta_unit": "degree_2theta",
        "intensity_unit": "arbitrary_units",
        "normalised_intensity_unit": (
            "inverse_degree_2theta" if config.normalization_method == "area" else "dimensionless"
        ) if normalised is not None else None,
        "normalisation_is_phase_abundance": False,
        "negative_corrected_point_count": int(np.count_nonzero(corrected < 0)),
        "stage_status": {
            "validation": "completed",
            "grid_harmonisation": grid_status,
            "baseline_correction": baseline_status,
            "noise_reduction": smoothing_status,
            "normalisation": normalization_status,
        },
        "configuration": config.to_dict(),
    }
    return ProcessedProfile(
        sample_id=sample_id,
        source_reference=source_reference,
        source_profile=source,
        processed_profile=processed,
        metadata=metadata,
    )


def process_diffraction_profiles(
    profiles: Mapping[str, pd.DataFrame],
    *,
    source_references: Mapping[str, str],
    config: PreprocessingConfig,
) -> tuple[dict[str, ProcessedProfile], dict[str, Any]]:
    """Process a batch while retaining explicit per-sample exclusion reasons."""
    results: dict[str, ProcessedProfile] = {}
    exclusions: list[dict[str, str]] = []
    for sample_id in sorted(profiles):
        try:
            source_reference = source_references[sample_id]
            results[sample_id] = process_diffraction_profile(
                sample_id,
                profiles[sample_id],
                source_reference=source_reference,
                config=config,
            )
        except (KeyError, TypeError, ValueError) as exc:
            exclusions.append({"Sample_ID": sample_id, "reason": str(exc)})

    report = {
        "input_profile_count": len(profiles),
        "processed_profile_count": len(results),
        "excluded_profile_count": len(exclusions),
        "exclusions": exclusions,
        "processing_version": config.processing_version,
    }
    return results, report
