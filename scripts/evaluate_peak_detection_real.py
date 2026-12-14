"""Stage 5B: compare peak detector modes on representative measured profiles."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.modules.diffraction_intelligence.peak_detection import PeakDetectionConfig, detect_peaks


ROOT = Path(__file__).resolve().parents[1]
PROFILES = ROOT / "data/processed/diffraction/processed_profiles"
OUT = ROOT / "data/reports/visualisations/peak_detection"
METADATA = ROOT / "data/interim/diffraction/processing_metadata.json"


def load_npz(path: Path):
    with np.load(path, allow_pickle=False) as z:
        return {k: z[k].copy() for k in z.files}


def sample_number(sample_id: str) -> int:
    match = re.search(r"(\d+)", str(sample_id))
    return int(match.group(1)) if match else 0


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    proc = json.loads(METADATA.read_text(encoding="utf-8"))
    config_id = proc["processing_configuration_id"]
    xlsx = ROOT / "data/raw/waxs/extracted/Data_supplement_file.xlsx"
    labels = pd.read_excel(xlsx).set_index("Sample_ID")
    summaries = []
    cache = {}
    for path in sorted(PROFILES.glob("*.npz"), key=lambda p: int(p.stem.split("_")[-1])):
        z = load_npz(path)
        sid = str(z["Sample_ID"].item())
        x = z["two_theta"].astype(float)
        y = z["normalised_intensity"].astype(float)
        conservative = detect_peaks(x, y, sample_id=sid, config=PeakDetectionConfig.conservative(), processing_configuration_id=config_id)
        sensitive = detect_peaks(x, y, sample_id=sid, config=PeakDetectionConfig.sensitive(), processing_configuration_id=config_id)
        cache[sid] = (x, z, conservative, sensitive)
        row = {"Sample_ID": sid, "source_reference": str(z["source_reference"].item()), "processing_configuration_id": config_id,
               "conservative_peak_count": conservative["peak_count"], "sensitive_peak_count": sensitive["peak_count"],
               "conservative_resolved_thresholds": conservative["resolved_thresholds"],
               "sensitive_resolved_thresholds": sensitive["resolved_thresholds"],
               "conservative_positions_deg": [p["two_theta"] for p in conservative["peaks"]],
               "sensitive_positions_deg": [p["two_theta"] for p in sensitive["peaks"]]}
        if sid in labels.index:
            lab = labels.loc[sid]
            row["Base Material"] = str(lab["Base Material"])
            row["Contaminants"] = None if pd.isna(lab["Contaminants"]) else str(lab["Contaminants"])
        summaries.append(row)

    frame = pd.DataFrame([{k:v for k,v in r.items() if not isinstance(v,list)} for r in summaries])
    # Select low/high-count profiles and samples spanning non-null feedstock and contaminant categories.
    ordered = frame.sort_values(["conservative_peak_count", "Sample_ID"])
    selected = {ordered.iloc[0].Sample_ID, ordered.iloc[-1].Sample_ID,
                ordered.iloc[len(ordered)//2].Sample_ID}
    for col in ("Base Material", "Contaminants"):
        if col in frame:
            for _, group in frame.dropna(subset=[col]).groupby(col, sort=True):
                selected.add(group.iloc[len(group)//2].Sample_ID)
    selected = sorted(selected, key=sample_number)
    for sid in selected:
        x, z, conservative, sensitive = cache[sid]
        y = z["normalised_intensity"].astype(float)
        fig, ax = plt.subplots(figsize=(11, 4.5))
        ax.plot(x, y, color="#343a40", lw=1, label="Area-normalised smoothed profile")
        for result, color, marker, label in ((conservative, "#d62728", "v", "Conservative"), (sensitive, "#1f77b4", "o", "Sensitive")):
            px = [p["two_theta"] for p in result["peaks"]]
            py = [p["height"] for p in result["peaks"]]
            ax.scatter(px, py, color=color, marker=marker, s=30, label=f"{label} ({len(px)})", zorder=3)
        ax.set(xlabel="2θ (degrees)", ylabel="Normalised intensity (degree⁻¹)", title=f"{sid}: conservative vs sensitive detection")
        ax.legend(); ax.grid(alpha=.2); fig.tight_layout()
        fig.savefig(OUT / f"{sid}_peak_modes.png", dpi=160); plt.close(fig)

    for row in summaries:
        row["selected_for_visual_review"] = row["Sample_ID"] in selected
    (ROOT / "data/processed/diffraction/peak_detection_summary.json").write_text(
        json.dumps({"stage": "5B", "profile_count": len(summaries), "selected_sample_ids": selected,
                    "processing_configuration_id": config_id,
                    "interpretation": "Algorithmic peak detections on processed profiles; not mineral identification or accuracy against phase labels.",
                    "profiles": summaries}, indent=2), encoding="utf-8")
    (ROOT / "data/processed/diffraction/peak_detection_metadata.json").write_text(
        json.dumps({"result_type": "calculated", "dataset_version": proc["dataset_version"],
                    "processing_configuration_id": config_id, "input_profile_count": len(summaries),
                    "detectors": {"conservative": PeakDetectionConfig.conservative().to_dict(),
                                  "sensitive": PeakDetectionConfig.sensitive().to_dict()},
                    "width_definition": "SciPy prominence-relative width at rel_height 0.5, mapped to degrees 2θ.",
                    "intensity_basis": "area-normalised smoothed intensity; comparisons are not phase-abundance estimates."}, indent=2), encoding="utf-8")
    conservative_counts = frame["conservative_peak_count"]
    sensitive_counts = frame["sensitive_peak_count"]
    md = f"""# Peak detection report

