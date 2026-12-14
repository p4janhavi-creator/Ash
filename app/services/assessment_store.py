"""Small local JSON result store for API assessment retrieval."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class AssessmentResultStore:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root else Path(__file__).resolve().parents[2] / "data/processed/feedstock_assessments"

    def _path(self, sample_id: str) -> Path:
        digest = hashlib.sha256(sample_id.encode("utf-8")).hexdigest()
        return self.root / f"{digest}.json"

    def save(self, sample_id: str, result: Any) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        payload = result.model_dump(mode="json") if hasattr(result, "model_dump") else result
        target = self._path(sample_id)
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temporary.replace(target)

    def get(self, sample_id: str) -> dict[str, Any] | None:
        path = self._path(sample_id)
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def list_all(self) -> list[dict[str, Any]]:
        if not self.root.exists(): return []
        results=[]
        for path in self.root.glob("*.json"):
            try: results.append(json.loads(path.read_text(encoding="utf-8")))
            except (OSError,json.JSONDecodeError): continue
        return results
