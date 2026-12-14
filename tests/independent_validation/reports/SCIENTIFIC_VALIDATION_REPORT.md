# Scientific Calculation Validation Report

All numeric inputs below are independent synthetic fixtures or hand calculations. Agreement tests establish arithmetic/software correctness within these cases only, not industrial model validity.

| Calculation | Formula/reference calculation | Independent result | Implementation comparison | Tolerance/status |
|---|---|---:|---:|---|
| ppm to wt% | ppm ÷ 10,000 | 420,000 ppm = 42.0 wt% | 42.0 wt% | 1e-12 relative; pass |
| Profile integrated intensity | Trapezoids over (1,0),(2,2),(4,2),(7,0): 1 + 4 + 3 | 8 intensity·degree | 8 | 1e-12 absolute; pass |
| Bragg wavelength conversion | d=λ₁/(2sin θ₁); 2θ₂=2asin(λ₂/(2d)) | For 30°, λ1=1, λ2=1.2: independently solved | matched | 1e-12 relative; pass |
| Gypsum dehydration | CaSO₄·2H₂O → CaSO₄·0.5H₂O + 1.5H₂O; M: Ca 40.078, S 32.06, O 15.999, H 1.008 g/mol | 172.164 = 145.1415 + 27.0225 g/mol; 2.4 kg pure gypsum theoretical hemihydrate ≈ 2.024 kg | matches computed mass ratio and closure | 1e-10 g/mol closure, 1e-12 relative; pass |
| Stage material arithmetic | 10 kg in − (4+6) kg out | 0 kg difference | stage difference 0 kg | exact fixture arithmetic; stage remains unmodelled |
| Water reuse | recovered/process demand = .6/3 | 0.2 | 0.19999999999999998 | floating point tolerance 1e-12; pass |
| Energy intensity | energy/product = 12/4 | 3 kWh/kg | 3 kWh/kg | 1e-12 relative; pass |
| GHG arithmetic | energy × configured factor, 10 kWh × .2 kg CO₂e/kWh | 2 kg CO₂e | 2 | exact fixture; factor itself synthetic, not an environmental source |
| Pareto feasibility | Feasibility under supplied constraint; no candidate reaches variable≥4 with bounds 1–2 | no feasible point | empty Pareto set | discrete search; pass |

Peak width is a prominence-relative signal width, not a fitted crystallographic instrumental width. Peak matching scores are uncalibrated and not probabilities. No experimental α-HH yield, phase purity, emissions factor, or LCA result was validated.
