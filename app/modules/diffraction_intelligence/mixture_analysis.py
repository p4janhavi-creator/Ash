"""Exploratory non-negative least-squares combinations of reference patterns."""

from __future__ import annotations

from itertools import combinations
from typing import Any, Iterable

import numpy as np
from scipy.ndimage import gaussian_filter1d, percentile_filter
from scipy.integrate import trapezoid
from scipy.optimize import nnls
from scipy.signal import find_peaks

from app.modules.diffraction_intelligence.reference_matching import (
    MatchOptions,
    ReferencePattern,
    _compatible_reference_axis,
)
from app.modules.diffraction_intelligence.reference_schemas import RadiationMetadata


def _reduce_background(y: np.ndarray, x: np.ndarray, window_deg: float) -> np.ndarray:
    step = float(np.median(np.diff(x)))
    size = max(3, int(round(window_deg / step)))
    if size % 2 == 0:
        size += 1
    baseline = percentile_filter(y, percentile=10, size=size, mode="nearest")
    values = np.clip(y - baseline, 0, None)
    return values


def _basis_pattern(reference: ReferencePattern, x: np.ndarray, radiation: RadiationMetadata,
                   options: MatchOptions) -> np.ndarray:
    ref_x = _compatible_reference_axis(reference, radiation)
    ref_y = np.asarray(reference.intensity, dtype=float)
    inside = (x >= ref_x[0]) & (x <= ref_x[-1])
    values = np.zeros_like(x)
    values[inside] = np.interp(x[inside], ref_x, ref_y)
    values = _reduce_background(values, x, options.baseline_window_deg)
    step = float(np.median(np.diff(x)))
    sigma = options.instrument_resolution_deg / (2.35482 * step)
    if sigma > 0:
        values = gaussian_filter1d(values, sigma=sigma, mode="nearest")
    area = float(trapezoid(values, x))
    if not np.isfinite(area) or area <= 0:
        raise ValueError(f"reference {reference.reference_id} has no usable intensity in observed range")
    return values / area


