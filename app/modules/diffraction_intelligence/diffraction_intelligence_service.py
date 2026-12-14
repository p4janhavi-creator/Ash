"""Coordinator for processed profiles, signal features and optional references."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import numpy as np

from app.modules.diffraction_intelligence.confidence import report_identification
from app.modules.diffraction_intelligence.feature_extraction import extract_features
from app.modules.diffraction_intelligence.mixture_analysis import fit_reference_mixtures
from app.modules.diffraction_intelligence.peak_detection import PeakDetectionConfig, detect_peaks
from app.modules.diffraction_intelligence.reference_matching import (
    MatchOptions,
    RadiationCompatibilityError,
    match_reference,
)
from app.modules.diffraction_intelligence.reference_registry import ReferenceRegistry
from app.modules.diffraction_intelligence.reference_schemas import RadiationMetadata


class DiffractionIntelligenceService:
    """Orchestrate the independent diffraction-intelligence components.

    No wavelength or real mineral reference is assumed. Reference matching
    only runs when both a populated registry and observed radiation metadata
    are explicitly supplied.
    """

    def __init__(self, registry: ReferenceRegistry | None = None, *,
                 peak_config: PeakDetectionConfig | None = None,
                 match_options: MatchOptions | None = None):
        self.registry = registry or ReferenceRegistry()
        self.peak_config = peak_config or PeakDetectionConfig.conservative()
        self.match_options = match_options or MatchOptions()

    @staticmethod
    def load_processed_profile(path: str | Path, *, intensity_key: str = "normalised_intensity") -> dict[str, Any]:
        """Load one preserved NPZ profile without unpickling Python objects."""
        with np.load(path, allow_pickle=False) as data:
            if intensity_key not in data.files:
                raise ValueError(f"processed profile lacks required intensity field {intensity_key!r}")
            for key in ("Sample_ID", "two_theta", "processing_configuration_id"):
                if key not in data.files:
                    raise ValueError(f"processed profile lacks required field {key!r}")
            return {
                "Sample_ID": str(data["Sample_ID"].item()),
                "two_theta": data["two_theta"].astype(float).copy(),
                "intensity": data[intensity_key].astype(float).copy(),
                "source_reference": str(data["source_reference"].item()) if "source_reference" in data.files else None,
                "processing_configuration_id": str(data["processing_configuration_id"].item()),
                "intensity_field": intensity_key,
            }

    def analyze_profile(self, profile: Mapping[str, Any], *,
                        observed_radiation: RadiationMetadata | None = None) -> dict[str, Any]:
        sample_id = profile.get("Sample_ID") or profile.get("sample_id")
        if not isinstance(sample_id, str) or not sample_id.strip():
            raise ValueError("profile must contain a non-empty Sample_ID")
        x = np.asarray(profile["two_theta"], dtype=float)
        y = np.asarray(profile.get("intensity", profile.get("normalised_intensity")), dtype=float)
        source = profile.get("source_reference")
        processing_id = profile.get("processing_configuration_id")
        detected = detect_peaks(x, y, sample_id=sample_id, config=self.peak_config,
                                processing_configuration_id=processing_id)
        peak_rows, profile_features = extract_features(x, y, detected,
                                                       source_reference=source,
                                                       processing_configuration_id=processing_id)
        candidates, rejected = [], []
        if observed_radiation is not None:
            for reference in self.registry.patterns.values():
                try:
                    candidates.append(match_reference(x, y, detected["peaks"], reference,
                                                      observed_radiation=observed_radiation,
                                                      options=self.match_options))
                except RadiationCompatibilityError as exc:
                    rejected.append({"pattern_id": reference.pattern_id,
                                     "reference_id": reference.reference_id,
                                     "reason": str(exc)})
        candidates.sort(key=lambda item: item["candidate_match_score"], reverse=True)
        best_pattern_by_reference = {}
        for candidate in candidates:
            best_pattern_by_reference.setdefault(candidate["reference_id"], candidate)
        identification = report_identification(list(best_pattern_by_reference.values()), sample_id=sample_id)
        if observed_radiation is None:
            identification["uncertainty_indicators"].append("observed_radiation_not_provided_matching_not_attempted")
            identification["interpretation"] = "Observed radiation metadata is unavailable; reference matching and mineral identification were not attempted."
        if rejected:
            identification["rejected_incompatible_references"] = rejected
            identification["uncertainty_indicators"].append("some_references_rejected_for_radiation_incompatibility")
        if candidates and observed_radiation is not None:
            mixture_candidates = list(best_pattern_by_reference.values())[:8]
            omitted_candidates = [candidate for candidate in candidates
                                  if candidate["pattern_id"] not in {item["pattern_id"] for item in mixture_candidates}]
            mixture = fit_reference_mixtures(x, y,
                [self.registry.patterns[item["pattern_id"]] for item in mixture_candidates],
                observed_radiation=observed_radiation, options=self.match_options)
            mixture["candidate_selection"] = {
                "method": "best-scoring pattern per reference, then top candidate_match_score, capped at eight references for bounded subset search",
                "available_compatible_pattern_count": len(candidates),
                "patterns_fit": len(mixture_candidates),
                "distinct_compatible_reference_count": len(best_pattern_by_reference),
                "omitted_pattern_ids": [item["pattern_id"] for item in omitted_candidates],
            }
        else:
            mixture = fit_reference_mixtures(x, y, [], observed_radiation=observed_radiation)
            mixture["radiation_supplied"] = False
        return {
            "data_type": "diffraction_intelligence_analysis", "Sample_ID": sample_id,
            "source_reference": source, "processing_configuration_id": processing_id,
            "radiation": observed_radiation.model_dump(mode="json") if observed_radiation else None,
            "peak_detection": detected, "peak_features": peak_rows,
            "profile_features": profile_features, "ranked_reference_candidates": candidates,
            "identification": identification, "mixture_analysis": mixture,
            "scientific_scope": "Candidate matching and NNLS outputs are exploratory; no verified mineral identification or phase percentages are claimed.",
        }

    def analyze_npz(self, path: str | Path, *, observed_radiation: RadiationMetadata | None = None,
                    intensity_key: str = "normalised_intensity") -> dict[str, Any]:
        return self.analyze_profile(self.load_processed_profile(path, intensity_key=intensity_key),
                                    observed_radiation=observed_radiation)
