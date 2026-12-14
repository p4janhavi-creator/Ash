"""Small atomic JSON artifact store keyed by opaque, hashed identifiers."""
from __future__ import annotations
import hashlib,json
from pathlib import Path
from typing import Any
class ArtifactStore:
    def __init__(self,namespace:str):
        self.root=Path(__file__).resolve().parents[2]/"data"/"processed"/namespace
    def _path(self,key:str)->Path:
        digest=hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.root/f"{digest}.json"
    def save(self,key:str,value:Any)->None:
        self.root.mkdir(parents=True,exist_ok=True)
        payload=value.model_dump(mode="json") if hasattr(value,"model_dump") else value
        target=self._path(key); tmp=target.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload,indent=2,ensure_ascii=False),encoding="utf-8"); tmp.replace(target)
    def get(self,key:str)->dict|None:
        path=self._path(key)
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    def list_for_sample(self,sample_id:str)->list[dict]:
        if not self.root.exists(): return []
        rows=[]
        for path in self.root.glob("*.json"):
            try:
                item=json.loads(path.read_text(encoding="utf-8"))
                if item.get("sample_id")==sample_id: rows.append(item)
            except (OSError,json.JSONDecodeError): continue
        return rows
    def list_all(self)->list[dict]:
        if not self.root.exists(): return []
        rows=[]
        for path in self.root.glob("*.json"):
            try: rows.append(json.loads(path.read_text(encoding="utf-8")))
            except (OSError,json.JSONDecodeError): continue
        return rows
