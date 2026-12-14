"""Deterministic peak-level and profile-level diffraction descriptors."""

from __future__ import annotations

import json
from typing import Any, Iterable, Mapping

import numpy as np
from scipy.integrate import trapezoid


def extract_features(
    two_theta,
    intensity,
    detection_result: Mapping[str, Any],
    *,
    source_reference: str | None = None,
    processing_configuration_id: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return peak rows and one profile row for a processed diffraction signal.

    Integrated intensity is the trapezoidal area on the supplied axis. Peak
    spacing uses adjacent detected positions. Distribution descriptors are
    the unweighted mean, population SD, range, and span of peak positions.
    Undefined quantities for zero or one peaks are represented as ``None``.
    These are signal descriptors, not phase fractions or mineral IDs.
    """
    x = np.asarray(two_theta, dtype=float)
    y = np.asarray(intensity, dtype=float)
    if x.ndim != 1 or y.ndim != 1 or x.size != y.size or x.size < 2:
        raise ValueError("two_theta and intensity must be equal-length one-dimensional arrays with at least two points")
    if not np.isfinite(x).all() or not np.isfinite(y).all() or np.any(np.diff(x) <= 0):
        raise ValueError("axis and intensity must be finite, with a strictly increasing axis")
    sid = detection_result.get("Sample_ID")
    if not isinstance(sid, str) or not sid.strip():
        raise ValueError("detection_result must contain a non-empty Sample_ID")
    peaks = list(detection_result.get("peaks", []))
    cfg_id = processing_configuration_id or detection_result.get("processing_configuration_id")
    detection_config = detection_result.get("detection_configuration", {})
    detection_config_json = json.dumps(detection_config, sort_keys=True, separators=(",", ":"))

    peak_rows = []
    for peak in peaks:
        peak_rows.append({
            "Sample_ID": sid,
            "Peak_ID": int(peak["peak_id"]),
            "Two_theta": float(peak["two_theta"]),
            "Height": float(peak["height"]),
            "Prominence": float(peak["prominence"]),
            "Width_samples": float(peak["width_samples"]),
            "Width_degrees": float(peak["width_degrees"]),
            "Relative_intensity_percent": float(peak["relative_intensity_percent"]),
            "Left_boundary_two_theta": float(peak["left_boundary_two_theta"]),
            "Right_boundary_two_theta": float(peak["right_boundary_two_theta"]),
            "Detection_configuration": detection_config_json,
            "Processing_configuration_id": cfg_id,
            "Source_reference": source_reference,
        })

    positions = np.sort(np.asarray([p["two_theta"] for p in peaks], dtype=float))
    prominences = np.asarray([p["prominence"] for p in peaks], dtype=float)
    widths = np.asarray([p["width_degrees"] for p in peaks], dtype=float)
    spacings = np.diff(positions)
    profile = {
        "Sample_ID": sid,
        "Peak_count": len(peaks),
        "Maximum_intensity": float(np.max(y)),
        "Mean_intensity": float(np.mean(y)),
        "Standard_deviation": float(np.std(y, ddof=0)),
        "Integrated_intensity": float(trapezoid(y, x)),
        "Mean_peak_prominence": float(np.mean(prominences)) if len(peaks) else None,
        "Maximum_peak_prominence": float(np.max(prominences)) if len(peaks) else None,
        "Mean_peak_width_degrees": float(np.mean(widths)) if len(peaks) else None,
        "Maximum_peak_width_degrees": float(np.max(widths)) if len(peaks) else None,
        "Mean_peak_spacing_degrees": float(np.mean(spacings)) if len(spacings) else None,
        "Std_peak_spacing_degrees": float(np.std(spacings, ddof=0)) if len(spacings) else None,
        "Minimum_peak_spacing_degrees": float(np.min(spacings)) if len(spacings) else None,
        "Maximum_peak_spacing_degrees": float(np.max(spacings)) if len(spacings) else None,
        "Mean_peak_position_degrees": float(np.mean(positions)) if len(peaks) else None,
        "Std_peak_position_degrees": float(np.std(positions, ddof=0)) if len(peaks) else None,
        "Minimum_peak_position_degrees": float(np.min(positions)) if len(peaks) else None,
        "Maximum_peak_position_degrees": float(np.max(positions)) if len(peaks) else None,
        "Peak_position_span_degrees": float(np.ptp(positions)) if len(peaks) else None,
        "Detection_configuration": detection_config_json,
        "Processing_configuration_id": cfg_id,
        "Source_reference": source_reference,
        "Result_type": "calculated_signal_features",
    }
    return peak_rows, profile


def extract_features_batch(records: Iterable[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract features from records with axis, intensity, and detection_result."""
    all_peaks: list[dict[str, Any]] = []
    profiles: list[dict[str, Any]] = []
    for record in records:
        peaks, profile = extract_features(
            record["two_theta"], record["intensity"], record["detection_result"],
            source_reference=record.get("source_reference"),
            processing_configuration_id=record.get("processing_configuration_id"),
        )
        all_peaks.extend(peaks)
        profiles.append(profile)
    return all_peaks, profiles
