"""Compare candidate preprocessing settings on synthetic and real profiles."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.modules.diffraction_intelligence.angular_grid import harmonise_profile
from app.modules.diffraction_intelligence.baseline_correction import correct_asls_baseline
from app.modules.diffraction_intelligence.noise_reduction import smooth_savgol
from app.modules.diffraction_intelligence.normalisation import normalise_intensity
from app.services.waxs_loader import load_waxs_profile


DATA_DIR = ROOT / "data/raw/waxs/extracted/WAXS"
METADATA_FILE = ROOT / "data/raw/waxs/extracted/Data_supplement_file.xlsx"
TARGET = np.linspace(5.0, 63.9, 690)
OUTPUT = ROOT / "data/interim/diffraction/preprocessing_comparison.json"
REPORT = ROOT / "data/reports/diffraction_preprocessing_report.md"
FIGURE = ROOT / "data/reports/diffraction_preprocessing_comparison.png"


def _peak_metrics(axis: np.ndarray, values: np.ndarray, center: float) -> dict:
    """Measure a known synthetic peak in a fixed window; not a peak finder."""
    keep = np.abs(axis - center) <= 1.0
    x = axis[keep]
    y = values[keep]
    peak = int(np.argmax(y))
    half = y[peak] / 2.0
    lefts = np.flatnonzero(y[:peak] <= half)
    rights = np.flatnonzero(y[peak + 1:] <= half)
    width = None
    if lefts.size and rights.size:
        left = int(lefts[-1])
        right = peak + 1 + int(rights[0])
        xl = x[left] + (half - y[left]) * (x[left + 1] - x[left]) / (y[left + 1] - y[left])
        xr = x[right - 1] + (half - y[right - 1]) * (x[right] - x[right - 1]) / (y[right] - y[right - 1])
        width = float(xr - xl)
    return {"position": float(x[peak]), "height": float(y[peak]), "fwhm": width}


def _evaluate_synthetic() -> dict:
    x = TARGET
    scaled = (x - x.mean()) / (np.ptp(x) / 2)
    truth_baseline = 4.0 + 0.8 * scaled + 0.35 * scaled**2
    truth_peaks = (
        3.0 * np.exp(-0.5 * ((x - 12.345) / 0.16) ** 2)
        + 1.8 * np.exp(-0.5 * ((x - 24.678) / 0.26) ** 2)
    )
    noisy = truth_baseline + truth_peaks + np.random.default_rng(2026).normal(0, 0.035, x.size)

    baseline_scores = {}
    for lam in (1e4, 1e5, 1e6):
        baseline, corrected = correct_asls_baseline(noisy, lam=lam, asymmetry=0.01, iterations=10)
        baseline_scores[str(lam)] = {
            "baseline_rmse": float(np.sqrt(np.mean((baseline - truth_baseline) ** 2))),
            "negative_corrected_fraction": float(np.mean(corrected < 0)),
        }

    baseline, corrected = correct_asls_baseline(noisy, lam=1e5, asymmetry=0.01, iterations=10)
    clean_signal = truth_peaks
    unsmoothed_rmse = float(np.sqrt(np.mean((corrected - clean_signal) ** 2)))
    smoothing_scores = {}
    for window in (5, 7, 9):
        smoothed = smooth_savgol(corrected, window_length=window, polynomial_order=2)
        peaks = {}
        for center, sigma in ((12.345, 0.16), (24.678, 0.26)):
            metric = _peak_metrics(x, smoothed, center)
            expected_width = float(2 * np.sqrt(2 * np.log(2)) * sigma)
            peaks[str(center)] = {
                "expected_position": center,
                "position_error": abs(metric["position"] - center),
                "expected_fwhm": expected_width,
                "fwhm_error": abs(metric["fwhm"] - expected_width) if metric["fwhm"] is not None else None,
                "peak_height_ratio": metric["height"] / float(np.max(clean_signal[np.abs(x - center) <= 1.0])),
            }
        smoothing_scores[str(window)] = {
            "rmse_to_clean_peaks": float(np.sqrt(np.mean((smoothed - clean_signal) ** 2))),
            "peaks": peaks,
        }

    source_x = np.arange(0.12, 64.0, 0.0855)
    source_y = (
        np.exp(-0.5 * ((source_x - 12.345) / 0.16) ** 2)
        + 0.7 * np.exp(-0.5 * ((source_x - 24.678) / 0.26) ** 2)
    )
    profile = pd.DataFrame({"two_theta": source_x, "intensity": source_y})
    interpolation_scores = {}
    for method in ("linear", "pchip"):
        aligned = harmonise_profile(profile, x, method=method)
        interpolation_scores[method] = {}
        for center, sigma in ((12.345, 0.16), (24.678, 0.26)):
            metric = _peak_metrics(x, aligned["intensity"].to_numpy(), center)
            expected_width = float(2 * np.sqrt(2 * np.log(2)) * sigma)
            interpolation_scores[method][str(center)] = {
                "position_error": abs(metric["position"] - center),
                "fwhm_error": abs(metric["fwhm"] - expected_width) if metric["fwhm"] is not None else None,
            }
    return {
        "baseline_parameters": baseline_scores,
        "smoothing_windows": smoothing_scores,
        "unsmoothed_rmse_to_clean_peaks": unsmoothed_rmse,
        "interpolation_peak_metrics": interpolation_scores,
        "noise_standard_deviation": 0.035,
        "description": "Two analytic Gaussian peaks over a known quadratic background, with deterministic seeded Gaussian noise.",
    }


def _evaluate_real_and_make_figure() -> dict:
    metadata = pd.read_excel(METADATA_FILE).sort_values("Number")
    representatives = []
    for label in ("FDG_gypsum", "Natural_gypsum", "RC_gypsum", "Stucco", "Fibre_cement"):
        rows = metadata.loc[metadata["Base Material"] == label]
        if not rows.empty:
            representatives.append((str(rows.iloc[0]["Sample_ID"]), label))

    curves = {}
    smoothing = {"5": [], "7": [], "9": []}
    baseline_sensitivity = {"1e4": [], "1e5": [], "1e6": []}
    for sample_id, label in representatives:
        raw = load_waxs_profile(DATA_DIR / sample_id)
        aligned = harmonise_profile(raw, TARGET, method="linear")
        y = aligned["intensity"].to_numpy()
        baselines = {}
        for key, lam in (("1e4", 1e4), ("1e5", 1e5), ("1e6", 1e6)):
            candidate, corrected_candidate = correct_asls_baseline(y, lam=lam, asymmetry=0.01, iterations=10)
            baselines[key] = candidate
            baseline_sensitivity[key].append(float(np.mean(corrected_candidate < 0)))
        baseline = baselines["1e5"]
        corrected = y - baseline
        smooth_curves = {}
        second_before = float(np.sqrt(np.mean(np.diff(corrected, n=2) ** 2)))
        for window in (5, 7, 9):
            smoothed = smooth_savgol(corrected, window_length=window, polynomial_order=2)
            smooth_curves[str(window)] = smoothed
            second_after = float(np.sqrt(np.mean(np.diff(smoothed, n=2) ** 2)))
            smoothing[str(window)].append({
                "roughness_ratio": second_after / second_before if second_before else 0.0,
                "distortion_over_std": float(np.sqrt(np.mean((smoothed - corrected) ** 2)) / np.std(corrected)) if np.std(corrected) else 0.0,
            })
        curves[sample_id] = {
            "material": label,
            "raw_x": raw["two_theta"].to_numpy(),
            "raw_y": raw["intensity"].to_numpy(),
            "x": TARGET,
            "aligned_y": y,
            "baseline": baseline,
            "corrected": corrected,
            "smoothed": smooth_curves["5"],
            "area": normalise_intensity(smooth_curves["5"], axis=TARGET, method="area"),
            "maximum": normalise_intensity(smooth_curves["5"], method="maximum"),
        }

    fig, axes = plt.subplots(len(curves), 3, figsize=(16, max(15, 3.4 * len(curves))), squeeze=False)
    for row, (sample_id, curve) in enumerate(curves.items()):
        axes[row, 0].plot(curve["raw_x"], curve["raw_y"], lw=0.8, label="Raw, native grid")
        axes[row, 0].plot(curve["x"], curve["baseline"], lw=1.0, label="AsLS baseline")
        axes[row, 0].set_title(f"{sample_id} / {curve['material']} · raw + baseline")
        axes[row, 1].plot(curve["x"], curve["corrected"], lw=0.8, label="Corrected")
        axes[row, 1].plot(curve["x"], curve["smoothed"], lw=1.0, label="SG window 5")
        axes[row, 1].set_title("Corrected and smoothed")
        axes[row, 2].plot(curve["x"], curve["area"], lw=0.9, label="Area normalised")
        axes[row, 2].plot(curve["x"], curve["maximum"], lw=0.8, alpha=0.8, label="Max normalised")
        axes[row, 2].set_title("Normalised representations")
        for column in range(3):
            axes[row, column].grid(alpha=0.2)
            axes[row, column].set_xlabel("2θ (degrees)")
            axes[row, column].legend(fontsize=8)
        axes[row, 0].set_ylabel("Intensity (a.u.)")
        axes[row, 1].set_ylabel("Intensity (a.u.)")
        axes[row, 2].set_ylabel("Normalised intensity")
    fig.suptitle("WAXS preprocessing comparison — representative profiles")
    fig.tight_layout(rect=(0, 0, 1, 0.99))
    FIGURE.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURE, dpi=160, bbox_inches="tight")
    plt.close(fig)

    return {
        "representatives": [{"Sample_ID": sample_id, "Base Material": label} for sample_id, label in representatives],
        "selection_rule": "Lowest Number record for each available material in FDG_gypsum, Natural_gypsum, RC_gypsum, Stucco, Fibre_cement; illustrative profiles only.",
        "smoothing": {
            window: {
                "median_second_difference_rms_ratio": float(np.median([item["roughness_ratio"] for item in values])),
                "median_distortion_over_corrected_std": float(np.median([item["distortion_over_std"] for item in values])),
                "per_profile": values,
            }
            for window, values in smoothing.items()
        },
        "baseline_sensitivity_median_negative_fraction": {
            key: float(np.median(values)) for key, values in baseline_sensitivity.items()
        },
        "roughness_note": "Second-difference reduction is only a roughness proxy; real profiles have no clean signal reference.",
    }


def _write_report(synthetic: dict, real: dict, harmonisation: dict, grids: dict) -> None:
    lines = [
        "# Diffraction preprocessing comparison",
        "",
        "This report evaluates grid harmonisation, AsLS background correction, Savitzky–Golay smoothing, and intensity normalisation. No phase identification or model training is performed.",
        "",
        "## Angular grid and harmonisation",
        "",
        f"All {grids['profile_count']} profiles form {grids['unique_grid_count']} native grids, each with 750 points. There are no duplicate angular positions or large gaps (>1.5× profile median step). The shared measured interval is {grids['profile_summary']['shared_intersection'][0]:.6f}°–{grids['profile_summary']['shared_intersection'][1]:.3f}° 2θ.",
        "",
        "The shared target is 690 evenly spaced points over 5.0°–63.9° 2θ (0.085486° per step), close to the observed median 0.085500°. All profiles cover it. The lower bound omits the reported beam-stop artifact region; the upper bound stays within the narrowest observed range.",
        f"Linear and PCHIP each harmonised {harmonisation['linear']['harmonised_count']} profiles with {harmonisation['linear']['excluded_count']} exclusions. PCHIP-versus-linear median RMSE was {harmonisation['pchip_minus_linear_comparison']['normalized_rmse_by_profile_std_median']:.2%} and p95 {harmonisation['pchip_minus_linear_comparison']['normalized_rmse_by_profile_std_p95']:.2%} of profile standard deviation. This difference is not an error estimate. Linear is the reproducible default; PCHIP remains selectable. Native-grid processing remains available.",
        "",
        "The separate published WAXS modelling study reports interpolation to 692 points over this interval. ASH2MATERIAL instead uses a spacing derived from the archive's measured median and does not force 692 points. The archive-versus-descriptor discrepancy remains documented in `DATASET_AUDIT.md`.",
        "",
        "## Background correction",
        "",
        "AsLS returns the estimated baseline and corrected intensity separately; it does not clip corrected negatives. A known quadratic baseline with two synthetic Gaussian peaks and seeded noise gave:",
        "",
        "| λ | Baseline RMSE (a.u.) | Corrected negative fraction |\n|---:|---:|---:|",
    ]
    for lam, metrics in synthetic["baseline_parameters"].items():
        lines.append(f"| {lam} | {metrics['baseline_rmse']:.6f} | {metrics['negative_corrected_fraction']:.2%} |")
    lines.extend([
        "",
        "λ=10⁵, p=0.01, 10 iterations is the selected starting configuration because it had the lowest synthetic baseline RMSE among these candidates. On representative real profiles, the median fraction below zero was "
        + ", ".join(f"λ={key}: {value:.2%}" for key, value in real["baseline_sensitivity_median_negative_fraction"].items())
        + ". Real profiles have no known baseline truth. The source already documents instrument-side PEEK background correction, so this extra AsLS step remains configurable and should not be interpreted as uniquely correct.",
        "",
        "A second baseline estimator was not added: the source profiles are documented as background corrected at acquisition, and no reference baseline supports selecting another estimator without additional assumptions.",
        "",
        "## Noise reduction",
        "",
        "Savitzky–Golay polynomial order 2 was compared at window lengths 5, 7, and 9. The synthetic metrics use the known clean peak signal; real-profile roughness is the RMS second difference and is not a direct noise estimate.",
        "",
        "| Window | Synthetic RMSE to clean peaks | Median real roughness ratio | Median alteration / corrected SD |\n|---:|---:|---:|---:|",
    ])
    lines.append(f"| none | {synthetic['unsmoothed_rmse_to_clean_peaks']:.6f} | — | 0.0000 |")
    for window in ("5", "7", "9"):
        values = real["smoothing"][window]
        lines.append(
            f"| {window} | {synthetic['smoothing_windows'][window]['rmse_to_clean_peaks']:.6f} | "
            f"{values['median_second_difference_rms_ratio']:.4f} | {values['median_distortion_over_corrected_std']:.4f} |"
        )
    lines.extend([
        "",
        "Window 5 is the conservative selected setting: it spans about 0.34° on the target grid and gives the least alteration among these tested windows while reducing synthetic noise. Wider windows produce more smoothing and more real-profile alteration. Synthetic position, width, and relative-height changes are reported in `preprocessing_comparison.json`.",
        "",
        "## Normalisation",
        "",
        "Maximum normalisation sets the maximum to one. Area normalisation divides by the trapezoidal integral against 2θ. Area is selected for the full pipeline because it is less sensitive to a single extreme channel; both outputs remain available. Max-normalised output is dimensionless; area-normalised intensity has inverse-degree units. Neither result is phase abundance. Zero or nonpositive denominators raise a validation error.",
        "",
        "## Real-profile comparison",
        "",
        "The figure shows the lowest-Number profile for each available `FDG_gypsum`, `Natural_gypsum`, `RC_gypsum`, `Stucco`, and `Fibre_cement` label. These are illustrative comparisons, not a validation sample or phase labels.",
        "",
        "![Preprocessing comparison](diffraction_preprocessing_comparison.png)",
        "",
        "## Provenance outputs",
        "",
        "- `data/interim/diffraction/angular_grid_characterisation.json`: all 34 native grids and per-profile membership/statistics.",
        "- `data/interim/diffraction/grid_harmonisation.json`: linear/PCHIP full-archive comparison and explicit exclusions.",
        "- `data/interim/diffraction/preprocessing_comparison.json`: synthetic peak/background metrics and representative-real comparisons.",
        "- `data/interim/diffraction/processing_metadata.json`: run configuration, its SHA-256 ID, dataset DOI/archive checksum, and per-Sample_ID source references, target coverage, processing status, and configuration references.",
        "- `data/interim/diffraction/exclusion_report.json`: per-Sample_ID failure reasons; zero exclusions in this run.",
        "- `data/processed/diffraction/processed_profiles/Sample_N.npz`: per-sample original arrays plus harmonised raw intensity, estimated baseline, corrected, smoothed, and area-normalised outputs.",
        "",
        "Raw profiles are not modified. No samples were excluded in grid harmonisation. No mineral identity, phase percentage, chemical composition, α-HH conversion, yield, or product quality is inferred.",
    ])
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    for required in (DATA_DIR, METADATA_FILE, ROOT / "data/interim/diffraction/angular_grid_characterisation.json", ROOT / "data/interim/diffraction/grid_harmonisation.json"):
        if not required.exists():
            raise SystemExit("Run dataset inspection, grid characterisation, and harmonisation evaluation first.")
    grids = json.loads((ROOT / "data/interim/diffraction/angular_grid_characterisation.json").read_text(encoding="utf-8"))
    harmonisation = json.loads((ROOT / "data/interim/diffraction/grid_harmonisation.json").read_text(encoding="utf-8"))
    synthetic = _evaluate_synthetic()
    real = _evaluate_real_and_make_figure()
    result = {
        "synthetic_evaluation": synthetic,
        "representative_real_profiles": real,
        "normalisation": {"methods": ["maximum", "area"], "phase_abundance": False},
        "recommended_starting_configuration": {
            "target_grid": {"start": 5.0, "end": 63.9, "points": 690},
            "interpolation": "linear",
            "baseline": {"method": "AsLS", "lambda": 1e5, "asymmetry": 0.01, "iterations": 10},
            "smoothing": {"method": "Savitzky-Golay", "window_length": 5, "polynomial_order": 2},
            "normalisation": "area",
        },
        "source_profiles_modified": False,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    _write_report(synthetic, real, harmonisation, grids)
    print(f"Wrote {OUTPUT}")
    print(f"Wrote {REPORT}")
    print(f"Wrote {FIGURE}")


if __name__ == "__main__":
    main()
