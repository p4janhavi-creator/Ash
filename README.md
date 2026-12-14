# ASH

![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python)
![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi)
![React](https://img.shields.io/badge/Frontend-React-61DAFB?logo=react)
![TypeScript](https://img.shields.io/badge/Language-TypeScript-3178C6?logo=typescript)
![Status](https://img.shields.io/badge/Status-Research%20Prototype-orange)

> A research-oriented platform for analysing gypsum-containing industrial feedstocks through material characterization, diffraction analysis, process modelling, and engineering assessment. ASH brings scientific data processing and configurable engineering workflows together in one modular platform.

---

## Project Overview

ASH is designed to analyse gypsum-containing industrial feedstocks using laboratory measurements and material characterization data.

The platform combines scientific data processing with engineering workflows to support the evaluation of recycled gypsum and related feedstock materials.

It focuses on keeping different sources of material evidence separate, traceable, and interpretable rather than treating every dataset as interchangeable.

### Project Objectives

- Analyse gypsum-containing feedstock data.
- Process and inspect WAXS diffraction datasets.
- Organize material composition and characterization information.
- Assess feedstock suitability using available evidence.
- Model configured pretreatment and conversion calculations.
- Explore process scenarios and resource-impact indicators.
- Generate traceable reports from engineering workflows.

---

## System Architecture

```mermaid
flowchart TD
    A[Industrial Feedstock Data] --> B[Data Ingestion]
    B --> C[Data Validation and Processing]

    C --> D[Diffraction Intelligence]
    C --> E[Composition Intelligence]

    D --> F[Feedstock Assessment]
    E --> F

    F --> G[Pretreatment]
    G --> H[Conversion Modelling]

    H --> I[Process Optimisation]
    I --> J[Process Simulation]

    J --> K[Impact Assessment]
    K --> L[Reports and Dashboard]
```

---

## Core Modules

| Module | Responsibility |
|---|---|
| Diffraction Intelligence | Processes and inspects diffraction data. |
| Composition Intelligence | Organizes material composition information. |
| Feedstock Assessment | Supports evidence-based feedstock evaluation. |
| Pretreatment | Validates configured pretreatment operations and their order. |
| Conversion Modelling | Calculates gypsum dehydration stoichiometry and input-gated mass and energy balances. |
| Process Optimisation | Evaluates configured bounds, constraints, and objective expressions. |
| Process Simulation | Validates process graphs and configured stream connections. |
| Impact Assessment | Calculates selected resource, energy, and waste indicators. |
| Reporting | Produces reports and preserves workflow information. |

---

## Engineering Workflow

```mermaid
flowchart LR
    A[Feedstock Data] --> B[Data Inspection]
    B --> C[Material Characterization]
    C --> D[Feedstock Assessment]
    D --> E[Pretreatment Configuration]
    E --> F[Conversion Calculations]
    F --> G[Process Optimisation]
    G --> H[Process Simulation]
    H --> I[Impact Assessment]
    I --> J[Engineering Report]
```

---

## Key Features

### Diffraction Data Analysis

- WAXS dataset inspection.
- Diffraction profile loading and validation.
- Traceable dataset metadata.
- Separation of diffraction evidence from other material measurements.

### Material Composition Intelligence

Organizes composition-related information to support material characterization and feedstock assessment.

### Pretreatment Configuration

Validates configured pretreatment operations and their execution order.

### Gypsum Conversion Modelling

Uses gypsum dehydration stoichiometry for theoretical conversion calculations.

The reaction considered is:

\[
CaSO_4 \cdot 2H_2O
\rightarrow
CaSO_4 \cdot 0.5H_2O + 1.5H_2O
\]

Calculations are gated by the availability of required input information.

### Process Optimisation

- Evaluates explicitly configured parameter bounds.
- Supports transparent objective expressions.
- Applies configured constraints.
- Generates Pareto solutions and grid-based sensitivity results.

### Process Simulation

- Validates configured process graphs.
- Checks stream connections.
- Detects dangling connections, duplicate identifiers, and cycles.
- Preserves configured stream information.

### Impact Assessment

Calculates selected indicators, including:

- Freshwater input.
- Process water demand.
- Recovered-water to process-water ratio.
- Energy per unit of product.
- Feedstock to product ratio.
- Solid waste.
- Wastewater.
- Energy-related emissions using supplied emission factors.

### Unified Workflow and Reporting

Combines available engineering stages into a workflow and records:

- Execution status.
- Data provenance.
- Configuration snapshots.
- Module versions.
- Timestamps.
- Available stage outputs.

---

## Dataset

### GIPScycle WAXS Dataset

The project includes support for the publicly available GIPScycle WAXS gypsum dataset.

**Dataset characteristics:**

- 1,920 diffraction profiles.
- Associated dataset metadata.
- Intended for studying contaminants in recycled gypsum.

The dataset supports diffraction-based investigation. It should not be treated as direct evidence of FGD gypsum purity or as a dataset for predicting alpha-hemihydrate conversion.

### Data Integrity Principles

- Preserve original source data.
- Retain dataset metadata.
- Keep diffraction, elemental composition, spectral data, and conversion experiments distinct.
- Avoid silent imputation of missing values.
- Maintain traceability of processing and measurement information.

---

## Technical Approach

ASH follows a modular, evidence-oriented engineering approach.

Instead of assuming that every material dataset can support every process calculation, the platform separates characterization evidence from configured engineering models.

This helps distinguish:

- Measured material properties.
- Dataset-derived observations.
- Theoretical stoichiometric calculations.
- Configured process assumptions.
- Calculated engineering indicators.

---

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core application and scientific processing |
| FastAPI | Backend API |
| Pydantic | Data validation and schemas |
| NumPy / Pandas | Numerical and tabular data processing |
| SciPy / scikit-learn | Scientific and analytical utilities |
| React | Frontend application |
| TypeScript | Frontend development |
| Vite | Frontend development and build tooling |
| Pytest | Backend testing |
| Vitest | Frontend testing |

---

## Project Structure

```text
ASH/
│
├── app/
│   ├── api/
│   │   └── routes.py
│   │
│   ├── schemas/
│   │   ├── composition.py
│   │   ├── dataset.py
│   │   └── sample.py
│   │
│   ├── services/
│   │   ├── artifact_store.py
│   │   ├── assessment_store.py
│   │   ├── dashboard_activity.py
│   │   ├── reporting.py
│   │   ├── validation.py
│   │   └── waxs_loader.py
│   │
│   └── main.py
│
├── data/
├── docs/
├── frontend/
├── models/
├── notebooks/
├── scripts/
│
├── tests/
│   ├── fixtures/
│   ├── independent_validation/
│   └── unit/
│
├── DATASET_AUDIT.md
├── pyproject.toml
└── README.md
```

---

## Installation

### 1. Clone Repository

```bash
git clone https://github.com/p4janhavi-creator/Ash.git
cd Ash
```

### 2. Create Virtual Environment

**Windows:**

```bash
python -m venv .venv
.venv\Scripts\activate
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -e ".[dev]"
```

### 4. Download Dataset

```bash
python scripts/download_datasets.py --dataset waxs
```

### 5. Inspect WAXS Dataset

```bash
python scripts/inspect_waxs.py
```

---

## Running the Application

### Backend

```bash
uvicorn app.main:app --reload
```

Backend API:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

### Frontend

Open a separate terminal:

```bash
cd frontend
npm install
npm run dev
```

The frontend development server will display its local URL in the terminal.

---

## Testing

### Backend Tests

```bash
pytest -q --basetemp=.pytest-tmp
```

### Frontend Tests

```bash
cd frontend
npm test
```

### Frontend Production Build

```bash
npm run build
```

---

## Current Scope and Limitations

ASH is a research prototype, and its outputs should be interpreted within the scope of the available evidence and configured models.

- Theoretical conversion calculations do not predict measured industrial yield.
- The conversion model does not distinguish alpha and beta hemihydrate polymorphs.
- Process simulation validates configured topology and streams; it does not independently calculate complete plant performance.
- Optimisation depends on explicitly supplied bounds and constraints.
- Impact assessment is a selected-indicator calculation, not a certified Life Cycle Assessment (LCA).
- Emission calculations require applicable, sourced emission factors.
- The platform is not a production LIMS or a multi-user secured industrial deployment.

---

## Future Enhancements

- Expanded material characterization and analytics.
- Integration of additional verified industrial datasets.
- Validated process-stage transformation models.
- More comprehensive process performance simulation.
- Advanced process optimisation.
- Expanded environmental impact assessment.
- Improved engineering reports and visualization.
- Data-driven material and process prediction models.

---

## References

- **GIPScycle WAXS Dataset** — Public gypsum diffraction dataset.
- **AutoRAG** — Research on automated retrieval-augmented generation.
- **RAGSmith** — Research on RAG system configuration.
- **RAISE** — Research reference for intelligent system engineering.
- **AutoRAGTuner** — Research on automated RAG tuning.

---

## Author

**Janhavi Patil**

BE Artificial Intelligence & Data Science

Interested in Artificial Intelligence, Data Science, Scientific Computing, Software Engineering, and Industrial Process Innovation.

---

## Support

If you find this project interesting, consider giving the repository a star on GitHub.

It helps support the project and makes the work easier to discover.
