# Independent Test Case Catalog

Each of the **40 scenario IDs** maps to a distinct objective; the scenarios are executed by 35 pytest test functions, with seven system test functions covering twelve distinct A–L workflows. Inputs live in `../datasets/` or `../holdout/datasets/`; inline values are labelled synthetic test conditions in the test source. Existing development tests are regression-only and excluded from the independent-case count.

| Test ID | Module/category | Objective and scenario | Expected behavior | Actual/result | Severity/evidence |
|---|---|---|---|---|---|
| IV-ING-01 | Ingestion/validation | Negative and over-range holdout XRF values | Strict record rejects invalid values | Pass | Low; independent module test |
| IV-DIF-01 | Diffraction/holdout | Shifted noisy signal peak positions | Peak positions recover generated centers within stated tolerance | Pass | Low; synthetic oracle only |
| IV-DIF-02 | Diffraction/robustness | Overlap plus drifting background | Coordinator returns structured calculated peak features | Pass | Low |
| IV-DIF-03 | Diffraction/features | Irregular-axis trapezoid area | Computed area equals hand-integrated 8 intensity·degree | Pass | Low |
| IV-DIF-04 | Diffraction/preprocessing | Source immutability during correction/smoothing | Original dataframe remains unchanged and output remains separate | Pass | Medium data-integrity check |
| IV-REF-01 | Reference/empty library | Profile without references | Insufficient evidence and no candidate | Pass | High scientific safeguard |
| IV-REF-02 | Reference/radiation | Monochromatic wavelength conversion | Bragg-law transformed 2θ matches independent solution | Pass | High calculation check |
| IV-REF-03 | Reference/matching | Synthetic reference pattern | Coverage counted; score marked not probability and reference synthetic | Pass | High scientific safeguard |
| IV-COMP-01 | Composition/units | 420000 ppm to wt% | 42.0 wt% using scale conversion | Pass | High calculation check |
| IV-FEED-01 | Feedstock/incomplete | XRF without diffraction | Mineralogy unavailable; no phase inference | Pass | High scientific safeguard |
| IV-PRET-01 | Pretreatment/evidence | Sourced wash plus unsupported separation/dependency reversal | Conditional with no benefit claim; invalid order rejected | Pass | Medium |
| IV-CONV-01 | Conversion/stoichiometry | 2.4 kg pure gypsum | Hand-computed molar balance and theoretical mass agree | Pass | High calculation check |
| IV-CONV-02 | Conversion/missing | Gypsum fraction unknown | Product mass unavailable | Pass | High scientific safeguard |
| IV-OPT-01 | Optimisation/infeasible | No point satisfies configured constraint | All candidates infeasible; empty Pareto recommendation | Pass | High |
| IV-OPT-02 | Optimisation/repeatability | Repeat same deterministic search | Identical candidate response | Pass | Medium |
| IV-SIM-01 | Simulation/balance | Separate 10 kg stream into 4 kg + 6 kg | Difference 0; stage transformation remains unmodelled/partial | Pass | High limitation exposed |
| IV-IMPACT-01 | Impact/calculation | 0.6/3 m³ reuse and 12/4 kWh/kg | 0.2 reuse and 3 kWh/kg | Pass | High calculation check |
| IV-IMPACT-02 | Impact/missing | Energy without emission factor | Emissions unavailable | Pass | High scientific safeguard |
| IV-REPORT-01 | Reporting/size | 100 kB content with unavailable field | Content retained, unavailable visible, no local path injected | Pass | Medium |
| IV-API-01 | API/limits | One-point profile and >200k profile | Structured 422 | Pass | Medium |
| IV-API-02 | API/security | Traversal-like sample identifier in opaque store | Writes remain under store root | Pass | High safeguard |
| IV-API-03 | API/integration | Sample→XRF→composition→assessment→history | IDs/provenance retained, duplicate sample rejected | Pass | High |
| IV-API-04 | API/validation | Invalid unit, oversized CSV, malformed JSON | Structured errors, no filesystem path or traceback | Pass | Medium |
| IV-API-05 | API/isolation | Duplicate immutable scenario, different sample lookup | Conflict and no cross-sample results | Pass | High |
| IV-API-06 | API/path | Encoded traversal-like report ID | Not found/rejected with no path disclosure | Pass | High safeguard |
| IV-E2E-A | System/complete evidence | Synthetic XRF+XRD through assessment, workflow, report | Partial result; no real reference identification | Pass after IV-DEF-001 | Medium integration defect fixed |
| IV-E2E-B | System/XRF only | Chemistry absent diffraction | Chemistry result retained; mineralogy unavailable | Pass | High |
| IV-E2E-C | System/diffraction only | XRD absent XRF | Diffraction works; chemistry unavailable | Pass | High |
| IV-E2E-D | System/no reference | Synthetic signal with empty library | No mineral candidate fabricated | Pass | High |
| IV-E2E-E | System/conflict | Conflicting duplicate composition records | Conflict exposed | Pass | High |
| IV-E2E-F | System/pretreatment | Missing contaminant behavior | Conditional and no removal benefit claimed | Pass | High |
| IV-E2E-G | System/conversion | Pure gypsum theoretical case | Stoichiometry only, process model unavailable | Pass | High |
| IV-E2E-H | System/optimisation | Impossible temperature constraint | No feasible candidate returned | Pass | High |
| IV-E2E-I | System/simulation | Explicit material/water streams | Per-stage mass difference 0; no transformation prediction | Pass with limitation | High |
| IV-E2E-J | System/impact | Energy without emission factor | Emissions unavailable | Pass | High |
| IV-E2E-K | System/scenarios | Two distinct stage graphs/config snapshots | Unique scenario IDs and snapshots | Pass | Medium |
| IV-E2E-L | System/failure isolation | Invalid simulation and existing report | Invalid status; earlier report remains retrievable | Pass | Medium |
| IV-STR-01 | Stress/profile | 100k point signal plus API limit case | Detector returns; API rejects over-limit request | Pass | Low; wall time recorded separately |
| IV-STR-02 | Stress/optimisation | 5 variables, 100k grid with 500 evaluation cap | Search reports truncation at 500 | Pass | Medium |
| IV-STR-03 | Stress/numeric | 1e300 kg finite mass | Theoretical result remains finite | Pass | Medium |

Initial independent execution had 4 failures: three test-authoring/adapter issues were corrected without product changes; one product report-retrieval defect was preserved as IV-DEF-001, corrected after recording, and regression-tested. A transient missing NumPy import was also a test-authoring issue, not a product defect. The final scenario catalog has 40 passes, 0 failures, 0 blocked, and 0 skipped. Four files are marked holdout; only two have dedicated initial holdout tests and passed, while two remain not exercised.
