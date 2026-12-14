import json

import pytest
from pydantic import ValidationError

from app.modules.composition_intelligence.normalisation import normalise_composition, to_wt_percent
from app.modules.composition_intelligence.service import CompositionIntelligenceService
from app.modules.composition_intelligence.schemas import XRFRecord
from app.modules.composition_intelligence.xrf_ingestion import XRFIngestionError


def source_record(measurements, *, composition_type="oxide", sample_id="S-XRF"):
    return {"data_type": "xrf_composition_measurements", "sample_id": sample_id,
            "composition_type": composition_type, "measurements": measurements,
            "provenance": {"source_name": "synthetic unit fixture", "ingestion_format": "manual",
                           "license_name": "test-only"},
            "instrument_metadata": {"instrument": "Synthetic XRF fixture"}}


def test_csv_long_wide_and_json_ingestion_preserve_missing_and_provenance():
    service = CompositionIntelligenceService()
    long = "sample_id,composition_type,analyte,value,unit,instrument\nS1,oxide,CaO,40,wt%,Test XRF\nS1,oxide,SO3,,ppm,Test XRF\n"
    records = service.ingest(long, file_format="csv", source_name="synthetic.csv")
    assert len(records) == 1
    assert records[0].measurements[1].value is None
    assert records[0].measurements[1].missing_reason
    assert records[0].provenance.source_sha256
    assert records[0].instrument_metadata.instrument == "Test XRF"

    wide = "Sample_ID,CaO,SO3\nS2,40,45\n"
    wide_records = service.ingest(wide, file_format="csv", source_name="synthetic-wide.csv",
                                  composition_type="oxide", units={"CaO": "wt%", "SO3": "wt%"})
    assert [m.analyte for m in wide_records[0].measurements] == ["CaO", "SO3"]

    payload = source_record([{"analyte": "CaO", "value": 42, "unit": "wt%"}])
    json_records = service.ingest(json.dumps(payload), file_format="json", source_name="synthetic.json")
    assert json_records[0].sample_id == "S-XRF"


def test_invalid_numeric_duplicate_units_and_unknown_analyte_are_reported():
    service = CompositionIntelligenceService()
    with pytest.raises(XRFIngestionError, match="invalid numeric"):
        service.ingest("sample_id,analyte,value,unit,composition_type\nS1,CaO,abc,wt%,oxide\n",
                       file_format="csv", source_name="bad.csv")
    duplicate = source_record([{"analyte": "CaO", "value": 1, "unit": "wt%"},
                              {"analyte": "calcium oxide", "value": 2, "unit": "wt%"}])
    with pytest.raises(ValidationError, match="duplicate analytes"):
        service.analyse(duplicate)
    unknown = source_record([{"analyte": "Unobtainium", "value": 2, "unit": "mg/kg"}])
    result = service.analyse(unknown)
    assert result.quality_report["unknown_analytes"] == ["Unobtainium"]
    bad_unit = source_record([{"analyte": "CaO", "value": 5, "unit": "mole_fraction"}])
    assert service.analyse(bad_unit).quality_report["invalid_measurements"][0]["reason"].startswith("unsupported")


def test_units_convert_explicitly_and_missing_values_never_become_zero():
    assert to_wt_percent(10_000, "ppm")[0] == pytest.approx(1.0)
    assert to_wt_percent(.25, "mass fraction")[0] == pytest.approx(25)
    result = CompositionIntelligenceService().analyse(source_record([
        {"analyte": "CaO", "value": 45, "unit": "wt%"},
        {"analyte": "SO3", "value": None, "unit": "ppm", "missing_reason": "not reported"},
    ]))
    assert result.converted_values[1]["value_wt_percent"] is None
    assert result.quality_report["measurement_completeness_fraction"] == pytest.approx(.5)
    assert result.derived_indicators["CaO_SO3_ratio"]["status"] == "unavailable_missing_component"
    assert "SO3" in result.quality_report["missing_analytes"]


def test_stoichiometric_element_conversion_and_cao_so3_ratio_are_labelled_calculated():
    result = CompositionIntelligenceService().analyse(source_record([
        {"analyte": "Ca", "value": 40.078, "unit": "wt%"},
        {"analyte": "S", "value": 32.06, "unit": "wt%"},
        {"analyte": "Si", "value": 10, "unit": "wt%"},
    ], composition_type="elemental"))
    indicators = result.derived_indicators["major_oxide_indicators"]
    assert indicators["CaO"]["value"] == pytest.approx(56.077)
    assert indicators["CaO"]["value_type"] == "calculated_stoichiometric_oxide_equivalent"
    ratio = result.derived_indicators["CaO_SO3_ratio"]
    assert ratio["value"] == pytest.approx(56.077 / 80.06)
    assert ratio["status"] == "calculated_compatible_wt_percent_basis"
    assert result.derived_indicators["mineral_phase_inference_performed"] is False


def test_opt_in_normalisation_preserves_measured_and_converted_values():
    rec = CompositionIntelligenceService().ingest(
        "sample_id,composition_type,analyte,value,unit\nS1,oxide,CaO,40,wt%\nS1,oxide,SO3,60,wt%\n",
        file_format="csv", source_name="synthetic.csv")[0]
    result = normalise_composition(rec, normalize_total=True)
    assert result["measured_values"][0]["value"] == 40
    assert result["converted_values"][0]["value_wt_percent"] == 40
    assert result["normalised_values"][0]["value_normalised_percent"] == 40
    assert result["transformation_history"][-1]["operation"] == "closed_total_normalisation"
    incomplete = CompositionIntelligenceService().ingest(
        "sample_id,composition_type,analyte,value,unit\nS1,oxide,CaO,40,wt%\nS1,oxide,SO3,,wt%\n",
        file_format="csv", source_name="synthetic.csv")[0]
    with pytest.raises(ValueError, match="incomplete"):
        normalise_composition(incomplete, normalize_total=True)


def test_total_checks_do_not_claim_chemical_verification_and_flag_inconsistency():
    over = CompositionIntelligenceService().analyse(source_record([
        {"analyte": "CaO", "value": 80, "unit": "wt%"},
        {"analyte": "SO3", "value": 30, "unit": "wt%"},
    ]))
    assert over.quality_report["total_status"] == "inconsistent_exceeds_100_wt_percent"
    assert over.quality_report["chemical_verification_status"] == "not_verified_by_total_check"
    assert "not proof" in over.quality_report["warnings"][0]
    with pytest.raises(ValueError, match="exceeding 100"):
            normalise_composition(XRFRecord.model_validate(source_record([
            {"analyte": "CaO", "value": 80, "unit": "wt%"},
            {"analyte": "SO3", "value": 30, "unit": "wt%"},
            ])), normalize_total=True)
