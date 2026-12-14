# Milestones 7–8: Simulation, impact, workflow and application

## Integration plan and module boundaries

The modular monolith remains in place. Process Simulation validates a configured graph and preserves measured/configured streams; it does not implement washing, conversion, separation, or recovery transformations without a registered validated stage model. Existing Feedstock Assessment, Pretreatment, Conversion and Optimisation services are called by unified orchestration rather than duplicated. Impact Assessment computes only indicators with sourced input quantities and an explicit process boundary. Reporting serializes the actual API payload and keeps unavailable values visible. The React/Vite client calls the FastAPI API for every analysis and shows partial, error and empty states.

## Process simulation contract

Stages use unique IDs and typed stage types. Edges are material streams with source/destination, optional stream quantities, composition, temperature and provenance. Validation rejects dangling connections, duplicate identifiers and cycles. Values are not defaulted to zero. Stream summaries are per stream (internal streams are not summed into a misleading plant total). Stage status remains partial when transformations are not modelled, even if input/output streams have been configured. A saved scenario has a unique ID and immutable input snapshot; an existing scenario ID cannot be overwritten.

## Impact methods and boundaries

Implemented configured indicators are reported freshwater input, process water demand, recovered-water/process-water ratio, energy/product intensity, feedstock/product ratio, solid waste, wastewater, and energy × emission factor for electricity/thermal terms. Input units are checked. Emission factors require value, compatible unit, geography, source, publication/version, applicability, and method. No factor is supplied by default. The requested boundary and excluded activities are retained in every indicator. This is not a certified life-cycle assessment. No avoided-disposal benefit or comparison is computed without a declared baseline.

## Workflow and reporting

The unified workflow accepts optional stage payloads, returns per-stage status, provenance, a configuration snapshot, module versions, timestamps and partial outputs, and persists the workflow under an opaque ID. It generates a Markdown report with the returned results and exposes report retrieval by ID. Optional evidence absence yields skipped status; it does not invalidate available module results.

## Frontend

`frontend/` contains a React/Vite single-page application with sections for overview, samples, ingestion, diffraction, composition, assessment, pretreatment, conversion, optimisation, simulation, impact and reports/history. The API client centralizes JSON transport and backend error extraction. The UI uses no local scientific calculations; values and status badges originate in API responses. Sample records and measurement analyses are persisted by their backend endpoints. Diffraction/composition result history is not yet persisted independently.

## Known limitations

- No validated process-stage transformation models are currently registered. Simulation therefore validates topology and records supplied streams, but does not calculate plant material/energy performance.
- Simulation scenarios accept explicit stream values and do not auto-connect M5/6 outputs into downstream streams.
- Impact calculations are narrow engineering indicators and do not include upstream life-cycle inventory, water-stress characterization, toxicity, avoided disposal, or baseline comparisons.
- Workflow data ingestion and diffraction/composition coordination are represented as stage records when payloads/provenance are supplied; file import remains separate API calls and is not auto-invoked by the orchestrator.
- The frontend supports XRF CSV/JSON and JSON diffraction profile uploads; it is a demonstration interface rather than a laboratory data-management system.
- Authentication, authorization, multi-user separation, and production deployment hardening are outside this prototype.

## Local development (PowerShell)

From repository root, install backend and start API in one terminal:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

In a second terminal:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open Vite's local URL (usually `http://localhost:5173`). API documentation is at `http://127.0.0.1:8000/docs`. Set `VITE_API_BASE` if the API uses another origin. Run backend tests from repository root with `pytest -q --basetemp=.pytest-tmp`; run UI tests and production build from `frontend` with `npm test` and `npm run build`.
