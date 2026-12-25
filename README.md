# Open 1550 nm SiN300 CROW Photonic Demonstrator

[![Verify](https://github.com/patricknwekpa-source/photonic-unit-cell-fusion-sim/actions/workflows/verify.yml/badge.svg)](https://github.com/patricknwekpa-source/photonic-unit-cell-fusion-sim/actions/workflows/verify.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)

## Active process route

The active design branch targets CORNERSTONE's public SiN300 process at 1550 nm. It is an eight-ring passive coupled-resonator optical waveguide (CROW) with a preliminary TiN thermal-heater candidate.

This is not the original bonded-TFLN/RF architecture. The SiN300 process has no monolithic TFLN film or fast electro-optic RF modulator. Its intended tuning is quasi-static thermal trimming; fast time-bin modulation would require an external electro-optic component.

## 99% quantum-gate fidelity target

The repository now defines a **99.0% average CZ gate-fidelity acceptance target** with a one-sided 95% confidence requirement and a separate minimum heralded-success-probability gate. This is a target, not a measured result.

The current models do not demonstrate a 99% physical gate:
- The existing Type-I fusion screening proxy gives about 94.18% at its reference inputs (visibility 0.98 and extra-pair mean 0.01 per source).
- A 99%+ proxy scenario is shown only as a design budget; for example visibility 0.999 and extra-pair mean 0.001 gives about 99.55% in that simplified formula.
- The existing TFLN XPM parity-readout scenario remains phase-limited by more than six orders of magnitude.
- The active CORNERSTONE SiN300 architecture is passive and has no monolithic TFLN or fast electro-optic modulator. It is not currently an integrated time-bin CZ gate.

Physical acceptance requires measured process tomography. Use `tools/audit_cz_process_tomography.py` with a provenance-linked normalized Choi matrix, at least 500 bootstrap reconstructions, SHA-256-verified raw counts, and measured heralded success counts. Synthetic test fixtures can never pass the physical gate. See `docs/calibration/QUANTUM_GATE_99_FIDELITY_GATE.md`.

Run `make gate-budget` for the deterministic design budget and software checks. Run `make gate-process-audit PROCESS_TOMOGRAPHY_JSON=path/to/measured_process.json` only after real device data are available.

## Current engineering status

- **Optical layout:** eight R=80 µm, 1.2 µm-wide SiN ring candidates and official 1550 nm grating-coupler geometry. Ring-to-ring and bus-to-ring gaps are 0.5 µm and remain optically uncalibrated.
- **Heaters:** eight preliminary 2.0 µm-wide TiN arc heaters on layer 39/0, with 16 layer-41/0 Al contact pads. The leads route inward to avoid crossing the optical ring. Geometry checks are not thermal or optical qualification.
- **Cladding:** layer 22/0 is intentionally empty in the current candidate. MPW #14 warns that dense waveguide gaps below 600 nm inside opening windows are susceptible to undercuts; the design currently retains the nominal 2 µm SiO2 top cladding pending foundry review.
- **Electrical model:** TiN resistance and power are reported across 80–400 µΩ·cm literature scenarios. These are process-dependent literature values, not CORNERSTONE specifications; contact resistance and safe drive limits remain unknown.
- **Thermal model:** a 2-D layered line-source screen flags ~40.9% mean neighboring-ring contribution. A separate FEMwell 2-D heater cross-section returns ~0.156 K core rise per 1 W/m and a linearized π-equivalent power scenario ~225 mW for the full heater path. Its difference from the separate ~385 mW line-source estimate is an unresolved model risk; neither is a safe operating value or 3-D eight-ring prediction.
- **Optical model:** the baseline scalar TE-like screen is supplemented by a pinned FEMWELL full-vector 2-D Maxwell eigenmode job for the strip, an 80 µm single-bend approximation, and the straight 0.5 µm-gap pair. Neither solver computes the actual finite curved ring-ring/bus-ring coupling or metal absorption; that still requires a full-vector bent-coupler or 3-D FDTD calculation.

**Release status: NOT FABRICATION READY.** CI runs the pinned public-PDK KLayout pre-DRC macro and uploads its marker database. That macro is a precheck only; full foundry DRC, optical qualification, thermal qualification, foundry design review and final cell naming remain open.

## Reproducible engineering checks

Install the base dependencies with `python -m pip install -r requirements.txt` and `python -m pip install -r requirements-gds.txt`, then run `python verify.py`. The optional FEMwell CI job uses the pinned GPL-3.0-or-later dependency in `requirements-femwell.txt` to run full-vector optical eigenmodes with a 30-to-20 nm mesh and expanded-domain sensitivity screen, plus a separate 2-D thermal heater cross-section. The solver adapters are separately identified as GPL-3.0-or-later; the root project remains MIT-licensed.

Generate and audit the candidate in this order: `python tools/generate_sin300_layer203_candidate.py`, `python tools/audit_sin300_layer203_candidate.py`, `python tools/generate_sin300_heater_test_coupon.py`, `python tools/audit_sin300_heater_test_coupon.py`, `python tools/generate_sin300_ring_heater_candidate.py`, and `python tools/audit_sin300_ring_heater_candidate.py`. Then run `python tools/analyze_sin300_heater_electrothermal.py`, `python tools/solve_sin300_scalar_modes.py`, `python tools/analyze_sin300_thermal_line_source.py`, and `python tools/analyze_sin300_crow_supermodes.py`. Finish with `python -m unittest discover -s tests -v`.

The GitHub Actions workflow runs these checks, invokes the pinned public CORNERSTONE KLayout pre-DRC macro, audits its marker database, and uploads the generated GDS candidates and model reports as build artifacts. A separate CI job installs pinned FEMWELL, runs full-vector 2-D optical modes and the 2-D heater thermal cross-section, and uploads both JSON reports.

## Key files

- `config/open_pdk_target.yaml`: pinned CORNERSTONE SiN300 process stack and MPW #14 guidelines.
- `config/open_pdk_architecture.yaml`: active CROW/heater candidate and release blockers.
- `config/sin300_heater_model.yaml`: heater geometry and TiN literature resistivity scenarios.
- `config/sin300_material_properties.yaml`: pinned-PDK SiN/SiO₂ refractive-index tables and explicitly sourced thermal/thermo-optic scenario ranges.
- `config/sin300_optical_calibration.yaml`: CROW supermode and coupling calibration inputs (not yet populated).
- `tools/generate_sin300_ring_heater_candidate.py`: candidate layer 39/0 and 41/0 geometry plus empty layer-22 export.
- `tools/audit_sin300_ring_heater_candidate.py`: grid, layer, polygon count, spacing, contact overlap and projected-clearance checks.
- `tools/analyze_sin300_heater_electrothermal.py`: DC resistance/power scenario estimates.
- `tools/solve_sin300_scalar_modes.py`: scalar TE-like strip and straight-pair mode screen.
- `tools/solve_sin300_full_vector_modes.py`: FEMWELL full-vector 2-D strip/bend/straight-pair mode screen with local mesh/domain sensitivity checks (GPL-3.0-or-later).
- `tools/femwell/run_sin300_thermal_cross_section.py`: FEMWELL 2-D heater/oxide/BOX/silicon thermal cross-section and full-vector thermo-optic perturbation (GPL-3.0-or-later).
- `tools/analyze_sin300_thermal_line_source.py`: reduced 2-D layered thermal/crosstalk screen.
- `tools/analyze_sin300_crow_supermodes.py`: extraction from actual supermode-frequency data and eight-ring coupled-mode matrix analysis.
- `docs/fabrication/CORNERSTONE_SIN300_STEP5_RING_HEATERS_AND_CLADDING.md`: engineering assumptions, geometry and remaining qualification steps.
- `docs/fabrication/CORNERSTONE_SIN300_STEP8_FULL_VECTOR_OPTICAL_FEM.md`: FEMWELL optical solver setup and its qualification boundary.
- `docs/fabrication/CORNERSTONE_SIN300_STEP9_FEM_THERMAL_CROSS_SECTION.md`: heater thermal cross-section method and assumptions.

## External sign-off still required

The public PDK does not supply the custom ring heater's contact resistance, current-density limit, thermal-impedance matrix, exact thermo-optic coefficient, or metal-induced optical loss. The optical couplings at the intentional 0.5 µm gaps require eigenmode/supermode or FDTD extraction using the actual SiN300 cross-section. CORNERSTONE must review the custom layout, cladding-window decision, and final top-cell/GDS template, then perform its own design-rule checks.

The MPW #14 live call currently lists a sign-up deadline of 20 January 2027 and a design-submission deadline of 17 February 2027 (both 23:59 UK time); confirm the schedule and costs directly with CORNERSTONE.

## PDK selection and layer-by-layer audit

The active photonic mask target is the pinned CORNERSTONE 300 nm SiN PDK. SKY130 and GF180MCU are open-source **CMOS electronics** PDKs, not drop-in SiN photonics processes; they may only be considered for a separate controller ASIC. SiEPIC EBeam is a separate silicon-photonics platform and would require an intentional process migration. See `docs/fabrication/PDK_SELECTION_AND_LAYER_QUALIFICATION.md` and `config/pdk_landscape.yaml`.

Run the pinned source-to-layer contract audit with `bash tools/fetch_and_audit_sin300_pdk.sh`. It verifies source Git blob hashes, all process layer IDs/names, the KLayout layer map, DRC macro layer references, the physical stack and the 1550 nm optical cross-section. A source-contract pass is not a GDS DRC or fabrication approval. The audit deliberately reports the layer-100 label-rule conflict for foundry clarification.


## Step 2 optical-coupler screening

The pinned 1550 nm CORNERSTONE grating-coupler GDS **and YAML port metadata** are hash-verified before use. A separate FEMWELL local-supermode screen integrates the position-dependent gap along nominal 80 µm ring-ring and bus-ring arcs. Its report is a reduced adiabatic 2-D screen only; it is not a full 3-D curved-coupler S-matrix and must not populate the CROW SAX coupling rates. See `docs/fabrication/PDK_SELECTION_AND_LAYER_QUALIFICATION.md`.
