from pathlib import Path
import json
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.download_datasets import WAXS_MD5, md5_file
from app.services.waxs_loader import inspect_waxs_dataset

archive = ROOT / "data/raw/waxs/Data_v1_0_1.zip"
extract_dir = ROOT / "data/raw/waxs/extracted"
report_path = ROOT / "data/reports/waxs_dataset_audit.json"

if not archive.exists():
    raise SystemExit("Dataset archive not found. Run: python scripts/download_datasets.py --dataset waxs")

archive_md5 = md5_file(archive)
if archive_md5 != WAXS_MD5:
    raise SystemExit(f"Archive checksum mismatch: expected {WAXS_MD5}, got {archive_md5}")

if not extract_dir.exists():
    with zipfile.ZipFile(archive) as zf:
        bad_member = zf.testzip()
        if bad_member:
            raise SystemExit(f"Archive integrity check failed at: {bad_member}")
        resolved_root = extract_dir.resolve()
        for member in zf.infolist():
            target = (extract_dir / member.filename).resolve()
            if target != resolved_root and resolved_root not in target.parents:
                raise SystemExit(f"Unsafe archive path: {member.filename}")
        zf.extractall(extract_dir)

metadata_candidates = list(extract_dir.rglob("Data_supplement_file.xlsx"))
waxs_candidates = [p for p in extract_dir.rglob("WAXS") if p.is_dir()]
if not metadata_candidates or not waxs_candidates:
    raise SystemExit("Could not locate WAXS/ and Data_supplement_file.xlsx in extracted archive.")

if len(metadata_candidates) != 1 or len(waxs_candidates) != 1:
    raise SystemExit("Expected exactly one metadata workbook and one WAXS directory.")

inspection = inspect_waxs_dataset(waxs_candidates[0], metadata_candidates[0])
report = {
    "dataset": "GIPScycle Wide Angle X-Ray Scattering Data Set of Gypsum Compounds",
    "record_url": "https://zenodo.org/records/21849209",
    "doi": "10.5281/zenodo.21849209",
    "version": "1.0.1",
    "license": "CC BY 4.0",
    "archive_file": archive.name,
    "archive_size_bytes": archive.stat().st_size,
    "archive_md5": archive_md5,
    "inspection": inspection,
}
report_path.parent.mkdir(parents=True, exist_ok=True)
report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(json.dumps(report, indent=2, ensure_ascii=False))
print(f"Saved audit report: {report_path}")
