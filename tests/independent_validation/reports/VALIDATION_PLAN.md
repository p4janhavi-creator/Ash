# Independent Validation Plan

## Scope and constraints

Validate the current modular monolith in place on `feature/diffraction-intelligence`, without resetting or overwriting the existing uncommitted M3–M8 work and without changing raw data. Branch/HEAD at campaign start: `feature/diffraction-intelligence`, `c1acc4d7fd4b6f1187329dc9682ed0612766334f`. A separate branch/checkpoint could not be created because `.git` is read-only under the managed workspace permissions. The only product fix made during this campaign was the report retrieval integration defect (IV-DEF-001); its original failing E2E case and evidence were preserved first.

## Baseline commands

```powershell
pytest -q --basetemp=.pytest-tmp
Set-Location frontend; npm test; npm run build
$env:PYTHONPATH='.'; uvicorn app.main:app --host 127.0.0.1 --port 8765
```

## Independent corpus policy

`generators/generate_corpus.py` creates a saved synthetic corpus with fixed seed 731942 and records generator version, parameters, creation time, purpose, expected outputs and holdout designation. Inputs are separated into `datasets/` and `holdout/datasets/`; four of twelve inputs are holdout. Existing `tests/fixtures/` are treated only as development fixtures and are not used as independent evidence. Synthetic patterns and chemistry are software test cases, not real mineral or industrial observations. Holdout was executed once before product fixes; no product parameters were tuned from holdout output.

## Test execution order

1. Establish and preserve current backend/frontend baseline.
2. Generate independent corpus and manifest.
3. Run independent module calculations and interfaces.
4. Run independent API persistence/validation tests.
5. Run distinct A–L synthetic end-to-end scenarios.
6. Run bounded stress/robustness cases.
7. Run independent hand calculations for unit conversion, quadrature, Bragg transform, stoichiometry, impact ratios and material balance.
8. Record original failures; fix only confirmed product defects; run regressions.
9. Run full original and independent suites; verify raw archive checksum.

## Coverage caveats

Automated browser automation against a real browser and manually operated visual review were unavailable. Frontend checks use React Testing Library in jsdom plus a production build. Multi-thread concurrent load, heap profiling, interrupted HTTP upload, real instrument/lab data, validated mineral standards, calibration evidence, and process pilot trials were not available and remain not assessable. No authentication exists; authorization testing is not applicable and production use must not assume access control.
