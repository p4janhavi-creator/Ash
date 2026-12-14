"""Explicitly synthetic, test-only reference pattern factory; not real mineral data."""

from __future__ import annotations

import numpy as np

from app.modules.diffraction_intelligence.reference_schemas import (
    CalculatedDiffractionPattern,
    RadiationMetadata,
    ReferenceProvenance,
)


def synthetic_reference(reference_id, mineral_name, peak_positions, amplitudes=None, *, wavelength=1.5406, width=.22):
    axis = np.linspace(5, 65, 1201)
    amplitudes = amplitudes or [1.0] * len(peak_positions)
    intensity = np.full_like(axis, .01)
    sigma = width / (2 * np.sqrt(2 * np.log(2)))
    for position, amplitude in zip(peak_positions, amplitudes):
        intensity += amplitude * np.exp(-0.5 * ((axis - position) / sigma) ** 2)
    return CalculatedDiffractionPattern(
        data_type="calculated_pattern", reference_id=reference_id, pattern_id=f"{reference_id}:synthetic-pattern",
        mineral_name=mineral_name, two_theta_deg=tuple(axis), intensity=tuple(intensity),
        radiation=RadiationMetadata(radiation_id="synthetic-monochromatic", wavelength_angstrom=wavelength),
        provenance=ReferenceProvenance(source_name="unit-test synthetic fixture", license_name="test-only",
                                       retrieval_method="deterministic fixture generator",
                                       notes="Not a measured or acquired mineral reference."),
        synthetic_fixture=True, calculation_method="Gaussian test fixture",
        radiation_model="single-wavelength Bragg test fixture")


def synthetic_observation(pattern, *, shift=0.0, noise_sd=0.0, seed=0):
    x = np.asarray(pattern.two_theta_deg) + shift
    y = np.asarray(pattern.intensity).copy()
    if noise_sd:
        y += np.random.default_rng(seed).normal(0, noise_sd, size=y.size)
    peaks = [{"peak_id": i, "peak_index": int(round((p + shift - x[0]) / np.median(np.diff(x)))),
              "two_theta": float(p + shift), "height": float(a)}
             for i, (p, a) in enumerate(zip(_positions_from_pattern(pattern), _amplitudes_from_pattern(pattern)), 1)]
    return x, y, peaks


def _positions_from_pattern(pattern):
    # Fixture intensities are generated around positions encoded in deterministic IDs by tests;
    # compute local maxima from the generated profile to keep this helper generic.
    y = np.asarray(pattern.intensity)
    x = np.asarray(pattern.two_theta_deg)
    from scipy.signal import find_peaks
    ids, _ = find_peaks(y, prominence=np.ptp(y) * .05)
    return x[ids]


def _amplitudes_from_pattern(pattern):
    y = np.asarray(pattern.intensity)
    x = np.asarray(pattern.two_theta_deg)
    from scipy.signal import find_peaks
    ids, _ = find_peaks(y, prominence=np.ptp(y) * .05)
    return y[ids]
