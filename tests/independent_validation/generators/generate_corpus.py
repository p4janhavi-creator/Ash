"""Create a deterministic synthetic independent-validation corpus (no real measurements)."""
from __future__ import annotations
import json,math,random
from datetime import datetime,timezone
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
SEED=731942

def make_dataset(dataset_id:str,kind:str,profile:dict,filename:str,holdout=False):
    target=ROOT/("holdout/datasets" if holdout else "datasets")/filename
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(profile,indent=2)+"\n",encoding="utf-8")
    return {"dataset_id":dataset_id,"path":str(target.relative_to(ROOT)).replace("\\","/"),
      "generator_version":"independent-corpus-1.0","seed":SEED,"generation_parameters":profile.get("generation_parameters",{}),
      "purpose":kind,"classification":"synthetic software validation only","created_at_utc":datetime.now(timezone.utc).isoformat(),
      "holdout":holdout,"expected_outputs":profile.get("expected_outputs",{})}

def main():
    rng=random.Random(SEED); np_rng=np.random.default_rng(SEED); records=[]
    # Independently constructed signal cases; these are not product fixtures or mineral truth.
    for name,grid,noise,bg,peaks in [
      ("uniform-low-noise",np.linspace(5,80,751),.015,"flat",[(18.31,.8,.10),(37.42,.55,.22)]),
      ("nonuniform-drift-overlap",np.linspace(8,72,900),.09,"linear",[(26.1,.65,.36),(26.42,.42,.29),(53.8,.20,.8)]),
      ("missing-region-broad",np.r_[np.linspace(6,31,300),np.linspace(39,76,440)],.04,"curved",[(15.7,.4,.5),(48.3,.65,.72)]),
      ("holdout-shifted-noisy",np.linspace(10,65,660),.07,"linear",[(22.52,.75,.16),(43.11,.35,.38)]),
      ("holdout-low-signal",np.linspace(4,70,528),.03,"flat",[(31.8,.06,.25)])]:
        y=np.full(grid.shape,.05)
        if bg=="linear":y+=.0018*(grid-grid.min())
        elif bg=="curved":y+=.0004*(grid-grid.mean())**2
        for center,amp,width in peaks:y+=amp*np.exp(-.5*((grid-center)/width)**2)
        y+=np_rng.normal(0,noise,size=grid.size)
        ds={"data_type":"synthetic_diffraction_profile","sample_id":f"SYN-{name}","two_theta":grid.tolist(),"intensity":y.tolist(),
            "generation_parameters":{"grid_points":len(grid),"noise_sigma":noise,"background":bg,"peaks":peaks},
            "expected_outputs":{"truth_peaks_2theta":[p[0] for p in peaks],"mineral_identity":"none asserted"}}
        records.append(make_dataset(f"DV-XRD-{name}","independent synthetic diffraction algorithm and robustness case",ds,f"xrd_{name}.json",name.startswith("holdout")))
    xrf_cases=[
      ("oxide-complete",[{"analyte":"CaO","value":42,"unit":"wt%"},{"analyte":"SO3","value":39,"unit":"wt%"},{"analyte":"SiO2","value":2,"unit":"wt%"}]),
      ("elemental-missing",[{"analyte":"Ca","value":29,"unit":"wt%"},{"analyte":"S","value":18,"unit":"wt%"},{"analyte":"Fe","value":None,"unit":"wt%","missing_reason":"not measured"}]),
      ("unit-boundary",[{"analyte":"CaO","value":420000,"unit":"ppm"},{"analyte":"SO3","value":390000,"unit":"ppm"}]),
      ("holdout-conflict",[{"analyte":"CaO","value":-2,"unit":"wt%"},{"analyte":"SO3","value":140,"unit":"wt%"}])]
    for name,measurements in xrf_cases:
      ds={"data_type":"synthetic_xrf_record","sample_id":f"SYN-XRF-{name}","composition_type":"oxide" if name.startswith("oxide") or name=="holdout-conflict" else "elemental","measurements":measurements,
          "provenance":{"source_name":"independent synthetic generator","ingestion_format":"json"},"generation_parameters":{"case":name},"expected_outputs":{"synthetic_only":True}}
      records.append(make_dataset(f"DV-XRF-{name}","distinct composition parsing, missingness, unit or invalid-value scenario",ds,f"xrf_{name}.json",name.startswith("holdout")))
    for name,water,energy,recovered,product in [("metered-recovery",2.5,41,1.1,6.2),("no-product",.4,4,None,None),("holdout-factor-gap",1.7,None,.2,1.4)]:
      ds={"data_type":"synthetic_impact_inputs","sample_id":f"SYN-IMPACT-{name}","freshwater_input_m3":water,"process_water_m3":water,
          "recovered_water_m3":recovered,"energy_kwh":energy,"recovered_product_kg":product,"generation_parameters":{"scenario":name},
          "expected_outputs":{"co2e":"unavailable_without_external emission factor"}}
      records.append(make_dataset(f"DV-IMPACT-{name}","distinct water, energy, product and missing-factor impact scenario",ds,f"impact_{name}.json",name.startswith("holdout")))
    manifest={"manifest_version":"1.0","campaign":"ASH2MATERIAL independent validation","classification":"all generated cases are synthetic software validation data, not field/lab observations","seed":SEED,"generator":"tests/independent_validation/generators/generate_corpus.py","datasets":records}
    (ROOT/"DATASET_MANIFEST.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"datasets":len(records),"holdout":sum(d["holdout"] for d in records),"seed":SEED}))
if __name__=="__main__":main()
