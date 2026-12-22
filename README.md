# Open 1550 nm SiN300 CROW Photonic Demonstrator

[![Verify](https://github.com/patricknwekpa-source/photonic-unit-cell-fusion-sim/actions/workflows/verify.yml/badge.svg)](https://github.com/patricknwekpa-source/photonic-unit-cell-fusion-sim/actions/workflows/verify.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)

## Active process route

The active design branch targets CORNERSTONE's public SiN300 process at 1550 nm. It is an eight-ring passive coupled-resonator optical waveguide (CROW) with a preliminary TiN thermal-heater candidate.

This is not the original bonded-TFLN/RF architecture. The SiN300 process has no monolithic TFLN film or fast electro-optic RF modulator. Its intended tuning is quasi-static thermal trimming; fast time-bin modulation would require an external electro-optic component.

## Current engineering status

- **Optical layout:** eight R=80 µm, 1.2 µm-wide SiN ring candidates and official 1550 nm grating-coupler geometry. Ring-to-ring and bus-to-ring gaps are 0.5 µm and remain optically uncalibrated.
- **Heaters:** eight preliminary 2.0 µm-wide TiN arc heaters on layer 39/0, with 16 layer-41/0 Al contact pads. The leads route inward to avoid crossing the optical ring. Geometry checks are not thermal or optical qualification.
- **Cladding:** layer 22/0 is intentionally empty in the current candidate. MPW #14 warns that dense waveguide gaps below 600 nm inside opening windows are susceptible to undercuts; the design currently retains the nominal 2 µm SiO2 top cladding pending foundry review.
- **Electrical/thermal model:** a parameterized resistance and power estimate is provided with explicitly assumed TiN resistivity. Temperature rise and thermal crosstalk remain unset until an 8×8 thermal-impedance matrix is supplied from FEM or measurement.
- **Optical model:** an ingestion tool maps even/odd supermode splitting to a coupled-mode rate. No coupling coefficient is inferred from the GDS gap alone.

**Release status: NOT FABRICATION READY.** CI runs the pinned public-PDK KLayout pre-DRC macro and uploads its marker database. That macro is a precheck only; full foundry DRC, optical qualification, thermal qualification, foundry design review and final cell naming remain open.

## Reproducible engineering checks

Install dependencies with `python -m pip install -r requirements.txt` and `python -m pip install -r requirements-gds.txt`, then run `python verify.py`.

Generate and audit the candidate in this order: `python tools/generate_sin300_layer203_candidate.py`, `python tools/audit_sin300_layer203_candidate.py`, `python tools/generate_sin300_heater_test_coupon.py`, `python tools/audit_sin300_heater_test_coupon.py`, `python tools/generate_sin300_ring_heater_candidate.py`, `python tools/audit_sin300_ring_heater_candidate.py`, `python tools/analyze_sin300_heater_electrothermal.py`, and `python tools/analyze_sin300_crow_supermodes.py`. Finish with `python -m unittest discover -s tests -v`.

The GitHub Actions workflow runs these checks, invokes the pinned public CORNERSTONE KLayout pre-DRC macro, audits its marker database, and uploads the generated GDS candidates and model reports as build artifacts.

## Key files

- `config/open_pdk_target.yaml`: pinned CORNERSTONE SiN300 process stack and MPW #14 guidelines.
- `config/open_pdk_architecture.yaml`: active CROW/heater candidate and release blockers.
- `config/sin300_heater_model.yaml`: electrical and thermal model inputs.
- `config/sin300_optical_calibration.yaml`: mode-solver and coupling calibration inputs.
- `tools/generate_sin300_ring_heater_candidate.py`: candidate layer 39/0 and 41/0 geometry plus empty layer-22 export.
- `tools/audit_sin300_ring_heater_candidate.py`: grid, layer, polygon count, spacing, contact overlap and projected-clearance checks.
- `tools/analyze_sin300_heater_electrothermal.py`: resistance/power screening and optional thermal-matrix evaluation.
- `tools/analyze_sin300_crow_supermodes.py`: coupling extraction and eight-ring coupled-mode matrix analysis.
- `docs/fabrication/CORNERSTONE_SIN300_STEP5_RING_HEATERS_AND_CLADDING.md`: engineering assumptions, geometry and remaining qualification steps.

## External sign-off still required

The public PDK does not supply the custom ring heater's contact resistance, current-density limit, thermal-impedance matrix, exact thermo-optic coefficient, or metal-induced optical loss. The optical couplings at the intentional 0.5 µm gaps require eigenmode/supermode or FDTD extraction using the actual SiN300 cross-section. CORNERSTONE must review the custom layout, cladding-window decision, and final top-cell/GDS template, then perform its own design-rule checks.

The MPW #14 live call currently lists a sign-up deadline of 20 January 2027 and a design-submission deadline of 17 February 2027 (both 23:59 UK time); confirm the schedule and costs directly with CORNERSTONE.