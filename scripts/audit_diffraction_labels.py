"""Create the Stage 2 label and target audit from the source workbook."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd

from app.modules.diffraction_intelligence.label_audit import audit_label_metadata


DEFAULT_METADATA = ROOT / "data/raw/waxs/extracted/Data_supplement_file.xlsx"
DEFAULT_OUTPUT = ROOT / "data/processed/diffraction/label_audit.json"


def main() -> None:
    if not DEFAULT_METADATA.is_file():
        raise SystemExit(
            "Metadata workbook not found. Run scripts/inspect_waxs.py after downloading the WAXS dataset."
        )

    metadata = pd.read_excel(DEFAULT_METADATA)
    audit = audit_label_metadata(metadata)
    report = {
        "source_file": "Data_supplement_file.xlsx",
        "source_record": "https://zenodo.org/records/21849209",
        "dataset_version": "1.0.1",
        "audit": audit,
    }
    DEFAULT_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_OUTPUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Saved label audit: {DEFAULT_OUTPUT}")


if __name__ == "__main__":
    main()
