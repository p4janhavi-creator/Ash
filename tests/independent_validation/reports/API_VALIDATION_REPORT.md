# API Validation Report

The live server started with `uvicorn app.main:app --host 127.0.0.1 --port 8765`; `/health`, `/docs`, and `/api/v1/dashboard/summary` returned HTTP 200. All **26** registered `/api/v1` routes were enumerated. Focused independent tests exercised sample create/list/read, XRF ingest, composition analysis, diffraction analysis, assessment, measurement history, conversion, optimisation, simulation, scenario persistence/readback, impact, workflow, and report generate/readback.

Validated behaviors include structured 422 responses for malformed profile, invalid unit/upload size, and malformed JSON; duplicate sample/scenario conflict responses; unknown sample/report handling; opaque hashed storage resisting traversal-like identifiers; and no filesystem path/traceback in tested ordinary error responses. Workflow-generated report retrieval initially returned 404 and is fixed by an additive lookup fallback, with E2E regression passing.

Not every route received every payload permutation. Large composition payload is bounded at 5 MB; diffraction arrays are bounded at 200,000 points; process stage/stream/scenario counts have schema caps. There is no authentication or authorization, so cross-user authorization is not assessable. Stores use local JSON files and are not transactionally safe for concurrent production writes. No concurrency/throughput claim is made.
