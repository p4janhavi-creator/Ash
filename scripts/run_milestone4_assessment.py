"""Generate Milestone 4 reports from available inputs without fabricating XRF."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.modules.diffraction_intelligence.diffraction_intelligence_service import DiffractionIntelligenceService
from app.modules.feedstock_assessment.schemas import EvidenceProvenance, FeedstockMetadata, FeedstockAssessmentRequest
from app.modules.feedstock_assessment.service import FeedstockAssessmentService
from app.modules.composition_intelligence.schemas import XRFRecord

ROOT = Path(__file__).resolve().parents[1]


def main():
    out_comp = ROOT / "data/processed/composition_intelligence"
    out_assess = ROOT / "data/processed/feedstock_assessment"
    reports = ROOT / "data/reports"
    for path in (out_comp, out_assess, reports):
        path.mkdir(parents=True, exist_ok=True)

    xrf_root = ROOT / "data/raw/xrf"
    xrf_files = sorted([*xrf_root.rglob("*.csv"), *xrf_root.rglob("*.json")]) if xrf_root.exists() else []
    composition_payload = {
        "data_type": "composition_analysis_results", "real_xrf_file_count": len(xrf_files),
        "results": [], "missing_evidence": ["No XRF measurements found under data/raw/xrf; no composition values were created."],
        "scientific_scope": "No composition records were available for analysis.",
    }
    (out_comp / "composition_analysis_results.json").write_text(json.dumps(composition_payload, indent=2), encoding="utf-8")

    workbook = ROOT / "data/raw/waxs/extracted/Data_supplement_file.xlsx"
    metadata_by_sample = {}
    workbook_provenance = None
    if workbook.is_file():
        workbook_provenance = EvidenceProvenance(
            source_name="GIPScycle Data_supplement_file.xlsx",
            source_uri="https://zenodo.org/records/21849209",
            source_sha256=hashlib.sha256(workbook.read_bytes()).hexdigest(),
            collection_method="published dataset metadata workbook; categories retained as reported labels")
        metadata_by_sample = pd.read_excel(workbook).set_index("Sample_ID").to_dict(orient="index")

    diff_service = DiffractionIntelligenceService()
    assessment_service = FeedstockAssessmentService(diffraction_service=diff_service)
    profiles_dir = ROOT / "data/processed/diffraction/processed_profiles"
    results = []
    for path in sorted(profiles_dir.glob("*.npz"), key=lambda p: int(p.stem.split("_")[-1])):
        # Reuse the stable NPZ loading and analysis API; no radiation is inferred from WAXS files.
        diffraction = diff_service.analyze_npz(path)
        sid = diffraction["Sample_ID"]
        raw_meta = metadata_by_sample.get(sid, {})
        material = raw_meta.get("Base Material")
        contaminants = raw_meta.get("Contaminants")
        if pd.isna(material):
            material = None
        if pd.isna(contaminants):
            contaminants = None
        feedstock_meta = FeedstockMetadata(
            sample_id=sid,
            material_category=str(material) if material is not None else None,
            reported_contaminants=[str(contaminants)] if contaminants is not None else None,
            source_provenance=workbook_provenance,
            values_are_independently_verified=False,
        ) if workbook_provenance else None
        assessment = assessment_service.assess(FeedstockAssessmentRequest(
            sample_id=sid, diffraction_analysis=diffraction, feedstock_metadata=feedstock_meta))
        results.append(assessment.model_dump(mode="json"))

    categories = pd.Series([r["classification"] for r in results]).value_counts().to_dict()
    synthetic_record = XRFRecord(
        sample_id="SYNTHETIC-FEEDSTOCK-001", composition_type="oxide",
        measurements=[{"analyte": "CaO", "value": 40, "unit": "wt%"},
                      {"analyte": "SO3", "value": 35, "unit": "wt%"}],
        provenance={"source_name": "synthetic software demonstration", "ingestion_format": "manual",
                    "license_name": "test-only"})
    synthetic_req = FeedstockAssessmentRequest(
        sample_id=synthetic_record.sample_id, xrf_record=synthetic_record,
        requirements={"requirement_set_id": "synthetic-demo-only",
                      "criteria": {"CaO": {"minimum": 20, "maximum": 50, "unit": "wt_percent",
                                             "source_reference": "synthetic fixture only",
                                             "rationale": "software-path demonstration; not an industrial limit"}},
                      "required_evidence": ["composition"],
                      "rationale": "synthetic test only"})
    synthetic_assessment = FeedstockAssessmentService().assess(synthetic_req).model_dump(mode="json")
    assessment_payload = {
        "data_type": "feedstock_assessment_results", "assessment_count": len(results),
        "composition_records_available": 0, "diffraction_profiles_available": len(results),
        "real_reference_patterns_available": 0,
        "requirement_set_id": "unconfigured", "classification_counts": categories,
        "synthetic_assessment_example": synthetic_assessment,
        "synthetic_example_notice": "Synthetic fixture and synthetic criterion only; not industrial evidence or a recommendation.",
        "results": results,
        "notice": "No XRF measurements, real mineral references, verified contaminant analysis or process thresholds were available. Dataset category labels are reported metadata only.",
    }
    (out_assess / "feedstock_assessment_results.json").write_text(json.dumps(assessment_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    comp_report = f"""# Composition Intelligence report

