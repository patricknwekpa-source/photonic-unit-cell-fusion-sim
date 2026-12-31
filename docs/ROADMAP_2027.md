# 2027 development roadmap — Photonic Unit Cell Fusion Simulation

Baseline: active CORNERSTONE SiN300, 1550 nm, passive eight-ring CROW,
quasi-static TiN thermal trim. The original time-bin CZ research model is
a separate architectural track, requiring external fast electro-optic
modulation and calibrated optical components. No fabrication release or
measured gate fidelity is claimed.

## Milestones and exit gates

| Phase | Work | Exit evidence | Dependency |
|---|---|---|---|
| 1 — Reproducible presentation (now) | Publish an auditable animated coupled-mode illustration, narration, source, and limitations. Establish a single evidence dashboard distinguishing design inputs, simulations and measurements. | Source/test pass, reproducible MP4, model labels visible throughout. | None |
| 2 — Finite optical solver validation | Execute real 3-D Meep ring-ring and bus-ring sweeps at 20, 25, 30, 35 px/µm, plus prescribed PML and domain cases. Use isolated high-memory runner; do not recycle retired runner labels. Extract complete port-normalized S-matrices, reflection, loss, symmetry, passivity and converged coupling uncertainties. | All planned comparisons satisfy existing numerical acceptance contracts and raw fields, metadata and hashes are archived; independent solver review. | Issue #32, resource access |
| 3 — Thermal/electrical engineering | Build metal-inclusive loss model and wafer/package-aware 3-D thermal FEM including eight heaters, leads, pads, boundary conditions and process corners. Resolve reduced-model disagreement (~225 vs ~385 mW pi-equivalent scenarios) and ~40.9% neighbor-contribution warning; evaluate isolation and control. | Converged electrothermal response, calibrated 8×8 impedance, credible error bars and process-owner-reviewed drive limits. | Process data, actual stack and lab reference |
| 4 — Calibrated photonic digital twin | Integrate accepted mode/group index, ring-ring/bus coupling, propagation and bend loss, measured heater response and packages. Run tolerances, yield/corner analysis and independent reference comparison. | Traceable data, sequential calibration and blind holdout agreement, uncertainty and sensitivity report. No guessed coupling values enter the baseline. | Phases 2–3; measured coupons |
| 5 — Quantum gate qualification | Specify logical encoding, external fast modulation, heralding, corrections and leakage. Evaluate visibility, multipair noise and phase against independent channel and process tomography evidence. Model conditional gate fidelity separately from success probability. | Existing 99% family-wise lower confidence bound (model and Choi), clean-herald lower bound ≥1%, raw count/calibration provenance, independent review. | Validated components and qualified experimental setup |
| 6 — Foundry release and research demonstration | Confirm current MPW route, quotation, institution/cell naming, close gaps, TiN and cladding decision, fiber/package template, and full foundry DRC. Fabricate coupons before any claim of chip performance. | Foundry written approval, verified final mask, measurement campaign and research report. | Issue #31 and required prior gates |

Milestones are evidence-gated, not guaranteed dates. Confirm the MPW #14
signup/submission schedule directly with CORNERSTONE before planning a
paid run. Do not waive unresolved gates to meet a calendar deadline.

## Additional high-value upgrades

- Versioned data/solver provenance and traceable measurements, with a
  machine-readable evidence dashboard rather than synthetic score inflation.
- Full complex port response, model-order reduction and independent
  simulator cross-check; use only calibrated parameters in system models.
- Tolerance/yield Monte Carlo including gap, width, thickness and heater
  variation, with sensitivity rankings and uncertainty bands.
- Thermal control/identification experiment and realistic packaging/fiber
  plan; add feedback-controller tests only after identifying the plant.
- External peer review and a short reproducible research brief for partners
  and founder applications. Publish raw numeric results and assumptions
  next to every chart.

## Status at roadmap creation

- Public PDK pre-DRC and full-vector 2-D screens are not full foundry or 3-D
  qualification. One prototype mesh does not establish convergence.
- The 94.21% legacy conditional CZ scenario is not measured performance.
  99%+ remains an acceptance target; physical evidence is missing.
- The active passive CROW is not a demonstrated CZ gate.
- **NOT FABRICATION READY.**

See [demo notes](demo/README.md) for scope and reproducibility.
