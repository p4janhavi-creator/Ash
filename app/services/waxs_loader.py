from pathlib import Path
import re
import numpy as np
import pandas as pd

SAMPLE_PATTERN = re.compile(r"^Sample_(\d+)\.dat$", re.IGNORECASE)


def load_waxs_profile(path: Path) -> pd.DataFrame:
    """Load a two-column 2theta/intensity WAXS profile."""
    try:
        values = np.loadtxt(path, comments="#", ndmin=2)
    except Exception as exc:
        raise ValueError(f"Could not parse diffraction profile {path.name}: {exc}") from exc
    if values.ndim != 2 or values.shape[1] != 2 or values.shape[0] < 10:
        raise ValueError(f"{path.name} must contain at least 10 rows and exactly two numeric columns")
    frame = pd.DataFrame({"two_theta": values[:, 0], "intensity": values[:, 1]})
    if not np.isfinite(frame.to_numpy()).all():
        raise ValueError(f"{path.name} contains non-finite values")
    if not frame["two_theta"].is_monotonic_increasing:
        raise ValueError(f"{path.name}: 2theta axis must be increasing")
    return frame


def inspect_waxs_dataset(data_dir: Path, metadata_file: Path) -> dict:
    metadata = pd.read_excel(metadata_file)
    if "Sample_ID" not in metadata.columns:
        raise ValueError("Metadata is missing required column: Sample_ID")

    profile_paths = sorted(
        (p for p in data_dir.glob("*.dat") if SAMPLE_PATTERN.match(p.name)),
        key=lambda p: int(SAMPLE_PATTERN.match(p.name).group(1)),
    )
    if not profile_paths:
        raise ValueError(f"No Sample_N.dat profiles found in {data_dir}")

    metadata_ids = metadata["Sample_ID"].dropna().astype(str).str.strip()
    profiles = []
    for path in profile_paths:
        profile = load_waxs_profile(path)
        profiles.append({
            "sample_id": path.name,
            "points": int(len(profile)),
            "two_theta_min": float(profile["two_theta"].min()),
            "two_theta_max": float(profile["two_theta"].max()),
        })

    file_ids = {p.name for p in profile_paths}
    metadata_id_counts = metadata_ids.value_counts()
    metadata_ids_set = set(metadata_ids)
    profile_ids_set = set(file_ids)
    return {
        "profile_count": len(profile_paths),
        "metadata_rows": int(len(metadata)),
        "metadata_id_count": int(len(metadata_ids)),
        "unique_metadata_id_count": int(len(metadata_ids_set)),
        "matched_sample_count": len(profile_ids_set.intersection(metadata_ids_set)),
        "unmatched_profiles": sorted(profile_ids_set - metadata_ids_set),
        "unmatched_metadata_ids": sorted(metadata_ids_set - profile_ids_set),
        "blank_metadata_id_rows": int(metadata["Sample_ID"].fillna("").astype(str).str.strip().eq("").sum()),
        "duplicate_metadata_ids": {
            str(sample_id): int(count)
            for sample_id, count in metadata_id_counts[metadata_id_counts > 1].items()
        },
        "number_column_summary": (
            {
                "present": True,
                "null_count": int(metadata["Number"].isna().sum()),
                "unique_count": int(metadata["Number"].nunique(dropna=True)),
                "minimum": float(metadata["Number"].min()),
                "maximum": float(metadata["Number"].max()),
            }
            if "Number" in metadata.columns
            else {"present": False}
        ),
        "profile_point_counts": {
            "minimum": min(item["points"] for item in profiles),
            "maximum": max(item["points"] for item in profiles),
            "unique": sorted({item["points"] for item in profiles}),
        },
        "metadata_null_counts": {
            str(column): int(count)
            for column, count in metadata.isna().sum().items()
        },
        "metadata_value_counts": {
            column: {
                ("<missing>" if pd.isna(value) else str(value)): int(count)
                for value, count in metadata[column].value_counts(dropna=False).items()
            }
            for column in ("Base Material", "Contaminants")
            if column in metadata.columns
        },
        "profiles_preview": profiles[:10],
        "metadata_columns": list(metadata.columns),
    }
