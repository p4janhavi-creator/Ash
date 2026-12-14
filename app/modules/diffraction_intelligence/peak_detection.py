"""Configurable diffraction peak detection; detected peaks are not phase IDs."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import ceil
from typing import Any, Literal

import numpy as np
from scipy.signal import find_peaks, peak_widths


ThresholdMode = Literal["absolute", "relative"]
DetectionMode = Literal["conservative", "sensitive", "custom"]


@dataclass(frozen=True)
class PeakDetectionConfig:
    """Peak-finding parameters and their physical units.

    In relative mode, prominence is a fraction of the profile range and height
    is a fraction of its maximum. Distance and width are always degrees 2θ;
    they are converted to sample units using the measured grid step.
    The effective prominence floor is the greater of that configured
    threshold and ``noise_sigma_multiplier`` times a robust noise estimate
    (MAD of first differences, converted back to intensity units).
    """

    mode: DetectionMode = "conservative"
    threshold_mode: ThresholdMode = "relative"
    minimum_prominence: float = 0.08
    minimum_height: float | None = 0.03
    minimum_distance_deg: float = 0.34
    minimum_width_deg: float | None = 0.12
    maximum_width_deg: float | None = None
    width_relative_height: float = 0.5
    grid_uniformity_tolerance: float = 0.05
    noise_sigma_multiplier: float = 5.0

    def __post_init__(self) -> None:
        if self.mode not in {"conservative", "sensitive", "custom"}:
            raise ValueError("mode must be conservative, sensitive, or custom")
        if self.threshold_mode not in {"absolute", "relative"}:
            raise ValueError("threshold_mode must be absolute or relative")
        if not np.isfinite(self.minimum_prominence) or self.minimum_prominence < 0:
            raise ValueError("minimum_prominence must be finite and non-negative")
        if self.minimum_height is not None and not np.isfinite(self.minimum_height):
            raise ValueError("minimum_height must be finite or None")
        if self.threshold_mode == "relative":
            if self.minimum_prominence > 1:
                raise ValueError("relative minimum_prominence must be between 0 and 1")
            if self.minimum_height is not None and not 0 <= self.minimum_height <= 1:
                raise ValueError("relative minimum_height must be between 0 and 1")
        if not np.isfinite(self.minimum_distance_deg) or self.minimum_distance_deg < 0:
            raise ValueError("minimum_distance_deg must be finite and non-negative")
        for name, width in (("minimum_width_deg", self.minimum_width_deg), ("maximum_width_deg", self.maximum_width_deg)):
            if width is not None and (not np.isfinite(width) or width < 0):
                raise ValueError(f"{name} must be finite and non-negative or None")
        if (
            self.minimum_width_deg is not None
            and self.maximum_width_deg is not None
            and self.minimum_width_deg > self.maximum_width_deg
        ):
            raise ValueError("minimum_width_deg cannot exceed maximum_width_deg")
        if not 0 < self.width_relative_height < 1:
            raise ValueError("width_relative_height must be between 0 and 1")
        if not np.isfinite(self.grid_uniformity_tolerance) or self.grid_uniformity_tolerance < 0:
            raise ValueError("grid_uniformity_tolerance must be finite and non-negative")
        if not np.isfinite(self.noise_sigma_multiplier) or self.noise_sigma_multiplier < 0:
            raise ValueError("noise_sigma_multiplier must be finite and non-negative")

    @classmethod
    def conservative(cls, **overrides: Any) -> "PeakDetectionConfig":
        values = {
            "mode": "conservative",
            "threshold_mode": "relative",
            "minimum_prominence": 0.08,
            "minimum_height": 0.03,
            "minimum_distance_deg": 0.34,
            "minimum_width_deg": 0.12,
            "maximum_width_deg": None,
        }
        values.update(overrides)
        return cls(**values)

    @classmethod
    def sensitive(cls, **overrides: Any) -> "PeakDetectionConfig":
        values = {
            "mode": "sensitive",
            "threshold_mode": "relative",
            "minimum_prominence": 0.02,
            "minimum_height": 0.01,
            "minimum_distance_deg": 0.17,
            "minimum_width_deg": 0.04,
            "maximum_width_deg": None,
        }
        values.update(overrides)
        return cls(**values)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def detect_peaks(
    two_theta,
    intensity,
    *,
    sample_id: str,
    config: PeakDetectionConfig | None = None,
    processing_configuration_id: str | None = None,
) -> dict[str, Any]:
    """Detect profile maxima and report prominence-based widths in degrees.

    Width boundaries are measured at ``width_relative_height`` of the peak's
    prominence (SciPy's ``rel_height`` definition), not fitted crystallographic
    peak widths. The function preserves its input arrays and records resolved
    thresholds and the configuration used.
    """
    if not isinstance(sample_id, str) or not sample_id.strip():
        raise ValueError("Sample_ID must be a non-empty string")
    selected = config or PeakDetectionConfig.conservative()
    x = np.asarray(two_theta, dtype=float)
    y = np.asarray(intensity, dtype=float)
    if x.ndim != 1 or y.ndim != 1 or x.size != y.size or x.size < 3:
        raise ValueError("two_theta and intensity must be equal-length one-dimensional arrays with at least three points")
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("Profile contains non-finite axis or intensity values")
    differences = np.diff(x)
    if np.any(differences <= 0):
        raise ValueError("two_theta must be strictly increasing without duplicate positions")
    step = float(np.median(differences))
    relative_spacing_deviation = float(np.max(np.abs(differences - step)) / step)
    if relative_spacing_deviation > selected.grid_uniformity_tolerance:
        raise ValueError(
            "two_theta grid is too irregular for degree-based sample conversion "
            f"(maximum relative spacing deviation {relative_spacing_deviation:.4f})"
        )

    value_range = float(np.ptp(y))
    maximum = float(np.max(y))
    first_difference = np.diff(y)
    difference_mad = float(np.median(np.abs(first_difference - np.median(first_difference))))
    noise_sigma_estimate = difference_mad / (0.6744897501960817 * np.sqrt(2.0))
    if selected.threshold_mode == "relative":
        configured_prominence_threshold = selected.minimum_prominence * value_range
        height_threshold = (
            selected.minimum_height * maximum
            if selected.minimum_height is not None
            else None
        )
    else:
        configured_prominence_threshold = selected.minimum_prominence
        height_threshold = selected.minimum_height
    noise_prominence_threshold = selected.noise_sigma_multiplier * noise_sigma_estimate
    prominence_threshold = max(configured_prominence_threshold, noise_prominence_threshold)

    distance_samples = max(1, ceil(selected.minimum_distance_deg / step))
    minimum_width_samples = (
        selected.minimum_width_deg / step
        if selected.minimum_width_deg is not None
        else None
    )
    maximum_width_samples = (
        selected.maximum_width_deg / step
        if selected.maximum_width_deg is not None
        else None
    )

    indices, properties = find_peaks(
        y,
        height=height_threshold,
        prominence=prominence_threshold,
        distance=distance_samples,
        width=(minimum_width_samples, maximum_width_samples),
    )
    if indices.size:
        widths_samples, _, left_ips, right_ips = peak_widths(
            y,
            indices,
            rel_height=selected.width_relative_height,
            prominence_data=(properties["prominences"], properties["left_bases"], properties["right_bases"]),
        )
        positions = x[indices]
        left_boundaries = np.interp(left_ips, np.arange(x.size), x)
        right_boundaries = np.interp(right_ips, np.arange(x.size), x)
        relative_intensities = (y[indices] / maximum * 100.0) if maximum > 0 else np.zeros(indices.size)
        peaks = [
            {
                "peak_id": int(ordinal),
                "peak_index": int(index),
                "two_theta": float(position),
                "height": float(y[index]),
                "prominence": float(properties["prominences"][ordinal - 1]),
                "width_samples": float(widths_samples[ordinal - 1]),
                "width_degrees": float(right_boundaries[ordinal - 1] - left_boundaries[ordinal - 1]),
                "relative_intensity_percent": float(relative_intensities[ordinal - 1]),
                "left_boundary_two_theta": float(left_boundaries[ordinal - 1]),
                "right_boundary_two_theta": float(right_boundaries[ordinal - 1]),
                "width_definition": f"width at {selected.width_relative_height:.3g} of prominence",
            }
            for ordinal, (index, position) in enumerate(zip(indices, positions), start=1)
        ]
    else:
        peaks = []

    return {
        "Sample_ID": sample_id,
        "peak_count": len(peaks),
        "peaks": peaks,
        "detection_configuration": selected.to_dict(),
        "resolved_thresholds": {
            "configured_minimum_prominence_intensity_units": float(configured_prominence_threshold),
            "minimum_prominence_intensity_units": float(prominence_threshold),
            "estimated_noise_sigma_intensity_units": float(noise_sigma_estimate),
            "noise_floor_prominence_intensity_units": float(noise_prominence_threshold),
            "minimum_height_intensity_units": float(height_threshold) if height_threshold is not None else None,
            "minimum_distance_samples": int(distance_samples),
            "grid_spacing_degrees": step,
            "minimum_width_samples": float(minimum_width_samples) if minimum_width_samples is not None else None,
            "maximum_width_samples": float(maximum_width_samples) if maximum_width_samples is not None else None,
        },
        "two_theta_unit": "degree_2theta",
        "intensity_unit": "arbitrary_units",
        "processing_configuration_id": processing_configuration_id,
        "result_type": "calculated",
        "scientific_scope": "Peak positions and shapes are signal features only; they are not mineral identifications.",
    }
