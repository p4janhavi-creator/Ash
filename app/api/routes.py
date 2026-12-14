from pathlib import Path
from fastapi import APIRouter, HTTPException
from app.schemas.dataset import WaxsInspectRequest
from app.services.waxs_loader import inspect_waxs_dataset

router = APIRouter()


@router.get("/datasets", tags=["datasets"])
def datasets():
    return {
        "datasets": [{
            "id": "gipscycle_waxs_2026",
            "modality": "WAXS",
            "expected_measurements": 1920,
            "purpose": "Contaminant detection in recycled gypsum",
            "limitations": [
                "Not an FGD-specific feedstock dataset",
                "Not a direct alpha-hemihydrate conversion dataset",
                "WAXS patterns are not elemental composition measurements",
            ],
            "source": "https://doi.org/10.5281/zenodo.21849209",
        }]
    }


@router.post("/waxs/inspect", tags=["analysis"])
def inspect_waxs(request: WaxsInspectRequest):
    data_dir = Path(request.data_dir).expanduser()
    metadata_file = Path(request.metadata_file).expanduser()
    if not data_dir.is_dir():
        raise HTTPException(status_code=400, detail="WAXS data directory does not exist")
    if not metadata_file.is_file():
        raise HTTPException(status_code=400, detail="Metadata workbook does not exist")
    try:
        return inspect_waxs_dataset(data_dir, metadata_file)
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
