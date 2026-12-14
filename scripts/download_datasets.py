import argparse
import hashlib
import os
from pathlib import Path
import tempfile
import requests

ROOT = Path(__file__).resolve().parents[1]
WAXS_URL = "https://zenodo.org/records/21849209/files/Data_v1_0_1.zip?download=1"
WAXS_MD5 = "b2d69b838c3cc728648193c99419432b"


def md5_file(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        actual = md5_file(target)
        if actual != WAXS_MD5:
            raise ValueError(f"Existing archive checksum mismatch: expected {WAXS_MD5}, got {actual}")
        print(f"Already downloaded and checksum verified: {target}")
        return

    descriptor, temp_name = tempfile.mkstemp(prefix=f"{target.name}.", suffix=".part", dir=target.parent)
    os.close(descriptor)
    temp_path = Path(temp_name)
    try:
        with requests.get(url, stream=True, timeout=(20, 180)) as response:
            response.raise_for_status()
            with temp_path.open("wb") as output:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        output.write(chunk)
        actual = md5_file(temp_path)
        if actual != WAXS_MD5:
            raise ValueError(f"Downloaded archive checksum mismatch: expected {WAXS_MD5}, got {actual}")
        temp_path.replace(target)
    finally:
        temp_path.unlink(missing_ok=True)
    print(f"Downloaded and checksum verified: {target}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=["waxs", "mineral_spectra"], required=True)
    args = parser.parse_args()
    if args.dataset == "waxs":
        target = ROOT / "data/raw/waxs/Data_v1_0_1.zip"
        download(WAXS_URL, target)
    else:
        print("Manual download: https://data.mendeley.com/datasets/w8x7j5rbc4/3")
        print("Place the six ASCII spectra under data/raw/mineral_spectra/.")


if __name__ == "__main__":
    main()
