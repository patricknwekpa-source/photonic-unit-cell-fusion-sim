# SiN300 validation status after Step 2 optical coupler screening

Step 5's eight-ring layout/heater candidate and public CORNERSTONE pre-DRC are in the current review branch and CI-verified. Step 7 adds reproducible electrical sensitivity, scalar optical-mode and reduced thermal screening; Step 8 adds pinned full-vector 2-D FEM optical modes, local mesh/domain sensitivity and a FEMwell 2-D heater thermal cross-section screen. The next optical stage adds a reduced local-supermode curved-gap screen and an independently hash-verified official grating-coupler port contract.

Completed in software/CI:
- Heater layer geometry, grid, spacing, contacts and inward lead clearance audits.
- Pinned public-PDK KLayout pre-DRC macro; 22 expected categories and zero marker items in the clean candidate report.
- Electrical resistance/current/power sensitivity across 80–400 µΩ·cm external ALD-TiN literature scenarios (at the illustrative 3 V point: 0.88–4.39 kΩ, 0.68–3.42 mA, 2.05–10.25 mW).
- Scalar TE-like mode estimate from pinned SiN/SiO₂ tables: neff≈1.70670, ng≈2.07686, straight-pair Δneff≈0.008197 (not a bent-ring coupling coefficient).
- Straight parallel-guide supermode splitting diagnostic at the nominal 0.5 µm edge gap.
- A FEMWELL full-vector 2-D Maxwell job for straight strip modes, an 80 µm single-bend curvature approximation, and the straight 0.5 µm-gap pair, with an added 30-to-20 nm core-mesh and 14×12-to-18×16 µm oxide-window sensitivity screen. This still does not solve the actual bent ring-ring/bus-ring coupler.
- A separate FEMWELL 2-D heater/oxide/BOX/silicon thermal cross-section solve, normalized to 1 W/m heater length, with a piecewise-average full-vector thermo-optic mode perturbation. This is local infinite-length behaviour, not an eight-ring thermal model.
- Reduced 2-D layered thermal line-source 8×8 matrix: nominal self resistance about 153.7 K/W, mean modeled neighboring-ring contribution 40.9%, and sensitivity corners.
- Regression tests for these numerical and geometry assumptions.

Implemented in the current PR; latest dedicated FEM CI result still pending:
- The official SiN300 1550 nm grating-coupler GDS and its YAML port metadata are independently pinned by Git blob SHA. The generated candidate checks the 203/0 + 204/0 polygon counts, component identity, vertical SMF-28 fibre port and on-chip TE00 strip_1550nm port. The edge-clearance guard is now derived from the pinned fibre-port coordinate.
- A FEMWELL full-vector 2-D local straight-pair supermode sweep at increasing edge gaps feeds an adiabatic local-supermode integral for ring-ring arcs and tangent bus-ring geometry. It reports the coupling phase integral and ideal lossless cross-power screening estimate. It is explicitly a reduced model, not a 3-D curved-coupler S-matrix, and it must not populate the CROW SAX coupling rates.

Not completed and not claimable from the public data:
- Full-wave 3-D finite curved ring-ring and bus-ring coupler simulation/FDTD and extracted temporal coupling rates. The current local-supermode screen is only a reduced adiabatic approximation.
- Metal-inclusive absorption, thermal-optical feedback and fabrication disorder.
- Silicon-substrate boundary convergence of the oxide-truncated full-vector cross-section screen; the new mesh/window sensitivity screen does not model the actual 3 µm BOX-to-silicon boundary.
- Full 3-D thermal FEM or measured eight-ring heater-to-ring thermal impedance; the 2-D FEMwell cross-section omits curved arc, leads/pads, interface resistance and package boundaries.
- Reconcile the different π-equivalent power estimates from the 2-D FEM cross-section (~225 mW) and the reduced array line-source screen (~385 mW) using converged full-geometry modelling and measurement.
- CORNERSTONE-specific TiN sheet/contact resistance, current-density, temperature and reliability limits.
- Foundry interpretation/acceptance of the 0.9 µm reference vs 2.0 µm recommended width.
- Fabricated heater characterization, full foundry DRC, design review or tape-out approval.

Screening risk flags: the reduced thermal model predicts about 40.9% mean adjacent-ring thermal contribution and about 385 mW/π-equivalent heater power; neither is a foundry-qualified result, but both warrant 3-D FEM and possible heater/control redesign before accepting independent thermal tuning.

Therefore release remains NOT FABRICATION READY. A public pre-DRC pass and successful reduced-model CI do not replace process-specific simulation, measurement or foundry approval.