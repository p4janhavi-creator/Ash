"""Generate traceable Milestones 5-6 outputs; no experimental outcomes are fabricated."""
from __future__ import annotations
import json
from pathlib import Path
from app.modules.pretreatment.schemas import PretreatmentPlanner, PretreatmentRequest
from app.modules.conversion_modelling.schemas import ConversionRequest, Quantity
from app.modules.conversion_modelling.service import ConversionModellingService
from app.modules.process_optimisation.service import ProcessOptimisationService

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"data/processed/engineering"
REPORTS=ROOT/"data/reports"

def dump(path: Path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")

def main():
    planner=PretreatmentPlanner(); conversion=ConversionModellingService(); optimizer=ProcessOptimisationService()
    # Real dataset profile is intentionally not treated as mineral reference or gypsum assay.
    pretreat=planner.evaluate(PretreatmentRequest(sample_id="dataset_summary",input_provenance={"scope":"No sample-level verified XRF, mineralogy, contaminant assay or process criteria loaded."})).model_dump(mode="json")
    conv=conversion.model(ConversionRequest(sample_id="dataset_summary")).model_dump(mode="json")
    balance=conversion.material_balance("dataset_summary",feed_mass_kg=Quantity(unit="kg"),gypsum_mass_fraction=Quantity(unit="fraction")).model_dump(mode="json")
    opt=optimizer.run({"sample_id":"dataset_summary"}).model_dump(mode="json")
    fixture=lambda n,u: Quantity(value=n,unit=u,availability="provided",source="synthetic software fixture; not a measured sample")
    synthetic=conversion.model(ConversionRequest(sample_id="SYNTHETIC-PURE-GYPSUM-1KG",feed_mass_kg=fixture(1,"kg"),gypsum_mass_fraction=fixture(1,"fraction"))).model_dump(mode="json")
    dump(OUT/"pretreatment_results.json",pretreat); dump(OUT/"conversion_results.json",{"dataset_assessment":conv,"synthetic_stoichiometric_fixture":synthetic})
    dump(OUT/"material_balance_results.json",balance); dump(OUT/"optimisation_results.json",opt)
    REPORTS.mkdir(parents=True,exist_ok=True)
    (REPORTS/"pretreatment_intelligence_report.md").write_text("# Pretreatment Intelligence\n\nNo operation sequence was selected because verified contaminant/composition evidence, operation performance data, and sourced process criteria are unavailable. No removal benefit is claimed.\n\nDataset result: `not_assessable`. Synthetic software fixtures are not experimental evidence.\n",encoding="utf-8")
    (REPORTS/"conversion_modelling_report.md").write_text("# α-HH Conversion Modelling\n\nThe only implemented calculation is theoretical pure-gypsum stoichiometry:\n\n`CaSO4·2H2O → CaSO4·0.5H2O + 1.5H2O`\n\nMolar masses are computed from IUPAC standard atomic weights (Ca 40.078, S 32.06, O 15.999, H 1.008 g/mol). The pure-gypsum theoretical hemihydrate mass ratio is 0.843, and chemically released water is 0.157 kg per kg gypsum (rounded). Stoichiometry does not distinguish α- from β-hemihydrate polymorphs. These are stoichiometric calculations, not experimental process performance. Process yield, phase purity and product quality remain unavailable without validated models and measurements. Energy, heat capacity, latent heat and equipment efficiency are not assumed.\n\nReference: [IUPAC standard atomic weights](https://iupac.org/what-we-do/periodic-table-of-elements/).\n",encoding="utf-8")
    (REPORTS/"process_optimisation_report.md").write_text("# Process Optimisation\n\nThe implementation uses deterministic bounded grid enumeration and Pareto dominance over user-specified linear objective expressions. No operating limits, candidate settings, or recommended conditions are produced without sourced bounds/objectives/constraints. Prediction objectives are disabled because no validated model adapter, applicability scope and validation evidence are available. Feasibility is only with respect to explicitly configured constraints.\n",encoding="utf-8")
    print(f"Generated outputs under {OUT} and {REPORTS}")

if __name__=="__main__": main()
