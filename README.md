# ASH2MATERIAL

**Milestone 1 — Feedstock Intelligence (starter repository)**

A research prototype for analysing gypsum-containing industrial feedstocks using traceable laboratory measurements and diffraction/spectral data.

## Scientific scope

The first public dataset is the GIPScycle WAXS gypsum dataset (1,920 diffractograms). It is designed for detecting contaminants in recycled gypsum, not for measuring FGD gypsum purity or predicting alpha-hemihydrate conversion. We use it initially to validate ingestion, metadata linkage, diffraction preprocessing and contaminant classification.

Keep these tasks separate:
- WAXS/XRD: crystalline phase and contaminant fingerprints.
- XRF: elemental composition (Ca, S, Si, Al, Fe, Mg).
- Spectral data: spectral classification, not a substitute for XRD/XRF.
- Conversion experiments: process conditions and measured alpha-hemihydrate outcomes.

Do not merge observations across unrelated papers as if they were paired experiments.

## Quick start (Windows PowerShell)

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
python scripts/download_datasets.py --dataset waxs
python scripts/inspect_waxs.py
pytest
uvicorn app.main:app --reload
```

API docs: http://127.0.0.1:8000/docs

## Dashboard activity ownership

`GET /api/v1/dashboard/summary` keeps its existing counter keys, which count records associated with registered samples classified as real. Synthetic/demo records and artifacts that cannot be linked to a registered sample remain available in the additive `synthetic_demo` and `orphaned` sections, with recent activity and category counts. The response also reports limitations for unassociated records. Aggregation does not delete or rewrite historical artifacts; report retrieval continues through the reports API.

## Engineering workspace (Milestones 7–8)

The React/Vite operator workspace lives in `frontend/`. Start the backend with `uvicorn app.main:app --reload`, then in a second PowerShell terminal run `Set-Location frontend; npm install; npm run dev`. See [Milestones 7–8 architecture and limitations](docs/milestones7_8.md) for simulation boundaries, impact methods, API routes and exact test commands. Process simulation currently validates configured flows and stream snapshots; unmodelled stage transformations remain explicitly incomplete.

## Data layout

```text
data/
  raw/
    waxs/
    mineral_spectra/
    xrf/
    xrd/
    conversion/
  processed/
  reports/
```

Raw data stays unmodified. Processed outputs must retain source and processing metadata.

## Validation policy

- Keep original source files and checksums.
- Record units and measurement methods.
- Never silently impute missing scientific measurements.
- Split repeated measurements by physical sample/batch where identifiers allow.
- Report sample-level performance and class imbalance.
- Predictions include model version and uncertainty where supported.

## Sources

1. Wilhelm, M. et al. (2026), *Wide Angle X-Ray Scattering Data Set of Gypsum Compounds*, Zenodo record 21849209, CC BY 4.0: https://doi.org/10.5281/zenodo.21849209
2. Jiang, T. et al. (2024), *Effect of changing moisture content on mineral spectra*, Mendeley Data, CC BY 4.0: https://doi.org/10.17632/w8x7j5rbc4
