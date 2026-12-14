"""Run the coordinated service and publish reports without inventing references."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.integrate import trapezoid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.modules.diffraction_intelligence.confidence import report_identification
from app.modules.diffraction_intelligence.diffraction_intelligence_service import DiffractionIntelligenceService
from app.modules.diffraction_intelligence.mixture_analysis import fit_reference_mixtures
from app.modules.diffraction_intelligence.reference_matching import MatchOptions, RadiationCompatibilityError, match_reference
from app.modules.diffraction_intelligence.reference_registry import ReferenceRegistry
from app.modules.diffraction_intelligence.reference_schemas import RadiationMetadata
from tests.fixtures.synthetic_reference_fixtures import synthetic_observation, synthetic_reference

ROOT = Path(__file__).resolve().parents[1]


def synthetic_evaluation():
    rad = RadiationMetadata(radiation_id="fixture-Cu-Ka", wavelength_angstrom=1.5406)
    true_ref = synthetic_reference("synthetic:phase-A", "Synthetic phase A", [12, 20, 34, 49], [1, .7, .9, .5])
    decoy = synthetic_reference("synthetic:phase-B", "Synthetic phase B", [14, 23, 37, 53], [1, .7, .9, .5])
    x, y, peaks = synthetic_observation(true_ref, shift=.08, noise_sd=.001, seed=3)
    ranked = sorted([match_reference(x, y, peaks, ref, observed_radiation=rad,
                                     options=MatchOptions(calibration_offset_deg=.08))
                     for ref in (decoy, true_ref)], key=lambda r: r["candidate_match_score"], reverse=True)
    match_case = {"case": "ranking_noise_shift", "expected_top_reference": true_ref.reference_id,
                  "observed_top_reference": ranked[0]["reference_id"], "ranking_correct": ranked[0]["reference_id"] == true_ref.reference_id,
                  "top_score": ranked[0]["candidate_match_score"], "score_is_probability": False,
                  "matched_peak_count": len(ranked[0]["matched_reference_peaks"]),
                  "reference_coverage": ranked[0]["reference_coverage"]}

    close_ref = synthetic_reference("synthetic:overlap", "Synthetic overlapping peaks", [30, 30.2, 45], width=.35)
    ox, oy, op = synthetic_observation(close_ref)
    overlap = match_reference(ox, oy, op, close_ref, observed_radiation=rad)

    missing_ref = synthetic_reference("synthetic:missing", "Synthetic missing-peak phase", [15, 30, 45])
    mx = np.asarray(missing_ref.two_theta_deg)
    my = np.asarray(synthetic_reference("synthetic:partial-observation", "Synthetic partial observation", [15, 45]).intensity)
    missing_match = match_reference(mx, my, [
        {"peak_id": 1, "two_theta": 15.0, "height": 1.0},
        {"peak_id": 2, "two_theta": 45.0, "height": 1.0}], missing_ref, observed_radiation=rad)
    unrelated = match_reference(x, y, peaks, decoy, observed_radiation=rad,
                                options=MatchOptions(calibration_offset_deg=.08))
    no_match_result = report_identification([unrelated], sample_id="synthetic-no-match")
    duplicate = synthetic_reference("synthetic:phase-A-copy", "Synthetic phase A copy", [12, 20, 34, 49], [1, .7, .9, .5])
    duplicate_candidate = match_reference(x, y, peaks, duplicate, observed_radiation=rad,
                                          options=MatchOptions(calibration_offset_deg=.08))
    ambiguous_result = report_identification([ranked[0], duplicate_candidate], sample_id="synthetic-ambiguous")
    incompatible_rejected = False
    try:
        impossible = RadiationMetadata(radiation_id="fixture-impossible", wavelength_angstrom=100.0)
        match_reference(x, y, peaks, true_ref, observed_radiation=impossible)
    except RadiationCompatibilityError:
        incompatible_rejected = True

    a = synthetic_reference("synthetic:mix-A", "Synthetic mixture A", [12, 22, 33], [1, .7, .8])
    b = synthetic_reference("synthetic:mix-B", "Synthetic mixture B", [18, 40, 52], [1, .6, .9])
    xa = np.asarray(a.two_theta_deg); xb = np.asarray(b.two_theta_deg)
    ya = np.clip(np.asarray(a.intensity) - min(a.intensity), 0, None)
    yb = np.clip(np.asarray(b.intensity) - min(b.intensity), 0, None)
    ya /= trapezoid(ya, xa); yb /= trapezoid(yb, xb)
    mix = .35 * ya + .65 * yb
    mixture_result = fit_reference_mixtures(xa, mix, [a, b], observed_radiation=rad,
                                             options=MatchOptions(instrument_resolution_deg=0.0))
    return {
        "data_type": "synthetic_reference_evaluation", "synthetic_only": True,
        "not_real_mineral_reference_data": True,
        "ranking_case": match_case,
        "overlap_case": {"expected_reference": close_ref.reference_id,
                         "matched_reference_peaks": len(overlap["matched_reference_peaks"]),
                         "reference_peak_count": overlap["reference_peak_count"],
                         "reference_coverage": overlap["reference_coverage"]},
        "missing_peak_case": {"reference_peak_count": missing_match["reference_peak_count"],
                              "matched_reference_peak_count": missing_match["matched_reference_peak_count"],
                              "reference_coverage": missing_match["reference_coverage"]},
        "radiation_case": {"incompatible_radiation_rejected": incompatible_rejected},
        "ambiguous_case": {"identification_category": ambiguous_result["identification_category"],
                            "candidate_count": len(ambiguous_result["competing_candidates"]) + 1},
        "no_match_case": {"identification_category": no_match_result["identification_category"],
                           "score_is_probability": False},
        "mixture_case": {"selected_references": mixture_result["selected_references"],
                         "known_weights": {a.reference_id: .35, b.reference_id: .65},
                         "model_estimate_weights": mixture_result["model_estimate_weights"],
                         "relative_l2_residual": mixture_result["residual"]["relative_l2"],
                         "weights_are_phase_percentages": False},
        "interpretation": "Synthetic fixtures validate software behavior only; they are not acquired references or evidence of experimental mineral identification accuracy.",
    }


def main():
    references_path = ROOT / "data/references/mineral_reference_registry.json"
    outputs = ROOT / "data/processed/diffraction_intelligence"
    reports = ROOT / "data/reports"
    outputs.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)
    if not references_path.exists():
        ReferenceRegistry().save(references_path)
    registry = ReferenceRegistry.load(references_path)
    service = DiffractionIntelligenceService(registry)
    profiles = ROOT / "data/processed/diffraction/processed_profiles"
    metadata = json.loads((ROOT / "data/interim/diffraction/processing_metadata.json").read_text(encoding="utf-8"))
    identification_rows, mixture_rows = [], []
    peak_counts = []
    for path in sorted(profiles.glob("*.npz"), key=lambda p: int(p.stem.split("_")[-1])):
        result = service.analyze_npz(path)
        peak_counts.append(result["peak_detection"]["peak_count"])
        identification_rows.append({
            "Sample_ID": result["Sample_ID"], "source_reference": result["source_reference"],
            "processing_configuration_id": result["processing_configuration_id"],
            "observed_radiation": None, "identification": result["identification"],
            "ranked_reference_candidates": [], "peak_count": result["peak_detection"]["peak_count"],
        })
        mixture_rows.append({"Sample_ID": result["Sample_ID"], "source_reference": result["source_reference"],
                             "processing_configuration_id": result["processing_configuration_id"],
                             "mixture_analysis": result["mixture_analysis"]})
    ids_payload = {"data_type": "mineral_identification_results", "dataset_profile_count": len(identification_rows),
                   "reference_pattern_count": len(registry.patterns),
                   "processing_configuration_id": metadata["processing_configuration_id"],
                   "observed_radiation_available": False,
                   "results": identification_rows,
                   "notice": "No real mineral references are currently registered and sample radiation was not supplied; every sample is insufficient evidence and matching was not attempted."}
    mixtures_payload = {"data_type": "mixture_analysis_results", "dataset_profile_count": len(mixture_rows),
                        "reference_pattern_count": len(registry.patterns), "results": mixture_rows,
                        "notice": "No references are registered; no mixture fits or phase percentages were produced."}
    (outputs / "mineral_identification_results.json").write_text(json.dumps(ids_payload, indent=2), encoding="utf-8")
    (outputs / "mixture_analysis_results.json").write_text(json.dumps(mixtures_payload, indent=2), encoding="utf-8")
    eval_result = synthetic_evaluation()
    (outputs / "synthetic_reference_evaluation.json").write_text(json.dumps(eval_result, indent=2), encoding="utf-8")
    (reports / "mineral_reference_report.md").write_text(f"""# Mineral reference intelligence report

