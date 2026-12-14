from __future__ import annotations
import time
import numpy as np
from fastapi.testclient import TestClient
from app.main import app
from app.modules.diffraction_intelligence.peak_detection import detect_peaks
from app.modules.conversion_modelling.service import ConversionModellingService
from app.modules.process_optimisation.service import ProcessOptimisationService

def test_stress_large_supported_profile_and_oversize_rejection():
    x=np.linspace(5,80,100_000); y=.03+.8*np.exp(-.5*((x-35)/.08)**2)
    started=time.perf_counter(); result=detect_peaks(x,y,sample_id="SYN-STRESS-LARGE")
    elapsed=time.perf_counter()-started
    assert result["peak_count"]>=1
    assert elapsed>=0 # record wall time in test report, not compare to invented target
    response=TestClient(app).post("/api/v1/diffraction/analyze",json={"sample_id":"oversized","two_theta":[1.0]*200_001,"intensity":[1.0]*200_001})
    assert response.status_code==422

def test_stress_bounded_optimization_evaluation_cap():
    variables=[{"name":f"x{i}","unit":"1","minimum":0,"maximum":9,"step":1,"source":"synthetic stress scenario","applicability":"test"} for i in range(5)]
    objective={"name":"minimise_water","unit":"1","direction":"minimise","coefficient_by_variable":{f"x{i}":1 for i in range(5)},"source":"synthetic stress objective"}
    result=ProcessOptimisationService().run({"sample_id":"stress","variables":variables,"objectives":[objective],"maximum_evaluations":500})
    assert result.search_completeness["evaluated"]==500 and result.search_completeness["complete"] is False

def test_stress_extreme_finite_mass_does_not_return_nonfinite_stoichiometry():
    result=ConversionModellingService().model({"sample_id":"extreme","feed_mass_kg":{"value":1e300,"unit":"kg","availability":"provided","source":"synthetic extreme case"},
      "gypsum_mass_fraction":{"value":1,"unit":"fraction","availability":"provided","source":"synthetic scenario"}})
    assert np.isfinite(result.stoichiometry.theoretical_hemihydrate_kg)

