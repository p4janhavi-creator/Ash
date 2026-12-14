"""Validation utilities for peak detection; synthetic metrics are not real accuracy."""

from __future__ import annotations

from typing import Any, Iterable

import numpy as np

from app.modules.diffraction_intelligence.peak_detection import PeakDetectionConfig, detect_peaks


def synthetic_profile(
    two_theta,
    peaks: Iterable[dict[str, float]],
    *,
    background: str = "linear",
    noise_sd: float = 0.0,
    seed: int = 0,
) -> np.ndarray:
    """Generate Gaussian peaks on a linear or gently curved background."""
    x = np.asarray(two_theta, dtype=float)
    if x.ndim != 1 or x.size < 3 or not np.isfinite(x).all() or np.any(np.diff(x) <= 0):
        raise ValueError("two_theta must be a finite strictly increasing vector")
    if background == "linear":
        y = 0.05 + 0.001 * (x - x[0])
    elif background == "curved":
        span = x[-1] - x[0]
        y = 0.05 + 0.03 * ((x - x[0]) / span) ** 2
    elif background == "none":
        y = np.zeros_like(x)
    else:
        raise ValueError("background must be linear, curved, or none")
    for peak in peaks:
        centre, amplitude, fwhm = peak["position"], peak["amplitude"], peak["fwhm"]
        if amplitude <= 0 or fwhm <= 0:
            raise ValueError("synthetic peak amplitude and FWHM must be positive")
        sigma = fwhm / (2 * np.sqrt(2 * np.log(2)))
        y += amplitude * np.exp(-0.5 * ((x - centre) / sigma) ** 2)
    if noise_sd < 0:
        raise ValueError("noise_sd must be non-negative")
    if noise_sd:
        y += np.random.default_rng(seed).normal(0, noise_sd, size=x.size)
    return y


def evaluate_synthetic_profile(
    two_theta,
    intensity,
    known_peaks: Iterable[dict[str, float]],
    *,
    config: PeakDetectionConfig,
    sample_id: str = "synthetic",
    position_tolerance_deg: float = 0.15,
) -> dict[str, Any]:
    """Greedy one-to-one matching and position/width/precision/recall metrics."""
    truth = list(known_peaks)
    result = detect_peaks(two_theta, intensity, sample_id=sample_id, config=config)
    candidates = []
    for ti, target in enumerate(truth):
        for di, detected in enumerate(result["peaks"]):
            error = abs(target["position"] - detected["two_theta"])
            if error <= position_tolerance_deg:
                candidates.append((error, ti, di))
    matches, used_truth, used_detection = [], set(), set()
    for error, ti, di in sorted(candidates):
        if ti not in used_truth and di not in used_detection:
            matches.append((ti, di, error))
            used_truth.add(ti); used_detection.add(di)
    position_errors = [m[2] for m in matches]
    width_errors = [abs(truth[ti]["fwhm"] - result["peaks"][di]["width_degrees"]) for ti, di, _ in matches]
    tp = len(matches)
    return {
        "Sample_ID": sample_id, "truth_peak_count": len(truth), "detected_peak_count": result["peak_count"],
        "matched_peak_count": tp,
        "precision": tp / result["peak_count"] if result["peak_count"] else (1.0 if not truth else 0.0),
        "recall": tp / len(truth) if truth else (1.0 if not result["peak_count"] else 0.0),
        "mean_absolute_position_error_deg": float(np.mean(position_errors)) if position_errors else None,
        "maximum_position_error_deg": float(np.max(position_errors)) if position_errors else None,
        "mean_absolute_width_error_deg": float(np.mean(width_errors)) if width_errors else None,
        "configuration": config.to_dict(), "result_type": "synthetic_algorithm_validation",
        "real_world_accuracy_claim": False,
    }