## Registry state

The registry contains {len(registry.metadata)} mineral metadata records, {len(registry.structures)} crystallographic structures and {len(registry.patterns)} experimental or calculated diffraction patterns. **No real mineral references have been acquired or registered.** The empty registry is a valid inventory state, not a diffraction pattern. The registry schema records data type, radiation, source URI/record, retrieval method, licence and checksum for every pattern.

Reference ingestion validates explicit data type, monotonic finite 2θ axes, aligned non-empty intensity arrays, non-zero signal, radiation metadata and provenance. Experimental observations and calculated patterns remain distinct. Synthetic references are labelled `synthetic_fixture` and are kept in tests only.

## Dataset result

Processed profiles inspected: {len(identification_rows)}. Sample radiation metadata was unavailable to this service invocation, so reference matching was not attempted and all outputs state “Insufficient evidence.” No mineral names or phase estimates were assigned. Per-sample IDs, source paths and processing configuration IDs are preserved in `data/processed/diffraction_intelligence/mineral_identification_results.json`.

Synthetic fixture results are isolated in `synthetic_reference_evaluation.json`; they validate code paths and are not experimental mineral reference data.
""", encoding="utf-8")
    (reports / "diffraction_intelligence_report.md").write_text(f"""# Diffraction intelligence service report

