# Milestones 5–6: Engineering intelligence

## Architecture

`pretreatment` validates only caller-configured operations and their ordering. `conversion_modelling` computes the pure gypsum dehydration stoichiometry and exposes input-gated mass and energy balance functions. `process_optimisation` enumerates explicit sourced bounds, evaluates transparent linear objective expressions, checks supplied constraints, and returns the Pareto set plus grid sensitivity. `engineering_pipeline` coordinates the existing Feedstock Assessment service with these modules and retains partial outputs when inputs are missing. FastAPI routes delegate calculation to the services.

## Scientific calculation and limits

The reaction is `CaSO4·2H2O → CaSO4·0.5H2O + 1.5H2O`. Molar masses are computed from Ca 40.078, S 32.06, O 15.999, H 1.008 g/mol. The theoretical hemihydrate to gypsum mass ratio is the product molar mass divided by gypsum molar mass; released water is computed from 1.5 water moles per gypsum mole. Atomic weights are attributed to the [IUPAC/CIAAW periodic table](https://iupac.org/what-we-do/periodic-table-of-elements/). The calculation assumes complete dehydration of the independently quantified pure gypsum fraction. This reaction stoichiometry does not distinguish α- from β-hemihydrate polymorphs, and does not predict measured yield, reaction kinetics, phase purity, crystal morphology, particle size, or moisture.

Thermal calculations use `Q = m cp ΔT`; latent heat uses `Q = m L` only when both quantities are supplied with sources. These are configured heat terms, not equipment energy consumption; losses and efficiency are not inferred. A material closure is reported only when complete total input and total output masses are supplied. Otherwise closure remains unavailable.

## Pretreatment and optimisation assumptions

Operation benefits are unclaimed unless operation-specific evidence is attached. Route status is conditional when an operation lacks evidence or inputs and not assessable when no route is configured. No industrial operating bounds are provided by default. Grid search is deterministic; an objective expression is a user-configured calculation, not an empirical conversion model. Conversion and quality objectives are disabled unless the request supplies a validated, versioned, scoped linear objective model with objective-specific validation evidence. Feasibility only means the supplied constraints passed. Pareto ranges are sensitivity results, not statistical uncertainty or confidence intervals.

## Future validation needs

Practical process predictions require traceable licensed mineralogy and composition, representative experiments, measured process conditions and complete stream balances, model calibration/validation across a stated applicability domain, uncertainty characterization, and independently sourced equipment and safety limits. No synthetic fixture in tests is experimental validation.

## Run

From the repository root, `python scripts/run_milestones5_6.py` generates JSON under `data/processed/engineering/` and Markdown reports under `data/reports/`. If direct script imports are not configured in the environment, use PowerShell `$env:PYTHONPATH='.'; python scripts/run_milestones5_6.py`. Run tests with `pytest -q --basetemp=.pytest-tmp`.