## Method

SciPy `find_peaks` was applied to the stored smoothed, area-normalised profiles on the common 690-point, 5.0–63.9° 2θ grid. The conservative configuration uses relative prominence 0.08 of profile range, relative height 0.03 of profile maximum, minimum spacing 0.34° and minimum prominence-relative width 0.12°. Sensitive mode uses 0.02, 0.01, 0.17° and 0.04°, respectively. Both use a robust noise floor: the prominence threshold is the greater of the configured threshold and 5 times a MAD-based noise estimate from first differences. Each profile's effective and configured thresholds are preserved in `peak_detection_summary.json`.

Widths and left/right boundaries are measured at 0.5 of prominence using SciPy `peak_widths` and interpolated onto degrees 2θ. Relative intensity is peak height divided by the profile maximum. Input NPZ arrays are not modified.

## Observed dataset results

- Profiles analysed in each mode: {len(frame)}
- Conservative detections: mean {conservative_counts.mean():.2f}, median {conservative_counts.median():.0f}, range {conservative_counts.min()}–{conservative_counts.max()}
- Sensitive detections: mean {sensitive_counts.mean():.2f}, median {sensitive_counts.median():.0f}, range {sensitive_counts.min()}–{sensitive_counts.max()}
- Representative mode comparison plots: `data/reports/visualisations/peak_detection/` ({len(selected)} selected profiles spanning {frame['Base Material'].nunique()} Base Material and {frame['Contaminants'].nunique()} non-null Contaminants categories)

Sensitive mode produced more candidate maxima. A candidate is an algorithmic signal feature; without expert peak annotations or verified phase-level truth, those detections cannot be counted as mineral peaks or false positives. The two modes are not mineral identification systems. Normalised intensities do not represent phase abundance.
"""
    (ROOT / "data/reports/peak_detection_report.md").write_text(md, encoding="utf-8")
    print(f"Profiles: {len(summaries)}; selected for plots: {len(selected)}")
    print(frame[["conservative_peak_count", "sensitive_peak_count"]].describe().to_string())
    print("Selected:", ", ".join(selected))


if __name__ == "__main__":
    main()
