# Final Product Validation Report

## Acceptance assessment

| Category | Assessment | Evidence / boundary |
|---|---|---|
| Software correctness | Pass with limitations | 142 backend tests (107 baseline + 35 independent test functions), 40 distinct independent scenarios, 4 UI tests, build pass; not exhaustive fuzzing or line coverage |
| Scientific calculation correctness | Pass with limitations | Independent unit, quadrature, Bragg, stoichiometry, material arithmetic and impact arithmetic cases passed; equations outside these cases remain unaudited |
| Module integration | Pass with limitations | API and workflow scenarios passed; original report retrieval defect fixed; ingestion-to-orchestration still caller-driven |
| End-to-end workflow | Pass with limitations | Distinct synthetic A–L scenarios pass; these do not represent laboratory or industrial evidence |
| Input robustness | Pass with limitations | Type/range/profile caps and selected invalid cases passed; broad fuzzing, concurrency and interruption not run |
| Data integrity | Pass with limitations | Raw WAXS ZIP MD5 unchanged; preprocessing source immutability test passed; local runtime store isolation defect remains |
| Frontend usability | Pass with limitations | UI tests/build pass; visual browser/a11y audit not run; diffraction and Pareto charts absent |
| API reliability | Pass with limitations | Live health/docs/summary passed; focused validation and retrieval pass; no auth or concurrent persistence guarantee |
| Performance | Not assessable | No representative load profile, memory data, stable benchmark or production target |
| Industrial model validation | Not assessable | No pilot measurements, calibrated conversion model, verified real references, equipment limits, or validated emission factors supplied |

## What works

Typed sample/evidence APIs, XRF conversions and assessment evidence separation; diffraction preprocessing and signal feature pipeline; cautious empty-reference behavior; sourced pretreatment gating; pure gypsum stoichiometry; bounded deterministic optimization under supplied bounds; configured impact arithmetic; partial workflow reporting; sample/scenario/report persistence and React/Vite operator surfaces.

## Defects and limits

- IV-DEF-001 (Medium) fixed and regression-tested: workflow report retrieval originally returned 404.
- IV-DEF-002 (Medium) open: shared `data/processed` storage contaminates dashboard activity with development/test artifacts. Live summary showed zero samples but nonzero past analysis/workflow/report counts.
- Process simulation remains a graph/stream validator and arithmetic reporter; it does not calculate unit operation transformations or a plant-wide process balance.
- No authentication, authorization or multi-user separation exists.
- The frontend lacks diffraction plots and Pareto charts, and has not had visual/accessibility/browser review.
- Impact outputs are not LCA results and have no defensible comparative benefit baseline.

## Demonstration readiness

Suitable only for a **controlled software demonstration** that explicitly labels synthetic, theoretical, configured and unavailable values, uses a clean isolated data directory, and avoids presenting simulation as predicted plant behavior. Not ready for operational decisions, production deployment, process design, feedstock acceptance, environmental claims, or validated α-HH yield/purity claims.

## Required real evidence before industrial claims

Acquire licensed and verified phase references; measured XRF/XRD tied to the same batches; instrument calibration/resolution metadata; representative conversion experiments with measured mass/water/energy and phase/product quality; validated equipment constraints; sourced geographically applicable emission factors and declared baseline; and independent model validation with uncertainty characterization.
