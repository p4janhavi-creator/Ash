"""Radiation-aware, interpretable comparison of observed and reference patterns."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

import numpy as np
from scipy.ndimage import gaussian_filter1d, percentile_filter
from scipy.signal import find_peaks

from app.modules.diffraction_intelligence.reference_schemas import (
    CalculatedDiffractionPattern,
    ExperimentalDiffractionPattern,
    RadiationMetadata,
)


class RadiationCompatibilityError(ValueError):
    """Raised when reference and observation radiation cannot be reconciled."""


ReferencePattern = ExperimentalDiffractionPattern | CalculatedDiffractionPattern


@dataclass(frozen=True)
class MatchOptions:
    """Matching tolerances; angular quantities are in degrees 2θ.

    ``instrument_resolution_deg`` is treated as an approximate FWHM for
    reference broadening and contributes half its value to peak tolerance.
    ``calibration_offset_deg`` is measured-minus-true 2θ and is subtracted
    from the observed axis and peak positions.
    ``noise_smoothing_sigma_samples`` applies a small Gaussian smoothing in
    sample units to reduce high-frequency noise in whole-pattern scoring.
    """
    angular_tolerance_deg: float = 0.15
    instrument_resolution_deg: float = 0.10
    calibration_offset_deg: float = 0.0
    calibration_uncertainty_deg: float = 0.0
    baseline_window_deg: float = 2.0
    peak_prominence_fraction: float = 0.02
    noise_smoothing_sigma_samples: float = 0.5

    def __post_init__(self):
        for name in ("angular_tolerance_deg", "instrument_resolution_deg", "calibration_uncertainty_deg", "baseline_window_deg"):
            val = getattr(self, name)
            if not np.isfinite(val) or val < 0 or (name == "baseline_window_deg" and val == 0):
                raise ValueError(f"{name} must be finite and non-negative (baseline window must be positive)")
        if not np.isfinite(self.calibration_offset_deg):
            raise ValueError("calibration_offset_deg must be finite")
        if not 0 <= self.peak_prominence_fraction <= 1:
            raise ValueError("peak_prominence_fraction must be between zero and one")
        if not np.isfinite(self.noise_smoothing_sigma_samples) or self.noise_smoothing_sigma_samples < 0:
            raise ValueError("noise_smoothing_sigma_samples must be finite and non-negative")


def convert_two_theta_radiation(
    two_theta_deg, source: RadiationMetadata, target: RadiationMetadata
) -> np.ndarray:
    """Convert peak angles by first-order Bragg d-spacing when both lines are known.

    This handles single-wavelength monochromatic patterns only. Multi-line or
    non-monochromatic data must be recalculated from structure or rejected.
    """
    angles = np.asarray(two_theta_deg, dtype=float)
    if not source.monochromatic or not target.monochromatic:
        raise RadiationCompatibilityError("valid wavelength conversion requires monochromatic source and target radiation")
    if not np.isfinite(angles).all() or np.any((angles <= 0) | (angles >= 180)):
        raise RadiationCompatibilityError("reference angles must be finite and strictly between 0 and 180 degrees")
    theta = np.deg2rad(angles / 2.0)
    d_spacing = source.wavelength_angstrom / (2 * np.sin(theta))
    sine_target = target.wavelength_angstrom / (2 * d_spacing)
    if np.any(sine_target > 1):
        raise RadiationCompatibilityError("Bragg conversion yields an angle outside the physical range")
    return np.rad2deg(2 * np.arcsin(np.clip(sine_target, 0, 1)))


def _compatible_reference_axis(pattern: ReferencePattern, observed_radiation: RadiationMetadata) -> np.ndarray:
    source = pattern.radiation
    same_wavelength = np.isclose(source.wavelength_angstrom, observed_radiation.wavelength_angstrom,
                                 rtol=0, atol=source.wavelength_uncertainty_angstrom + observed_radiation.wavelength_uncertainty_angstrom)
    if same_wavelength and source.monochromatic and observed_radiation.monochromatic:
        return np.asarray(pattern.two_theta_deg, dtype=float)
    return convert_two_theta_radiation(pattern.two_theta_deg, source, observed_radiation)


def _baseline_reduced(y: np.ndarray, x: np.ndarray, window_deg: float) -> np.ndarray:
    step = float(np.median(np.diff(x)))
    window = max(3, int(round(window_deg / step)))
    if window % 2 == 0:
        window += 1
    baseline = percentile_filter(y, percentile=10, size=window, mode="nearest")
    corrected = np.clip(y - baseline, 0, None)
    if not np.any(corrected > 0):
        corrected = np.clip(y - np.min(y), 0, None)
    return corrected


def _pattern_similarity(observed_x, observed_y, reference_x, reference_y, options: MatchOptions) -> float:
    lo = max(float(observed_x[0]), float(reference_x[0]))
    hi = min(float(observed_x[-1]), float(reference_x[-1]))
    if hi <= lo:
        return 0.0
    mask = (observed_x >= lo) & (observed_x <= hi)
    x = observed_x[mask]
    if x.size < 3:
        return 0.0
    ref = np.interp(x, reference_x, reference_y)
    obs = observed_y[mask]
    obs_corr = _baseline_reduced(obs, x, options.baseline_window_deg)
    ref_corr = _baseline_reduced(ref, x, options.baseline_window_deg)
    if options.noise_smoothing_sigma_samples > 0:
        obs_corr = gaussian_filter1d(obs_corr, sigma=options.noise_smoothing_sigma_samples, mode="nearest")
    step = float(np.median(np.diff(x)))
    sigma_samples = options.instrument_resolution_deg / (2.35482 * step)
    combined_sigma = float(np.hypot(sigma_samples, options.noise_smoothing_sigma_samples))
    if combined_sigma > 0:
        ref_corr = gaussian_filter1d(ref_corr, sigma=combined_sigma, mode="nearest")
    a = np.linalg.norm(obs_corr)
    b = np.linalg.norm(ref_corr)
    if a == 0 or b == 0:
        return 0.0
    return float(np.clip(np.dot(obs_corr, ref_corr) / (a * b), 0.0, 1.0))


def _peaks_from_pattern(x: np.ndarray, y: np.ndarray, fraction: float) -> list[dict[str, float | int]]:
    corrected = _baseline_reduced(y, x, 2.0)
    if corrected.size < 3 or np.ptp(corrected) <= 0:
        return []
    indices, props = find_peaks(corrected, prominence=max(np.ptp(corrected) * fraction, np.finfo(float).eps), distance=1)
    return [{"peak_index": int(i), "two_theta": float(x[i]), "height": float(corrected[i]),
             "prominence": float(props["prominences"][j])} for j, i in enumerate(indices)]


def match_reference(
    observed_two_theta,
    observed_intensity,
    observed_peaks: Iterable[dict[str, Any]],
    reference: ReferencePattern,
    *,
    observed_radiation: RadiationMetadata,
    options: MatchOptions | None = None,
) -> dict[str, Any]:
    """Score one reference and preserve diagnostics; scores are not probabilities."""
    opts = options or MatchOptions()
    x = np.asarray(observed_two_theta, dtype=float)
    y = np.asarray(observed_intensity, dtype=float)
    if x.ndim != 1 or y.ndim != 1 or x.size != y.size or x.size < 3:
        raise ValueError("observed axis and intensity must be equal-length vectors")
    if not np.isfinite(x).all() or not np.isfinite(y).all() or np.any(np.diff(x) <= 0):
        raise ValueError("observed profile must be finite with increasing two-theta")
    calibrated_x = x - opts.calibration_offset_deg
    reference_x = _compatible_reference_axis(reference, observed_radiation)
    reference_y = np.asarray(reference.intensity, dtype=float)
    if np.any(np.diff(reference_x) <= 0):
        raise RadiationCompatibilityError("radiation conversion did not preserve an increasing angular grid")
    step = float(np.median(np.diff(reference_x)))
    ref_peaks = [p for p in _peaks_from_pattern(reference_x, reference_y, opts.peak_prominence_fraction)
                 if calibrated_x[0] <= p["two_theta"] <= calibrated_x[-1]]
    observed = []
    for p in observed_peaks:
        observed.append({"peak_index": int(p.get("peak_index", p.get("peak_id", len(observed)))),
                         "two_theta": float(p["two_theta"]) - opts.calibration_offset_deg,
                         "height": float(p.get("height", p.get("prominence", 0.0)))})
    tolerance = opts.angular_tolerance_deg + opts.instrument_resolution_deg / 2 + opts.calibration_uncertainty_deg
    differences = np.diff(y)
    noise_sigma_estimate = float(np.median(np.abs(differences - np.median(differences))) /
                                 (0.6744897501960817 * np.sqrt(2.0)))
    candidate_pairs = sorted((abs(o["two_theta"] - r["two_theta"]), oi, ri)
                             for oi, o in enumerate(observed) for ri, r in enumerate(ref_peaks)
                             if abs(o["two_theta"] - r["two_theta"]) <= tolerance)
    used_o, used_r, matches = set(), set(), []
    for error, oi, ri in candidate_pairs:
        if oi not in used_o and ri not in used_r:
            used_o.add(oi); used_r.add(ri)
            matches.append({"observed_peak_index": observed[oi]["peak_index"],
                            "observed_two_theta_deg": observed[oi]["two_theta"],
                            "reference_peak_two_theta_deg": ref_peaks[ri]["two_theta"],
                            "absolute_error_deg": error,
                            "observed_height": observed[oi]["height"],
                            "reference_height": ref_peaks[ri]["height"]})
    coverage = len(used_r) / len(ref_peaks) if ref_peaks else 0.0
    position_similarity = float(np.mean([np.exp(-0.5 * (m["absolute_error_deg"] / tolerance) ** 2)
                                         for m in matches])) if matches and tolerance else (1.0 if matches else 0.0)
    position_component = position_similarity * coverage
    if matches:
        ov = np.asarray([m["observed_height"] for m in matches], dtype=float)
        rv = np.asarray([m["reference_height"] for m in matches], dtype=float)
        denom = np.linalg.norm(ov) * np.linalg.norm(rv)
        intensity_similarity = float(np.dot(ov, rv) / denom) if denom else 0.0
    else:
        intensity_similarity = 0.0
    whole = _pattern_similarity(calibrated_x, y, reference_x, reference_y, opts)
    score = 0.4 * position_component + 0.2 * intensity_similarity + 0.4 * whole
    unmatched = [{"observed_peak_index": p["peak_index"], "two_theta_deg": p["two_theta"]}
                 for i, p in enumerate(observed) if i not in used_o]
    unmatched_reference = [{"two_theta_deg": p["two_theta"], "height": p["height"]}
                           for i, p in enumerate(ref_peaks) if i not in used_r]
    return {
        "data_type": "reference_match_candidate", "reference_id": reference.reference_id,
        "pattern_id": reference.pattern_id, "mineral_name": reference.mineral_name,
        "reference_data_type": reference.data_type, "reference_is_synthetic_fixture": reference.synthetic_fixture,
        "reference_provenance": reference.provenance.model_dump(mode="json"),
        "candidate_match_score": float(score), "score_is_probability": False,
        "matched_reference_peaks": matches, "unmatched_observed_peaks": unmatched,
        "unmatched_reference_peaks": unmatched_reference,
        "reference_peak_count": len(ref_peaks), "matched_reference_peak_count": len(used_r),
        "reference_coverage": coverage, "position_similarity": position_similarity,
        "intensity_similarity": intensity_similarity, "whole_pattern_similarity": whole,
        "effective_angular_tolerance_deg": tolerance,
        "estimated_observed_noise_sigma_intensity_units": noise_sigma_estimate,
        "whole_pattern_noise_smoothing_sigma_samples": opts.noise_smoothing_sigma_samples,
        "intensity_comparison_note": "orientation- and specimen-preparation-sensitive; secondary evidence only",
        "radiation_conversion_applied": not np.array_equal(reference_x, np.asarray(reference.two_theta_deg)),
        "observed_radiation": observed_radiation.model_dump(mode="json"),
        "reference_radiation": reference.radiation.model_dump(mode="json"),
        "calibration_offset_applied_deg": opts.calibration_offset_deg,
        "observed_angular_coverage_deg": [float(calibrated_x[0]), float(calibrated_x[-1])],
        "limitations": ["intensity ratios can shift with preferred orientation and absorption",
                        "background and profile broadening are approximated, not instrument-calibrated",
                        "overlapping peaks can merge and reduce peak-level coverage"],
    }


def rank_references(*args, references: Iterable[ReferencePattern], **kwargs) -> list[dict[str, Any]]:
    """Rank supplied references by descriptive match score, not probability."""
    results = [match_reference(*args, reference=reference, **kwargs) for reference in references]
    return sorted(results, key=lambda item: item["candidate_match_score"], reverse=True)