## Available inputs

XRF CSV/JSON files found under `data/raw/xrf`: {len(xrf_files)}. Composition records analysed: 0. The GIPScycle input is diffraction plus workbook metadata; it does not contain paired XRF composition measurements. No XRF values were inferred from diffraction or category labels.

## Result

`composition_analysis_results.json` contains an empty result set and an explicit missing-evidence entry. There are no measured, converted or normalised composition values to report. Consequently CaO, SO3, SiO2, Al2O3, Fe2O3, MgO and CaO/SO3 are unavailable. No chemical verification, mineral-phase inference, or process conversion modelling was performed.

When XRF is supplied, the service preserves reported values and units, converts supported mass units explicitly, keeps missing values null, flags unsupported analytes/units and negative values, and only closes a total on explicit request with complete compatible measurements. A near-100% total is not chemical validation.
"""
    (reports / "composition_intelligence_report.md").write_text(comp_report, encoding="utf-8")
    categories_text = ", ".join(f"{name}: {count}" for name, count in categories.items()) or "none"
    assess_report = f"""# Feedstock assessment report

## Dataset assessment

- Profiles assessed: {len(results)}
- XRF records available: 0
- Diffraction profiles supplied: {len(results)}
- Radiation metadata supplied to matching: 0
- Real mineral reference patterns registered: 0
- Process acceptance thresholds configured: 0
- Assessment classifications: {categories_text}

The available diffraction profiles are processed signal evidence only. With no radiation metadata or real reference library, mineralogical identification is unavailable. The workbook's Base Material and Contaminants fields are preserved as reported, unverified metadata; they are not used as chemical or mineralogical ground truth. No sample is labelled unsuitable because evidence is missing.

## Synthetic software example

The JSON result includes one explicitly synthetic XRF example and a synthetic-only CaO criterion to demonstrate the configured decision path. Its “suitable” classification is a software fixture result and is not an industrial suitability claim.

## Decision logic

No default industrial acceptance thresholds are configured. Suitable status requires a sourced criterion set, passing configured measurements, and all evidence modalities explicitly required by that set. A configured criterion failure may support “Unsuitable based on identified constraints”; absent data instead yields conditional, potential, or insufficient-evidence classifications. Categories do not collapse the independent chemistry, mineralogy, contaminants, measurement quality, completeness and process-compatibility dimensions.

## Limitations

No industrial sample had paired XRF/XRD evidence, verified mineral references, validated contaminant measurements or documented process requirements in the available project inputs. Assessments are evidence inventories, not process-performance predictions. No conversion modelling was performed.
"""
    (reports / "feedstock_assessment_report.md").write_text(assess_report, encoding="utf-8")
    print(json.dumps({"xrf_files": len(xrf_files), "composition_records": 0,
                      "feedstock_assessments": len(results), "classifications": categories}, indent=2))


if __name__ == "__main__":
    main()
