"""Auditable, configurable assessment across independent evidence dimensions."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.modules.composition_intelligence.schemas import XRFRecord
from app.modules.composition_intelligence.service import CompositionIntelligenceService
from app.modules.diffraction_intelligence.diffraction_intelligence_service import DiffractionIntelligenceService
from app.modules.feedstock_assessment.schemas import FeedstockAssessmentRequest, FeedstockAssessmentResult


OXIDE_NAMES = {"CaO", "SO3", "SiO2", "Al2O3", "Fe2O3", "MgO", "Na2O", "K2O", "TiO2", "P2O5", "MnO", "Cr2O3", "ZnO"}


class FeedstockAssessmentService:
    def __init__(self, *, composition_service: CompositionIntelligenceService | None = None,
                 diffraction_service: DiffractionIntelligenceService | None = None):
        self.composition_service = composition_service or CompositionIntelligenceService()
        self.diffraction_service = diffraction_service or DiffractionIntelligenceService()

    def assess(self, request: FeedstockAssessmentRequest | dict[str, Any]) -> FeedstockAssessmentResult:
        req = request if isinstance(request, FeedstockAssessmentRequest) else FeedstockAssessmentRequest.model_validate(request)
        if req.xrf_record and req.xrf_record.sample_id != req.sample_id:
            raise ValueError("xrf_record sample_id does not match assessment sample_id")
        if req.composition_analysis and req.composition_analysis.sample_id != req.sample_id:
            raise ValueError("composition_analysis sample_id does not match assessment sample_id")
        if req.feedstock_metadata and req.feedstock_metadata.sample_id != req.sample_id:
            raise ValueError("feedstock_metadata sample_id does not match assessment sample_id")
        if req.diffraction_profile and req.diffraction_profile.sample_id != req.sample_id:
            raise ValueError("diffraction_profile sample_id does not match assessment sample_id")

        composition = req.composition_analysis.model_dump(mode="json") if req.composition_analysis else None
        composition_input = "provided_composition_analysis" if composition else None
        if req.xrf_record:
            analyzed = self.composition_service.analyse(req.xrf_record).model_dump(mode="json")
            if composition:
                conflicts = self._composition_conflicts(composition, analyzed)
                if conflicts:
                    composition = dict(composition)
                    composition["input_crosscheck_conflicts"] = conflicts
            else:
                composition = analyzed
                composition_input = "xrf_record"

        diffraction = req.diffraction_analysis.model_dump(mode="json") if req.diffraction_analysis else None
        diffraction_input = "provided_diffraction_analysis" if diffraction else None
        if req.diffraction_profile:
            profile = req.diffraction_profile
            if diffraction and diffraction.get("Sample_ID") != req.sample_id:
                raise ValueError("diffraction_analysis sample_id does not match assessment sample_id")
            analyzed = self.diffraction_service.analyze_profile({
                "Sample_ID": profile.sample_id, "two_theta": profile.two_theta,
                "intensity": profile.intensity, "source_reference": profile.source_reference,
                "processing_configuration_id": profile.processing_configuration_id,
            }, observed_radiation=profile.radiation)
            diffraction = analyzed
            diffraction_input = "diffraction_profile_processed_by_service"

        available = []
        missing = []
        if composition:
            available.append("composition")
        else:
            missing.append("composition")
        if diffraction:
            available.append("diffraction_profile_or_analysis")
        else:
            missing.append("diffraction")
        if req.feedstock_metadata:
            available.append("feedstock_metadata")
        else:
            missing.append("feedstock_metadata")
        if req.physical_measurements:
            available.append("physical_measurements")
        else:
            missing.append("physical_measurements")

        configured = self._evaluate_criteria(composition, diffraction, req)
        chemical = self._chemical_dimension(composition, configured)
        mineralogical = self._mineralogical_dimension(diffraction)
        contaminant = self._contaminant_dimension(req.feedstock_metadata)
        quality = self._measurement_quality(composition, diffraction)
        process_compatibility = self._process_dimension(configured)
        completeness = self._completeness_dimension(available, missing, req)

        conflicts = []
        if composition and composition.get("input_crosscheck_conflicts"):
            conflicts.extend(composition["input_crosscheck_conflicts"])
        if conflicts:
            quality["status"] = "conflicting_duplicate_measurement_inputs"
            quality["warnings"].append("Two supplied composition payloads report different converted values for the same analytes; reconcile source records.")

        failures = [row for row in configured if row["status"] == "fails_configured_criterion"]
        unevaluated = [row for row in configured if row["status"] != "meets_configured_criterion" and row["status"] != "fails_configured_criterion"]
        required_missing = [evidence for evidence in req.requirements.required_evidence
                            if not self._required_evidence_present(evidence, composition, diffraction, req)]
        has_evidence = bool(self._composition_has_usable_measurement(composition)
                            or any(item.value is not None for item in req.physical_measurements.values())
                            or mineralogical["status"] == "evidence_available_with_real_reference")
        if conflicts:
            classification = "Conditional suitability"
        elif failures:
            classification = "Unsuitable based on identified constraints"
        elif configured and not unevaluated and req.requirements.required_evidence and not required_missing:
            classification = "Suitable based on available evidence"
        elif configured and not failures:
            classification = "Conditional suitability"
        elif has_evidence:
            classification = "Potentially suitable — additional verification required"
        else:
            classification = "Insufficient evidence"

        support = [f"Configured criterion {row['criterion']} was met ({row['value']} {row['unit']})."
                   for row in configured if row["status"] == "meets_configured_criterion"]
        support.extend(["XRF composition measurements were supplied and analysed." ] if composition else [])
        contrad = [f"Configured criterion {row['criterion']} failed ({row['value']} {row['unit']} outside the configured range)."
                   for row in failures]
        contrad.extend([f"Conflicting input values for {item['analyte']}." for item in conflicts])
        missing_info = list(missing)
        if not req.requirements.criteria:
            missing_info.append("process_acceptance_criteria_not_configured")
        if not req.requirements.required_evidence:
            missing_info.append("required_evidence_set_not_configured")
        assumptions = ["Only explicitly supplied, provenance-bearing measurements are considered.",
                      "Feedstock category and contaminant labels are reported metadata, not verified chemistry or mineralogy.",
                      "No industrial thresholds are applied unless supplied in FeedstockRequirements with a source and rationale."]
        limitations = ["XRF composition does not identify crystalline mineral phases.",
                       "A total near 100 wt% does not establish analytical accuracy.",
                       "Synthetic reference fixtures are excluded from real feedstock evidence."]
        recommendations = self._recommendations(composition, diffraction, req, missing, configured)
        warnings = []
        if composition:
            warnings.extend(composition.get("warnings", []))
        if req.feedstock_metadata and not req.feedstock_metadata.values_are_independently_verified:
            warnings.append("Feedstock metadata labels are self-reported/unverified unless explicitly marked otherwise.")
        if not req.requirements.criteria:
            warnings.append("Process compatibility is unconfigured; no industrial acceptance threshold was invented.")
        if diffraction and mineralogical["status"] != "evidence_available_with_real_reference":
            warnings.append("Mineralogical evidence is unavailable or insufficient; diffraction detections alone do not identify phases.")
        if not composition:
            warnings.append("No XRF composition was supplied; chemical composition suitability was not assessed.")
        return FeedstockAssessmentResult(
            sample_id=req.sample_id, assessment_timestamp=datetime.now(timezone.utc),
            input_provenance=self._provenance(req, composition, diffraction, composition_input, diffraction_input),
            available_evidence=available, missing_evidence=missing,
            derived_indicators=composition.get("derived_indicators", {}) if composition else {},
            dimensions={"chemical_composition_suitability": chemical,
                        "mineralogical_evidence": mineralogical,
                        "contaminant_evidence": contaminant,
                        "measurement_quality": quality,
                        "data_completeness": completeness,
                        "process_compatibility": process_compatibility,
                        "overall_evidence_sufficiency": {"status": "sufficient_for_configured_decision" if classification == "Suitable based on available evidence" else "incomplete_or_unconfigured"}},
            classification=classification, supporting_evidence=support,
            contradicting_evidence=contrad, missing_information=sorted(set(missing_info)),
            assumptions=assumptions, limitations=limitations,
            recommended_next_measurements=recommendations, warnings=warnings)

    @staticmethod
    def _composition_conflicts(provided: dict[str, Any], calculated: dict[str, Any]) -> list[dict[str, Any]]:
        left = {row.get("canonical_analyte"): row.get("value_wt_percent") for row in provided.get("converted_values", [])}
        right = {row.get("canonical_analyte"): row.get("value_wt_percent") for row in calculated.get("converted_values", [])}
        return [{"analyte": name, "provided_value_wt_percent": left[name], "record_value_wt_percent": right[name]}
                for name in left.keys() & right.keys() if left[name] is not None and right[name] is not None
                and abs(float(left[name]) - float(right[name])) > 1e-9]

    @staticmethod
    def _chemical_dimension(composition, checks):
        if not composition:
            return {"status": "not_assessed_missing_composition", "configured_criteria_count": 0}
        oxide_checks = [row for row in checks if row["criterion"] in OXIDE_NAMES]
        if not oxide_checks:
            return {"status": "unconfigured", "configured_criteria_count": 0,
                    "reason": "No sourced oxide acceptance criteria were supplied."}
        if any(row["status"] == "fails_configured_criterion" for row in oxide_checks):
            status = "fails_configured_criteria"
        elif all(row["status"] == "meets_configured_criterion" for row in oxide_checks):
            status = "meets_configured_criteria"
        else:
            status = "not_evaluable_incomplete_or_unconfigured_units"
        return {"status": status, "configured_criteria_count": len(oxide_checks), "criteria": oxide_checks}

    @staticmethod
    def _mineralogical_dimension(diffraction):
        if not diffraction:
            return {"status": "unavailable_missing_diffraction"}
        identification = diffraction.get("identification", {})
        category = identification.get("identification_category")
        real_ref = identification.get("candidate_reference_id") and not identification.get("candidate_reference_is_synthetic_fixture")
        if real_ref and category in {"Strong candidate", "Tentative candidate", "Ambiguous identification"}:
            return {"status": "evidence_available_with_real_reference", "identification_category": category,
                    "candidate_reference_id": identification.get("candidate_reference_id"),
                    "candidate_match_score": identification.get("candidate_match_score"), "score_is_probability": False}
        if not diffraction.get("ranked_reference_candidates"):
            return {"status": "insufficient_reference_evidence", "identification_category": category,
                    "reason": "No compatible reference candidate was produced."}
        return {"status": "insufficient_reference_evidence", "identification_category": category,
                "reason": "No non-synthetic reference supports a candidate."}

    @staticmethod
    def _contaminant_dimension(metadata):
        if not metadata or metadata.reported_contaminants is None:
            return {"status": "unavailable_missing_contaminant_information", "reported_contaminants": None}
        return {"status": "reported_metadata_unverified", "reported_contaminants": metadata.reported_contaminants,
                "independently_verified": metadata.values_are_independently_verified,
                "interpretation": "Reported labels are not verified analytical contaminant measurements."}

    @staticmethod
    def _measurement_quality(composition, diffraction):
        if not composition and not diffraction:
            return {"status": "unknown", "warnings": []}
        issues = []
        if composition:
            quality = composition.get("quality_report", {})
            if quality.get("invalid_measurements"):
                issues.append("invalid_composition_measurements")
            if quality.get("missing_analytes"):
                issues.append("composition_missing_analytes")
        return {"status": "issues_present" if issues else "inputs_present_quality_not_independently_validated",
                "issues": issues, "warnings": composition.get("warnings", []) if composition else []}

    @staticmethod
    def _criterion_value(name, composition, diffraction, req):
        if name in OXIDE_NAMES:
            if not composition:
                return None, None, "composition_unavailable"
            indicator = composition.get("derived_indicators", {}).get("major_oxide_indicators", {}).get(name)
            if not indicator or indicator.get("value") is None:
                return None, None, "analyte_unavailable"
            return indicator["value"], indicator.get("unit"), indicator.get("value_type")
        key = name.removeprefix("physical_measurements.")
        physical = req.physical_measurements.get(key)
        if physical and physical.value is not None:
            return physical.value, physical.unit, "measured_physical_value"
        return None, None, "measurement_unavailable"

    def _evaluate_criteria(self, composition, diffraction, req):
        checks = []
        for name, criterion in req.requirements.criteria.items():
            value, unit, value_type = self._criterion_value(name, composition, diffraction, req)
            if value is None:
                status = "not_evaluable_missing_measurement"
            elif unit != criterion.unit and not (
                value_type == "calculated_stoichiometric_oxide_equivalent"
                and criterion.allow_calculated_oxide_equivalent
                and criterion.unit == "wt_percent"
                and unit == "wt_percent_oxide_equivalent"
            ):
                status = "not_evaluable_unit_mismatch"
            elif value_type == "calculated_stoichiometric_oxide_equivalent" and not criterion.allow_calculated_oxide_equivalent:
                status = "not_evaluable_calculated_value_not_allowed"
            else:
                failed_min = criterion.minimum is not None and value < criterion.minimum
                failed_max = criterion.maximum is not None and value > criterion.maximum
                status = "fails_configured_criterion" if failed_min or failed_max else "meets_configured_criterion"
            checks.append({"criterion": name, "value": value, "unit": unit or criterion.unit,
                           "value_type": value_type, "minimum": criterion.minimum, "maximum": criterion.maximum,
                           "source_reference": criterion.source_reference, "rationale": criterion.rationale,
                           "status": status})
        return checks

    @staticmethod
    def _process_dimension(checks):
        if not checks:
            return {"status": "unconfigured", "criteria": []}
        if any(c["status"] == "fails_configured_criterion" for c in checks):
            status = "incompatible_with_failed_configured_criteria"
        elif all(c["status"] == "meets_configured_criterion" for c in checks):
            status = "meets_configured_criteria"
        else:
            status = "not_evaluable_incomplete_or_incompatible_measurements"
        return {"status": status, "criteria": checks}

    @staticmethod
    def _completeness_dimension(available, missing, req):
        required = list(req.requirements.required_evidence)
        map_names = {"composition": "composition", "diffraction": "diffraction_profile_or_analysis",
                     "feedstock_metadata": "feedstock_metadata", "physical_measurements": "physical_measurements"}
        unsatisfied = [name for name in required if map_names[name] not in available]
        return {"status": "complete_for_configured_required_evidence" if required and not unsatisfied else "partial_or_requirements_unconfigured",
                "available_evidence": available, "missing_evidence": missing,
                "required_evidence_set": required, "unsatisfied_requirements": unsatisfied}

    @staticmethod
    def _required_evidence_present(name, composition, diffraction, req):
        composition_usable = FeedstockAssessmentService._composition_has_usable_measurement(composition)
        mineralogy_supported = bool(diffraction and
            FeedstockAssessmentService._mineralogical_dimension(diffraction)["status"] == "evidence_available_with_real_reference")
        return {"composition": composition_usable,
                "diffraction": mineralogy_supported,
                "feedstock_metadata": req.feedstock_metadata is not None,
                "physical_measurements": any(item.value is not None for item in req.physical_measurements.values())}[name]

    @staticmethod
    def _composition_has_usable_measurement(composition):
        return bool(composition and composition.get("quality_report", {}).get("valid_numeric_measurement_count", 0) > 0)

    @staticmethod
    def _recommendations(composition, diffraction, req, missing, checks):
        next_steps = []
        if not composition:
            next_steps.append("Obtain a provenance-bearing XRF analysis with analyte-specific units and instrument method.")
        elif composition.get("quality_report", {}).get("missing_analytes"):
            next_steps.append("Measure or explicitly report the missing major analytes; do not substitute zero.")
        if not diffraction:
            next_steps.append("Obtain a diffraction profile with verified radiation, calibration and acquisition provenance if mineral phases affect the process decision.")
        elif FeedstockAssessmentService._mineralogical_dimension(diffraction)["status"] != "evidence_available_with_real_reference":
            next_steps.append("Acquire licensed, radiation-compatible mineral reference patterns and review diffraction candidates with expert annotations.")
        if not req.feedstock_metadata or not req.feedstock_metadata.reported_contaminants:
            next_steps.append("Record contaminant screening results and provenance; metadata labels alone are not analytical confirmation.")
        if not req.requirements.criteria:
            next_steps.append("Obtain process-owner acceptance limits with documented engineering or published sources before assessing process suitability.")
        if any(c["status"].startswith("not_evaluable") for c in checks):
            next_steps.append("Collect measurements in units and evidence types compatible with configured process criteria.")
        return list(dict.fromkeys(next_steps))

    @staticmethod
    def _provenance(req, composition, diffraction, composition_input, diffraction_input):
        comp_source = composition.get("provenance") if composition else None
        diff_source = diffraction.get("source_reference") if diffraction else None
        return {"composition_input_type": composition_input, "composition_provenance": comp_source,
                "diffraction_input_type": diffraction_input, "diffraction_source_reference": diff_source,
                "feedstock_metadata_provenance": req.feedstock_metadata.source_provenance.model_dump(mode="json")
                    if req.feedstock_metadata and req.feedstock_metadata.source_provenance else None,
                "physical_measurement_provenance": {name: item.provenance.model_dump(mode="json") if item.provenance else None
                    for name, item in req.physical_measurements.items()},
                "requirement_set_id": req.requirements.requirement_set_id,
                "configured_criterion_sources": {name: value.source_reference for name, value in req.requirements.criteria.items()}}
