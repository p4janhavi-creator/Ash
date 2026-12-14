"""Run the documented preprocessing configuration over raw WAXS profiles."""

import json
import hashlib
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.modules.diffraction_intelligence.preprocessing import (
    PreprocessingConfig,
    process_diffraction_profiles,
)
from app.services.waxs_loader import load_waxs_profile


DATA_DIR = ROOT / "data/raw/waxs/extracted/WAXS"
METADATA_FILE = ROOT / "data/raw/waxs/extracted/Data_supplement_file.xlsx"
AUDIT_FILE = ROOT / "data/reports/waxs_dataset_audit.json"
PROCESSED_DIR = ROOT / "data/processed/diffraction/processed_profiles"
METADATA_OUTPUT = ROOT / "data/interim/diffraction/processing_metadata.json"
EXCLUSIONS_OUTPUT = ROOT / "data/interim/diffraction/exclusion_report.json"


def main() -> None:
    if not DATA_DIR.is_dir() or not METADATA_FILE.is_file() or not AUDIT_FILE.is_file():
        raise SystemExit("Run dataset inspection and preprocessing evaluation first.")

    metadata = pd.read_excel(METADATA_FILE)
    paths = sorted(DATA_DIR.glob("Sample_*.dat"), key=lambda path: int(path.stem.split("_")[-1]))
    path_by_id = {path.name: path for path in paths}
    expected_ids = set(metadata["Sample_ID"].astype(str))
    actual_ids = set(path_by_id)
    if expected_ids != actual_ids:
        missing = sorted(expected_ids - actual_ids)
        unexpected = sorted(actual_ids - expected_ids)
        raise SystemExit(f"Sample_ID/file mismatch before processing. Missing: {missing[:10]}; unexpected: {unexpected[:10]}")

    profiles = {sample_id: load_waxs_profile(path) for sample_id, path in path_by_id.items()}
    source_references = {
        sample_id: path.relative_to(ROOT).as_posix()
        for sample_id, path in path_by_id.items()
    }
    target_grid = tuple(np.linspace(5.0, 63.9, 690, dtype=float))
    config = PreprocessingConfig(
        target_grid=target_grid,
        interpolation_method="linear",
        apply_baseline=True,
        asls_lambda=1e5,
        asls_asymmetry=0.01,
        asls_iterations=10,
        apply_smoothing=True,
        smoothing_window_length=5,
        smoothing_polynomial_order=2,
        normalization_method="area",
        processing_version="0.2.0",
    )
    config_json = json.dumps(config.to_dict(), sort_keys=True, separators=(",", ":"))
    config_id = hashlib.sha256(config_json.encode("utf-8")).hexdigest()
    processed, exclusion_report = process_diffraction_profiles(
        profiles,
        source_references=source_references,
        config=config,
    )

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    per_sample = []
    for sample_id, result in processed.items():
        output_file = PROCESSED_DIR / f"{Path(sample_id).stem}.npz"
        frame = result.processed_profile
        arrays = {
            "Sample_ID": np.asarray(sample_id),
            "source_reference": np.asarray(result.source_reference),
            "processing_configuration_id": np.asarray(config_id),
            "source_two_theta": result.source_profile["two_theta"].to_numpy(),
            "source_raw_intensity": result.source_profile["intensity"].to_numpy(),
            "two_theta": frame["two_theta"].to_numpy(),
            "interpolated_raw_intensity": frame["interpolated_raw_intensity"].to_numpy(),
            "estimated_baseline": frame["estimated_baseline"].to_numpy(),
            "background_corrected_intensity": frame["background_corrected_intensity"].to_numpy(),
            "smoothed_intensity": frame["smoothed_intensity"].to_numpy(),
            "normalised_intensity": frame["normalised_intensity"].to_numpy(),
        }
        np.savez_compressed(output_file, **arrays)
        sample_metadata = {key: value for key, value in result.metadata.items() if key != "configuration"}
        sample_metadata["processing_configuration_id"] = config_id
        sample_metadata["processed_file"] = output_file.relative_to(ROOT).as_posix()
        per_sample.append(sample_metadata)

    archive_audit = json.loads(AUDIT_FILE.read_text(encoding="utf-8"))
    run_metadata = {
        "dataset_doi": archive_audit["doi"],
        "dataset_version": archive_audit["version"],
        "dataset_archive": archive_audit["archive_file"],
        "dataset_archive_md5": archive_audit["archive_md5"],
        "processing_version": config.processing_version,
        "processing_configuration_id": config_id,
        "processing_configuration": config.to_dict(),
        "result_type": "processed",
        "normalisation_is_phase_abundance": False,
        "source_raw_data_modified": False,
        "run_status": "completed_with_exclusions" if exclusion_report["excluded_profile_count"] else "completed",
        "input_profile_count": len(profiles),
        "processed_profile_count": len(processed),
        "excluded_profile_count": exclusion_report["excluded_profile_count"],
        "per_sample": per_sample,
    }
    METADATA_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    METADATA_OUTPUT.write_text(json.dumps(run_metadata, indent=2) + "\n", encoding="utf-8")
    EXCLUSIONS_OUTPUT.write_text(json.dumps(exclusion_report, indent=2) + "\n", encoding="utf-8")
    summary = {
        key: value
        for key, value in run_metadata.items()
        if key not in ("per_sample", "processing_configuration")
    }
    print(json.dumps(summary, indent=2))
    print(f"Saved profiles to {PROCESSED_DIR}")
    print(f"Saved metadata to {METADATA_OUTPUT}")
    print(f"Saved exclusions to {EXCLUSIONS_OUTPUT}")


if __name__ == "__main__":
    main()