## Coordinated pipeline

The service composes the existing peak detector and feature extractor with the reference registry, radiation-aware pattern matcher, NNLS mixture fitter and heuristic confidence reporter. Existing Milestone 2 interfaces remain unchanged. It loads the stored NPZ axis, selected intensity layer, source reference and processing configuration ID.

## Current dataset status

- Processed profiles loaded: {len(identification_rows)}
- Peak counts recomputed by service: mean {float(np.mean(peak_counts)):.2f}, range {min(peak_counts)}–{max(peak_counts)}
- Registered real diffraction references: {len(registry.patterns)}
- Matching attempts: 0 because observed radiation was not supplied
- Mineral identifications and mixture fits: none; outputs use “Insufficient evidence” / “no_reference_candidates.”

## Synthetic verification

Synthetic checks: correct ranking under noise and angular shift={eval_result['ranking_case']['ranking_correct']}; overlapping peaks retained as algorithmic features={eval_result['overlap_case']['reference_peak_count']}; missing-reference-peak coverage={eval_result['missing_peak_case']['reference_coverage']:.3f}; incompatible radiation rejected={eval_result['radiation_case']['incompatible_radiation_rejected']}; duplicate matches classified as `{eval_result['ambiguous_case']['identification_category']}`; unrelated profile classified as `{eval_result['no_match_case']['identification_category']}`. Synthetic mixture selected references: {', '.join(eval_result['mixture_case']['selected_references'])}; known model weights {eval_result['mixture_case']['known_weights']}; fitted model weights {eval_result['mixture_case']['model_estimate_weights']}; relative L2 residual {eval_result['mixture_case']['relative_l2_residual']:.4f}. These model weights are not experimentally validated percentages.

## Scientific limitations and integration readiness

Radiation compatibility uses first-order Bragg conversion only for known monochromatic lines. Multi-line or unspecified conditions are rejected or matching is skipped. Angular tolerance includes the requested tolerance, half the instrument resolution and calibration uncertainty. Background is estimated with a local percentile filter, instrument resolution with Gaussian broadening, and intensity comparison remains sensitive to preferred orientation, absorption and specimen preparation. Peak overlap can reduce coverage. Confidence categories use heuristic uncalibrated scores, never probabilities. NNLS estimates depend on library completeness and pattern scaling; they are not phase fractions.

The infrastructure is ready for a reviewed, licensed reference library and verified acquisition radiation metadata. No real reference was fabricated or inferred from the feedstock label workbook.
""", encoding="utf-8")
    print(json.dumps({"profiles": len(identification_rows), "references": len(registry.patterns),
                      "synthetic_ranking_correct": eval_result["ranking_case"]["ranking_correct"],
                      "mixture_weights": eval_result["mixture_case"]["model_estimate_weights"]}, indent=2))


if __name__ == "__main__":
    main()
