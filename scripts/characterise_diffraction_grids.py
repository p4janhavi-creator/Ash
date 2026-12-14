"""Create reproducible angular-grid diagnostics for the raw WAXS dataset."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.modules.diffraction_intelligence.angular_grid import characterise_waxs_directory


DATA_DIR = ROOT / "data/raw/waxs/extracted/WAXS"
JSON_PATH = ROOT / "data/interim/diffraction/angular_grid_characterisation.json"
REPORT_PATH = ROOT / "data/reports/diffraction_grid_report.md"


def main() -> None:
    if not DATA_DIR.is_dir():
        raise SystemExit("WAXS profile directory not found; run scripts/inspect_waxs.py first.")
    result = characterise_waxs_directory(DATA_DIR)
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    summary = result["profile_summary"]
    target = result["recommended_common_grid"]
    lines = [
        "# WAXS angular-grid characterisation",
        "",
        "This report characterises the original version 1.0.1 profiles without modifying them.",
        "",
        "## Dataset-wide findings",
        "",
        f"- Profiles inspected: {result['profile_count']}",
        f"- Distinct native grids: {result['unique_grid_count']}",
        f"- Profile point counts: {', '.join(map(str, summary['point_counts']))}",
        f"- Two-theta starts: {summary['minimum_two_theta_start']:.6f}° to {summary['maximum_two_theta_start']:.6f}°",
        f"- Two-theta ends: {summary['minimum_two_theta_end']:.3f}° to {summary['maximum_two_theta_end']:.3f}°",
        f"- Shared measured intersection: {summary['shared_intersection'][0]:.6f}° to {summary['shared_intersection'][1]:.3f}°",
        f"- Adjacent spacing: median {summary['median_spacing_all_intervals']:.6f}°, minimum {summary['minimum_spacing']:.6f}°, maximum {summary['maximum_spacing']:.6f}°",
        f"- Duplicate angular positions: {summary['duplicate_positions_total']}",
        f"- Non-increasing intervals: {summary['non_increasing_intervals_total']}",
        f"- Gaps over 1.5× each profile's median step: {summary['large_gap_count_total']}",
        "",
        "## Native grid inventory",
        "",
        "| Grid | Profiles | Points | Start (°2θ) | End (°2θ) | Median step (°) | Step min–max (°) | Duplicate positions | Large gaps |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for grid in result["grids"]:
        lines.append(
            f"| {grid['grid_id']} | {grid['profile_count']} | {grid['point_count']} | "
            f"{grid['two_theta_min']:.6f} | {grid['two_theta_max']:.3f} | {grid['median_spacing']:.6f} | "
            f"{grid['minimum_spacing']:.6f}–{grid['maximum_spacing']:.6f} | "
            f"{grid['duplicate_positions']} | {grid['large_gap_count']} |"
        )
    lines.extend([
        "",
        "## Harmonisation choices",
        "",
        "1. **Retain native grids:** preferred when processing a profile independently. This avoids interpolation and preserves each measured sample array exactly.",
        f"2. **Shared measured intersection ({summary['shared_intersection'][0]:.6f}°–{summary['shared_intersection'][1]:.3f}°):** all profiles cover it, but most of this interval is below 5° where the WAXS publication warns of beam-stop/background artifacts.",
        f"3. **Fixed common interval ({target['two_theta_min']:.1f}°–{target['two_theta_max']:.1f}°, {target['point_count']} points):** recommended only for analyses that require aligned channels. The interval is covered by {summary['profiles_covering_5_to_63_9']} of {result['profile_count']} profiles. It excludes the documented low-angle artifact region and stays inside the narrowest measured upper range.",
        f"   The target spacing is {target['spacing']:.6f}°, selected to remain close to the empirical median raw spacing ({summary['median_spacing_all_intervals']:.6f}°). The count is derived from this measured resolution and interval; it is not forced to the publication's 692 points.",
        "",
        "The common 5°–63.9° range is also used by a separate published WAXS modelling study, which explicitly describes interpolation to a 692-point grid. That supports the angular bounds, but does not require ASH2MATERIAL to use 692 channels. The Stage 1 report retains the 692-versus-750 archive-description discrepancy.",
        "",
        "Grid regularity uses an explicit missing-gap diagnostic: an adjacent step greater than 1.5 times that profile's median step is counted as a large gap. This threshold is a data-quality flag, not a physical peak criterion. Spacing variation below that threshold is reported and not rounded away.",
        "",
        "No profiles were excluded. No interpolation or other processing was performed in this Stage A report.",
        "",
        "Machine-readable per-profile membership and statistics: `data/interim/diffraction/angular_grid_characterisation.json`.",
    ])
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {JSON_PATH}")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
