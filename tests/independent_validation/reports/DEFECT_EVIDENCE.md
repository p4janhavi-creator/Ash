# Preserved validation failure evidence

## IV-DEF-001 — Workflow report ID cannot be retrieved by report API

- Severity: Medium
- Reproduction: run `pytest -q tests/independent_validation/system_tests/test_end_to_end_scenarios.py::test_scenario_a_full_evidence_workflow_and_report --basetemp=.pytest-tmp` before the correction recorded in the defect register.
- Expected: workflow-generated report ID is retrievable using `GET /api/v1/reports/{report_id}`.
- Actual: HTTP 404; report was written to `workflow_service.report_service.store`, while the endpoint reads `report_service.store`.
- Original result: 1 failed; traceback preserved in the validation session output. The test remains in the suite as a regression test.
- Root cause: unified workflow constructed a second `TechnicalReportService` with an independent store namespace instance.
- Correction: route retrieval will check the workflow report store after the direct report store.
- Regression: the Scenario A end-to-end test above.

## IV-DEF-002 — Development artifacts appear as live dashboard activity

- Severity: Medium (fixed; regression-tested)
- Reproduction: start API against the current development workspace and call `GET /api/v1/dashboard/summary`.
- Expected: test/development results are distinguished from operational sample activity.
- Actual: `total_samples=0`, while the API returned 2 diffraction results, 1 composition result, 1 optimisation run, 20 technical reports and recent synthetic workflows.
- Root cause: dashboard reads shared `data/processed` namespace used by development/test requests, without classification or clean runtime root.
- Evidence: direct live response recorded during validation on 2026-12-14 in this campaign session.
- Correction: `app/services/dashboard_activity.py` classifies artifacts by registered sample ownership and explicit synthetic/demo provenance. Existing counters now count registered real-sample records; synthetic/demo and orphaned records remain visible in separate response sections. Report retrieval remains unchanged, and workflow reports are included in aggregation.
- API response additions: `synthetic_demo` and `orphaned` summaries, including category counters and recent activity; orphan limitations are surfaced. Existing counter keys remain present with registered-real ownership semantics.
- Regression evidence: `tests/unit/test_dashboard_activity.py` covers empty application, unanalysed sample, diffraction+composition, multiple samples, synthetic workflow, orphan records and report retention, mixed activity, historical report retrieval, and complete workflow. `frontend/src/App.test.tsx` verifies distinct UI treatment of synthetic/demo and unassociated activity.
- Verification: backend `pytest -q --basetemp=.pytest-tmp` — 151 passed; frontend `npm test` — 5 passed; `npm run build` — passed. One existing Starlette/AnyIO deprecation warning.
- Data handling: aggregation is read-only; no existing artifact or raw measurement was deleted or rewritten.

## Initial independent-campaign test-authoring issues (not product defects)

- The first corpus test run referenced the holdout XRF file under the development dataset directory and passed corpus wrapper metadata into a strict product schema. Test adapter/path were corrected; product code unchanged.
- A ratio assertion compared floating point values exactly; changed to a numerical tolerance; product code unchanged.
- A test initially expected a `status` key absent by documented peak-detection response schema; corrected to test existing `peak_count` and `result_type`; product code unchanged.
- An independent test had a missing NumPy import; test-only correction.
