# End-to-End Validation Report

Seven system tests exercised scenarios A–L with separate generated sample IDs and synthetic signal/chemistry/stream inputs:

| Scenario | Observed result |
|---|---|
| A complete evidence | XRF/XRD assessment and unified workflow return partial evidence; empty mineral reference registry yields insufficient identification; generated report retrievable after IV-DEF-001 fix |
| B XRF only | Chemical analysis retained; mineralogical result explicitly missing |
| C diffraction only | Diffraction analysis responds; chemistry remains unassessed |
| D no matching reference | No candidate ID or fabricated mineral |
| E conflicting duplicate composition | Measurement-quality dimension exposes conflict |
| F pretreatment uncertainty | Conditional route; benefit claim false without operation evidence |
| G theoretical conversion | Stoichiometry returned; actual conversion yield remains null |
| H infeasible optimisation | All candidates infeasible and Pareto front empty |
| I configured stream balance | Synthetic 10 kg = 4 kg + 6 kg arithmetic closes; simulation stays partial because no stage transformation model exists |
| J impact gaps | Emission indicator unavailable without factor |
| K scenario comparison | Two distinct snapshots receive unique IDs |
| L failure isolation | Invalid graph reports invalid; pre-existing report remains retrievable |

All seven end-to-end test functions pass after regression. These are software scenarios using generated synthetic values and do not establish industrial process validity.
