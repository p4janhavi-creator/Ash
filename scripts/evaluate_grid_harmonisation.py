"""Compare supported interpolators across the audited WAXS profiles."""

import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.modules.diffraction_intelligence.angular_grid import harmonise_profile
from app.services.waxs_loader import load_waxs_profile


DATA_DIR = ROOT / "data/raw/waxs/extracted/WAXS"
OUTPUT = ROOT / "data/interim/diffraction/grid_harmonisation.json"
TARGET = np.linspace(5.0, 63.9, 690, dtype=float)


def main() -> None:
    paths = sorted(DATA_DIR.glob("Sample_*.dat"), key=lambda path: int(path.stem.split("_")[-1]))
    exclusions: list[dict[str, str]] = []
    normalized_rmse: list[float] = []
    max_abs_differences: list[float] = []
    for path in paths:
        profile = load_waxs_profile(path)
        try:
            linear = harmonise_profile(profile, TARGET, method="linear")["intensity"].to_numpy()
            pchip = harmonise_profile(profile, TARGET, method="pchip")["intensity"].to_numpy()
        except ValueError as exc:
            exclusions.append({"Sample_ID": path.name, "reason": str(exc)})
            continue
        difference = pchip - linear
        scale = float(np.std(profile["intensity"].to_numpy()))
        normalized_rmse.append(float(np.sqrt(np.mean(difference**2)) / scale) if scale else 0.0)
        max_abs_differences.append(float(np.max(np.abs(difference))))

    result = {
        "dataset_profile_count": len(paths),
        "target_grid": {
            "two_theta_min": float(TARGET[0]),
            "two_theta_max": float(TARGET[-1]),
            "point_count": int(TARGET.size),
            "spacing": float(TARGET[1] - TARGET[0]),
        },
        "linear": {
            "method": "piecewise linear interpolation",
            "harmonised_count": len(paths) - len(exclusions),
            "excluded_count": len(exclusions),
            "exclusions": exclusions,
        },
        "pchip": {
            "method": "shape-preserving piecewise cubic Hermite interpolation",
            "harmonised_count": len(paths) - len(exclusions),
            "excluded_count": len(exclusions),
            "exclusions": exclusions,
        },
        "pchip_minus_linear_comparison": {
            "profiles_compared": len(normalized_rmse),
            "normalized_rmse_by_profile_std_median": float(np.median(normalized_rmse)) if normalized_rmse else None,
            "normalized_rmse_by_profile_std_p95": float(np.quantile(normalized_rmse, 0.95)) if normalized_rmse else None,
            "max_absolute_intensity_difference": float(max(max_abs_differences)) if max_abs_differences else None,
            "interpretation": "Both methods preserve the measured angular coverage. The reported intensity difference is a comparison between interpolators, not an estimate of measurement error or ground truth.",
        },
        "provenance": {
            "source_directory": "data/raw/waxs/extracted/WAXS",
            "source_profiles_modified": False,
        },
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    print(f"Saved harmonisation evaluation: {OUTPUT}")


if __name__ == "__main__":
    main()
