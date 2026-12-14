"""Characterise measured angular grids and safely harmonise profiles."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
import pandas as pd

from app.services.waxs_loader import load_waxs_profile


def _axis_summary(axis: np.ndarray) -> dict:
    differences = np.diff(axis)
    median_spacing = float(np.median(differences))
    return {
        "point_count": int(axis.size),
        "two_theta_min": float(axis[0]),
        "two_theta_max": float(axis[-1]),
        "angular_range": float(axis[-1] - axis[0]),
        "median_spacing": median_spacing,
        "minimum_spacing": float(np.min(differences)),
        "maximum_spacing": float(np.max(differences)),
        "duplicate_positions": int(np.count_nonzero(differences == 0)),
        "non_increasing_intervals": int(np.count_nonzero(differences <= 0)),
        "large_gap_count": int(np.count_nonzero(differences > 1.5 * median_spacing)),
        "spacing_coefficient_of_variation": float(np.std(differences) / median_spacing),
    }


def characterise_grid_axes(axes: Mapping[str, Sequence[float]]) -> dict:
    """Return deterministic per-profile and per-grid diagnostics.

    A missing interval is flagged when an adjacent step exceeds 1.5 times the
    profile's median step. Small spacing variation is retained as measured;
    it is not silently rounded into a supposedly uniform grid.
    """
    if not axes:
        raise ValueError("At least one profile axis is required")

    records: list[tuple[str, np.ndarray, dict, str]] = []
    for sample_id in sorted(axes):
        axis = np.asarray(axes[sample_id], dtype=float)
        if axis.ndim != 1 or axis.size < 2:
            raise ValueError(f"{sample_id}: axis must be one-dimensional with at least two points")
        if not np.isfinite(axis).all():
            raise ValueError(f"{sample_id}: axis contains non-finite values")
        if np.any(np.diff(axis) <= 0):
            raise ValueError(f"{sample_id}: axis must be strictly increasing without duplicates")
        signature = hashlib.sha256(axis.astype("<f8", copy=False).tobytes()).hexdigest()
        records.append((sample_id, axis, _axis_summary(axis), signature))

    groups: dict[str, list[tuple[str, np.ndarray, dict, str]]] = {}
    for record in records:
        groups.setdefault(record[3], []).append(record)

    ordered_groups = sorted(
        groups.values(),
        key=lambda group: (
            group[0][1][0],
            group[0][1][-1],
            group[0][0],
        ),
    )
    grid_records = []
    for index, group in enumerate(ordered_groups, start=1):
        sample_ids, axis, stats, signature = group[0]
        grid_records.append({
            "grid_id": f"grid_{index:03d}",
            "axis_sha256": signature,
            "profile_count": len(group),
            "sample_ids": sorted(item[0] for item in group),
            **stats,
        })

    all_steps = np.concatenate([np.diff(record[1]) for record in records])
    starts = np.asarray([record[1][0] for record in records])
    ends = np.asarray([record[1][-1] for record in records])
    profiles_covering_recommended_interval = sum(
        record[1][0] <= 5.0 and record[1][-1] >= 63.9 for record in records
    )
    target_grid = np.linspace(5.0, 63.9, num=690, dtype=float)

    return {
        "profile_count": len(records),
        "unique_grid_count": len(grid_records),
        "profile_summary": {
            "point_counts": sorted({record[2]["point_count"] for record in records}),
            "minimum_two_theta_start": float(np.min(starts)),
            "maximum_two_theta_start": float(np.max(starts)),
            "minimum_two_theta_end": float(np.min(ends)),
            "maximum_two_theta_end": float(np.max(ends)),
            "shared_intersection": [float(np.max(starts)), float(np.min(ends))],
            "median_spacing_all_intervals": float(np.median(all_steps)),
            "minimum_spacing": float(np.min(all_steps)),
            "maximum_spacing": float(np.max(all_steps)),
            "duplicate_positions_total": sum(record[2]["duplicate_positions"] for record in records),
            "non_increasing_intervals_total": sum(record[2]["non_increasing_intervals"] for record in records),
            "large_gap_count_total": sum(record[2]["large_gap_count"] for record in records),
            "profiles_covering_5_to_63_9": int(profiles_covering_recommended_interval),
        },
        "recommended_common_grid": {
            "two_theta_min": float(target_grid[0]),
            "two_theta_max": float(target_grid[-1]),
            "point_count": int(target_grid.size),
            "spacing": float(target_grid[1] - target_grid[0]),
            "spacing_basis": "690 evenly spaced points over 5.0–63.9 degrees, giving 0.085486 degrees per step, close to the empirical median adjacent spacing of 0.0855 degrees.",
            "lower_bound_basis": "The published WAXS methods caution that measurements below 5 degrees contain beam-stop/background-subtraction artifacts.",
            "upper_bound_basis": "63.9 degrees is below the smallest measured upper endpoint (63.944 degrees), so the target interval is covered without extrapolation.",
        },
        "grids": grid_records,
    }


def characterise_waxs_directory(data_dir: Path) -> dict:
    """Load validated profiles and characterise all native axes."""
    profile_paths = sorted(
        data_dir.glob("Sample_*.dat"),
        key=lambda path: int(path.stem.split("_")[-1]),
    )
    axes = {
        path.name: load_waxs_profile(path)["two_theta"].to_numpy()
        for path in profile_paths
    }
    return characterise_grid_axes(axes)


def harmonise_profile(
    profile: pd.DataFrame,
    target_grid: Sequence[float],
    *,
    method: str = "linear",
) -> pd.DataFrame:
    """Interpolate a validated profile on a covered target grid.

    No extrapolation is allowed. The returned frame contains the new grid and
    interpolated intensity; the input frame is not modified.
    """
    if not isinstance(profile, pd.DataFrame) or not {"two_theta", "intensity"}.issubset(profile.columns):
        raise ValueError("Profile must be a DataFrame with two_theta and intensity columns")
    source_x = profile["two_theta"].to_numpy(dtype=float)
    source_y = profile["intensity"].to_numpy(dtype=float)
    target_x = np.asarray(target_grid, dtype=float)
    if source_x.ndim != 1 or source_y.ndim != 1 or source_x.size != source_y.size or source_x.size < 2:
        raise ValueError("Profile axis and intensity must be equal-length one-dimensional arrays")
    if not np.isfinite(source_x).all() or not np.isfinite(source_y).all():
        raise ValueError("Profile contains non-finite axis or intensity values")
    if np.any(np.diff(source_x) <= 0):
        raise ValueError("Profile axis must be strictly increasing without duplicates")
    if target_x.ndim != 1 or target_x.size < 2 or not np.isfinite(target_x).all():
        raise ValueError("Target grid must be a finite one-dimensional array with at least two points")
    if np.any(np.diff(target_x) <= 0):
        raise ValueError("Target grid must be strictly increasing")
    if target_x[0] < source_x[0] or target_x[-1] > source_x[-1]:
        raise ValueError("Target grid extends beyond measured coverage; extrapolation is not allowed")

    if method == "linear":
        target_y = np.interp(target_x, source_x, source_y)
    elif method == "pchip":
        from scipy.interpolate import PchipInterpolator

        # Flat sections can make SciPy's internal harmonic-mean slope formula
        # overflow harmlessly. Suppress only floating-point warnings here,
        # then explicitly reject any non-finite interpolated result.
        with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
            target_y = PchipInterpolator(source_x, source_y, extrapolate=False)(target_x)
    else:
        raise ValueError("Interpolation method must be 'linear' or 'pchip'")

    if not np.isfinite(target_y).all():
        raise ValueError("Interpolation produced non-finite intensity values")

    return pd.DataFrame({"two_theta": target_x.copy(), "intensity": target_y})


def harmonise_profiles(
    profiles: Mapping[str, pd.DataFrame],
    target_grid: Sequence[float],
    *,
    method: str = "linear",
) -> tuple[dict[str, pd.DataFrame], dict]:
    """Harmonise multiple profiles and explicitly report exclusions.

    The mapping key is retained as the Sample_ID for every result and every
    exclusion record. Failures do not disappear from the returned report.
    """
    harmonised: dict[str, pd.DataFrame] = {}
    exclusions: list[dict[str, str]] = []
    for sample_id in sorted(profiles):
        try:
            harmonised[sample_id] = harmonise_profile(profiles[sample_id], target_grid, method=method)
        except (TypeError, ValueError) as exc:
            exclusions.append({"Sample_ID": sample_id, "reason": str(exc)})

    target = np.asarray(target_grid, dtype=float)
    report = {
        "method": method,
        "target_point_count": int(target.size),
        "target_two_theta_min": float(target[0]) if target.ndim == 1 and target.size else None,
        "target_two_theta_max": float(target[-1]) if target.ndim == 1 and target.size else None,
        "input_profile_count": len(profiles),
        "harmonised_profile_count": len(harmonised),
        "excluded_profile_count": len(exclusions),
        "exclusions": exclusions,
    }
    return harmonised, report
