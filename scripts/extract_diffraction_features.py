"""Stage 6: extract conservative peak and profile features for all profiles."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.modules.diffraction_intelligence.feature_extraction import extract_features
from app.modules.diffraction_intelligence.peak_detection import PeakDetectionConfig, detect_peaks

ROOT = Path(__file__).resolve().parents[1]


def main():
    processed = ROOT / "data/processed/diffraction/processed_profiles"
    out = ROOT / "data/processed/diffraction"
    metadata = json.loads((ROOT / "data/interim/diffraction/processing_metadata.json").read_text(encoding="utf-8"))
    peak_rows, profile_rows = [], []
    detection_config = PeakDetectionConfig.conservative()
    for path in sorted(processed.glob("*.npz"), key=lambda p: int(p.stem.split("_")[-1])):
        with np.load(path, allow_pickle=False) as z:
            sid = str(z["Sample_ID"].item())
            detection = detect_peaks(z["two_theta"], z["normalised_intensity"], sample_id=sid,
                                     config=detection_config,
                                     processing_configuration_id=metadata["processing_configuration_id"])
            peaks, profile = extract_features(
                z["two_theta"], z["normalised_intensity"], detection,
                source_reference=str(z["source_reference"].item()),
                processing_configuration_id=metadata["processing_configuration_id"])
        peak_rows.extend(peaks)
        profile_rows.append(profile)
    pd.DataFrame(peak_rows).to_csv(out / "peak_features.csv", index=False)
    frame = pd.DataFrame(profile_rows)
    frame.to_csv(out / "profile_features.csv", index=False)
    summary = {
        "result_type": "calculated_signal_features", "dataset_profile_count": len(frame),
        "peak_row_count": len(peak_rows), "zero_peak_profile_count": int((frame.Peak_count == 0).sum()),
        "processing_configuration_id": metadata["processing_configuration_id"],
        "detection_configuration": detection_config.to_dict(),
        "peak_count_statistics": frame.Peak_count.describe().to_dict(),
        "scientific_scope": "Signal descriptors only; no phase abundance or mineral identification.",
    }
    (out / "feature_extraction_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    report = f"""# Diffraction feature extraction report

## Method

Features were extracted from every processed profile using the conservative relative-threshold detector. Input signals are area-normalised smoothed profiles; integrated intensity is the trapezoidal area on the degree 2θ axis. Peak widths use SciPy prominence-relative width at rel_height 0.5.

Peak-level rows contain peak position, height, prominence, sample and degree widths, relative intensity, boundaries, detection configuration, processing configuration ID and source reference. Profile-level rows contain peak count; signal maximum, mean, population standard deviation and integrated intensity; prominence and width summaries; adjacent peak-spacing summaries; and peak-position distribution summaries (mean, population SD, min, max and span). Spacing statistics are null with fewer than two peaks. Peak-derived statistics are null for zero peaks.

## Dataset results

- Profiles processed: {len(frame)}
- Peak rows: {len(peak_rows)}
- Zero-peak profiles: {summary['zero_peak_profile_count']}
- Mean/median conservative peak count: {frame.Peak_count.mean():.3f}/{frame.Peak_count.median():.1f}

Every output row retains Sample_ID and source and processing provenance. These are calculated signal descriptors, not mineral IDs or phase fractions. Area normalisation is not quantitative phase analysis.
"""
    (ROOT / "data/reports/feature_extraction_report.md").write_text(report, encoding="utf-8")
    print(f"Profiles={len(frame)}, peak rows={len(peak_rows)}, zero peaks={summary['zero_peak_profile_count']}")


if __name__ == "__main__":
    main()