def fit_reference_mixtures(
    observed_two_theta,
    observed_intensity,
    references: Iterable[ReferencePattern],
    *,
    observed_radiation: RadiationMetadata | None,
    max_phases: int = 3,
    max_candidates: int = 8,
    options: MatchOptions | None = None,
    peak_position_tolerance_deg: float = 0.20,
) -> dict[str, Any]:
    """Search candidate subsets and fit non-negative coefficients with NNLS.

    Subset selection uses a residual-based BIC criterion. Unit-area reference
    patterns yield scale coefficients specific to these input patterns; the
    normalized model weights must not be interpreted as mineral mass/phase
    fractions without validated reference intensities and experimental method.
    """
    x = np.asarray(observed_two_theta, dtype=float)
    y = np.asarray(observed_intensity, dtype=float)
    refs = list(references)
    opts = options or MatchOptions()
    if x.ndim != 1 or y.ndim != 1 or x.size != y.size or x.size < 3:
        raise ValueError("observed axis and intensity must be equal-length vectors")
    if not np.isfinite(x).all() or not np.isfinite(y).all() or np.any(np.diff(x) <= 0):
        raise ValueError("observed profile must be finite with increasing two-theta")
    if not refs:
        return {"data_type": "mixture_analysis", "status": "no_reference_candidates", "selected_references": [],
                "model_estimate_weights": {}, "residual": {"rmse": None, "relative_l2": None},
                "unexplained_peaks": [], "candidate_models": [], "interpretation": "No references available; no mixture fit performed."}
    if observed_radiation is None:
        raise ValueError("observed_radiation is required when fitting references")
    if max_phases < 1 or max_candidates < 1:
        raise ValueError("max_phases and max_candidates must be positive")
    if len({r.reference_id for r in refs}) != len(refs):
        raise ValueError("reference_id values must be unique within mixture candidate set")
    if len(refs) > max_candidates:
        raise ValueError(f"received {len(refs)} references, exceeding max_candidates={max_candidates}")

    observed = _reduce_background(y, x, opts.baseline_window_deg)
    norm = float(np.linalg.norm(observed))
    if norm <= 0:
        return {"data_type": "mixture_analysis", "status": "insufficient_signal", "selected_references": [],
                "model_estimate_weights": {}, "residual": {"rmse": None, "relative_l2": None},
                "unexplained_peaks": [], "candidate_models": [], "interpretation": "Observed profile has no usable positive signal after background reduction."}
    basis = [_basis_pattern(ref, x, observed_radiation, opts) for ref in refs]
    matrix = np.column_stack(basis)
    models = []
    max_k = min(max_phases, len(refs))
    for k in range(1, max_k + 1):
        for indices in combinations(range(len(refs)), k):
            design = matrix[:, indices]
            coefficients, _ = nnls(design, observed)
            fitted = design @ coefficients
            residual = observed - fitted
            rss = max(float(np.dot(residual, residual)), np.finfo(float).tiny)
            n, p = len(observed), int(np.count_nonzero(coefficients > 1e-10))
            bic = n * np.log(rss / n) + p * np.log(n)
            models.append({"indices": indices, "coefficients": coefficients, "fitted": fitted,
                           "residual": residual, "rss": rss, "bic": float(bic), "active_count": p})
    models.sort(key=lambda m: (m["bic"], m["rss"], m["indices"]))
    best = models[0]
    active_local = [i for i, coefficient in enumerate(best["coefficients"]) if coefficient > 1e-10]
    active_indices = [best["indices"][i] for i in active_local]
    selected_refs = [refs[i] for i in active_indices]
    selected_coefficients = best["coefficients"][active_local]
    coefficient_sum = float(np.sum(selected_coefficients))
    weights = {ref.reference_id: float(coefficient / coefficient_sum) if coefficient_sum else 0.0
               for ref, coefficient in zip(selected_refs, selected_coefficients)}
    relative_l2 = float(np.linalg.norm(best["residual"]) / norm)
    residual_scale = float(np.std(best["residual"]))
    peaks, properties = find_peaks(best["residual"], prominence=max(3 * residual_scale, np.finfo(float).eps), distance=1)
    unexplained = []
    converted_reference_positions = [float(p) for ref in selected_refs
                                     for p in _compatible_reference_axis(ref, observed_radiation)
                                     if x[0] <= p <= x[-1]]
    for peak_number, idx in enumerate(peaks):
        position = float(x[idx])
        closest = min((abs(position - p) for p in converted_reference_positions), default=float("inf"))
        if closest > peak_position_tolerance_deg:
            unexplained.append({"two_theta_deg": position,
                                "residual_height": float(best["residual"][idx]),
                                "prominence": float(properties["prominences"][peak_number]),
                                "interpretation": "unexplained positive residual feature; not a phase identification"})
    candidate_models = [{
        "reference_ids": [refs[i].reference_id for i in m["indices"]],
        "active_component_count": m["active_count"], "rss": m["rss"], "bic": m["bic"],
    } for m in models[:min(20, len(models))]]
    return {
        "data_type": "mixture_analysis", "status": "fitted", "selected_references": [r.reference_id for r in selected_refs],
        "selected_reference_names": [r.mineral_name for r in selected_refs],
        "reference_data_types": {r.reference_id: r.data_type for r in selected_refs},
        "synthetic_fixture_references": {r.reference_id: r.synthetic_fixture for r in selected_refs},
        "nnls_coefficients_unit_area_pattern_scale": {r.reference_id: float(c) for r, c in zip(selected_refs, selected_coefficients)},
        "model_estimate_weights": weights,
        "model_weights_are_phase_percentages": False,
        "candidate_models": candidate_models,
        "residual": {"rmse": float(np.sqrt(best["rss"] / len(x))), "relative_l2": relative_l2,
                     "bic": best["bic"], "unexplained_peaks": unexplained},
        "unexplained_peaks": unexplained,
        "interpretation": "NNLS component weights are model estimates for the supplied reference patterns, not experimentally validated mineral percentages.",
        "limitations": ["candidate subset selection depends on supplied reference library and BIC assumptions",
                        "reference intensity and preferred orientation may differ from the specimen",
                        "background, microabsorption, crystallite size and instrument response are only approximated",
                        "overlapping patterns can make component weights non-identifiable"],
    }
