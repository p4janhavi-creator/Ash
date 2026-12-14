# Regression Report

Initial baseline: backend **107 passed**, frontend **4 passed**, Vite build passed. Final backend run including independent campaign: **142 passed** (107 existing regression tests + 35 independent pytest functions). Independent scenarios: **40 passed**. Existing warning: Starlette TestClient/AnyIO `BlockingPortal` deprecation.

During independent testing, IV-DEF-001 was reproduced and its failure saved before correction. After the small report-store fallback, its isolated regression and all seven system scenarios passed. No assertion was weakened to hide a product failure. Test-authoring corrections (dataset path/schema adapter, floating-point tolerance, response key, missing import) did not change implementation code.

Final regression commands are recorded in `test_results.json`. The full backend suite and independent cases are rerun after all campaign files are added. Raw archive integrity remained the same at MD5 `b2d69b838c3cc728648193c99419432b`; no raw measurement was modified. M3–M8 implementation and validation files remain uncommitted on the original branch.
