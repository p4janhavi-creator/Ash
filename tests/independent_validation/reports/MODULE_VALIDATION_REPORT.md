# Module Validation Report

## Campaign results

Independent module tests: **21 passed** after test harness issues were corrected. Independent API tests: **4 passed**. Seven end-to-end test functions cover twelve distinct A–L scenarios; all passed after the report retrieval correction. Three stress cases passed. Overall there are **40 distinct scenarios** exercised by **35 independent pytest functions**. No scientific calculation mismatch was found in the checked calculations.

| Area | Result | What was checked | Limits |
|---|---|---|---|
| XRF ingestion/composition | Pass with limitations | Strict invalid record, ppm→wt%, independent API ingestion and composition | Matrix effects and lab accuracy not validated |
| Diffraction preprocessing/features | Pass with limitations | Source immutability; hand-integrated nonuniform-axis signal area; held-out synthetic peak positions | Synthetic signal does not validate real mineral identification; irregular native grids are rejected by peak detector pending harmonisation |
| Reference intelligence | Pass with limitations | Empty registry, Bragg wavelength conversion, synthetic pattern coverage and non-probability score flag | No real licensed standards/reference accuracy data |
| Feedstock assessment | Pass with limitations | XRF-only missing mineralogy, XRD-only missing chemistry, conflicting duplicate evidence | Real suitability thresholds remain unconfigured |
| Pretreatment | Pass with limitations | Evidence gating, dependency/order, no unsupported benefit claim | No empirical unit operation performance |
| Conversion | Pass for stoichiometry only | Independent atom/molar mass closure and theoretical ratio; unknown gypsum fraction | Does not distinguish α/β or predict conversion/purity |
| Optimisation | Pass with limitations | Infeasible constraints, deterministic repeat, evaluation cap/truncation | Objectives/configuration are user-supplied; no validated plant model |
| Simulation | Pass with major limitation | Graph/stream validation, synthetic inlet/outlet arithmetic, scenario separation | Stage transformations remain unmodelled; result is partial |
| Impact | Pass with limitations | Water reuse, energy intensity, missing emission-factor behavior | Not a life-cycle assessment; no real factor or baseline |
| Reporting | Pass after fix | Unavailable fields, large payload, provenance, report retrieval regression | Generic JSON-backed report; not a signed regulatory report |

Automated existing suite at final regression: 107 passed. Independent module/API/system/stress campaign: 35 unique cases passed after one product fix and test-harness corrections. Frontend: four UI tests passed and production build completed.
