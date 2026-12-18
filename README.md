# 1550 nm Slow-Light TFLN / Si3N4 Quantum Photonic Unit Cell

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25345209.svg)](https://doi.org/10.5281/zenodo.25345209)
[![Verify](https://github.com/patricknwekpa-source/photonic-unit-cell-fusion-sim/actions/workflows/verify.yml/badge.svg)](https://github.com/patricknwekpa-source/photonic-unit-cell-fusion-sim/actions/workflows/verify.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)

**What this is:** an exploratory 1550 nm Si3N4 + bonded TFLN photonic unit-cell simulation and GDS layout repository.

**What is physically proven:** published components and effects used as inputs are summarized in [Evidence Anchors section A](EVIDENCE_ANCHORS.md#a-physically-proven-anchors-used-as-model-inputs).

**What is simulated or assumed:** the unit-cell integration and device-level performance are summarized in [Evidence Anchors section B](EVIDENCE_ANCHORS.md#b-simulated-or-assumed-not-yet-physically-demonstrated-here).

**Status:** a pre-PDK exploratory layout. It is not fabrication ready or foundry DRC/LVS signed.

**Verify in 60 seconds:**

```bash
pip install -r requirements.txt && python verify.py
pip install -r requirements-gds.txt && python tools/gds_audit.py
python tools/generate_gds_layout.py
```

Short technical note (PDF): [docs/Technical_Note_2026-12-17.pdf](docs/Technical_Note_2026-12-17.pdf)

Next steps: tabletop fusion measurement protocol and replication report templates are in experiments/ and docs/replication/.

## Key physics and architecture findings

- **Native TFLN chi(3) CROW gate ruled out at Q = 1e6 (model):** the CROW and QuTiP calculations
  in [`04_quantum_gate/step2_phase.py`](04_quantum_gate/step2_phase.py) and
  [`04_quantum_gate/step3_cz_qutip.py`](04_quantum_gate/step3_cz_qutip.py)
  estimate a single-photon conditional phase shift of `5.3e-8 rad` at
  `Q = 1e6`, versus a `0.15 rad` threshold for approximately 1% parity-readout
  error. This gives an approximately `2.8e6x` shortfall and a heralded CZ
  fidelity of `0.500` with no parity information.
- **Entangling-stage pivot:** the comparison in
  [`04_quantum_gate/fusion_comparison.py`](04_quantum_gate/fusion_comparison.py)
  supports switching the entangling stage to 50% type-I linear-optical fusion
  on the Si3N4 + TFLN platform:
  `p_fusion = 0.18`, `p_CZ = 0.033`, and modeled fidelity `0.90-0.98` at
  `eta = 0.60`. The 75% boosted fusion approach crosses over above
  `eta = 0.82`.
- The CROW should remain a passive timing/filtering element; it is not currently
  validated as a practical source of native single-photon Kerr phase.
- The type-I fusion screening sweep in
  [`04_quantum_gate/step4_type1_fusion_sim.py`](04_quantum_gate/step4_type1_fusion_sim.py)
  varies per-photon efficiency, interference visibility, and SPDC extra-pair
  mean. Its CSV is
  [`results/type1_fusion_sweep.csv`](results/type1_fusion_sweep.csv), and its
  diagnostic plot is
  [`assets/type1_fusion_fidelity_vs_loss.png`](assets/type1_fusion_fidelity_vs_loss.png).
  It is an analytic screening approximation, not a detector-resolved network
  simulation.

## Physically proven vs simulated

See [`EVIDENCE_ANCHORS.md`](EVIDENCE_ANCHORS.md) for the full separation.

- **Proven components and effects (used as inputs):** Si3N4 routing loss
  (3 to 9 dB/m measured; 5 dB/m in 8-inch foundry films), TFLN electro-optic
  modulation (170 GHz bandwidth, V-pi-L = 3.3 V cm), TFLN photon-pair sources,
  50% type-I fusion and 75% boosted fusion schemes, on-chip Hong-Ou-Mandel
  interference, and SNSPDs above 90% system detection efficiency.
- **Simulated or assumed for this unit cell, not yet measured:** the bonded
  Si3N4/TFLN stack and coupler geometry, CROW dispersion and loss, the 1.5 dB
  chip-loss budget, visibility and efficiency on this circuit, feedforward
  latency, and fabrication yield.
- **Model-only conclusions:** the chi(3) CROW shortfall (5.28e-8 rad at
  Q = 1e6) and the fusion screening outputs in
  [`PREDICTION_SHEET.md`](PREDICTION_SHEET.md).

## Pre-Hardware Prediction Sheet

See [`PREDICTION_SHEET.md`](PREDICTION_SHEET.md) for the dated baseline inputs
and predicted outputs: `p_fusion ≈ 0.1775`, `p_CZ ≈ 0.0315`, and the conditional
`F_CZ` proxy `≈ 0.9418` at `eta ≈ 0.6018`, `V = 0.98`, and `mu = 0.01`.
These are model predictions, not hardware measurements.

![Linear-optical fusion CZ rate vs total efficiency](assets/fusion_vs_loss.png)

## Repository layout

- [`EVIDENCE_ANCHORS.md`](EVIDENCE_ANCHORS.md): measured anchors vs simulated items.
- [`config/`](config/): shared baseline and CZ-test parameters.
- [`04_quantum_gate/`](04_quantum_gate/): cross-phase, QuTiP, and fusion
  comparison scripts plus package-specific notes.
- [`01_mode_profile/`](01_mode_profile/): preflight configuration template;
  solver selection is unset and the effective-index result is intentionally
  `null` until an external eigenmode solver is attached. See
  [`01_mode_profile/README.md`](01_mode_profile/README.md).
- [`gds/`](gds/): planar mask layouts. The all-in-one planar baseline is
  [`gds/monolithic_1550nm_unit_cell.gds`](gds/monolithic_1550nm_unit_cell.gds).
- [`results/`](results/): generated fields, plots, summaries, and comparison
  tables.
- [`assets/`](assets/): simulation-generated plots and project images;
  [`assets/concept/`](assets/concept/) contains concept illustrations only.
- [`experiments/bench_fusion/`](experiments/bench_fusion/): tabletop fusion
  measurement protocol and synthetic demo analysis.
- [`experiments/calibration/README.md`](experiments/calibration/README.md):
  calibration scripts, templates, and self-test.
- [`docs/replication/`](docs/replication/): independent replication report,
  outreach, workflow, and archive metadata.
- [`docs/calibration/`](docs/calibration/): literature-calibration plan.

Key generated fusion reports:

- [`results/04_quantum_gate/comparison_table.md`](results/04_quantum_gate/comparison_table.md)
- [`results/04_quantum_gate/comparison_table.csv`](results/04_quantum_gate/comparison_table.csv)
- [`assets/fusion_vs_loss.png`](assets/fusion_vs_loss.png)

## Project planning and review


- [Project brief](docs/PROJECT_BRIEF.md): purpose, evidence boundary, and current state.
- [Research roadmap](docs/RESEARCH_ROADMAP.md): staged validation gates and future deliverables.
- [Independent technical review checklist](docs/INDEPENDENT_TECHNICAL_REVIEW_CHECKLIST.md).
- [Funding-readiness evidence checklist](docs/FUNDING_READINESS_CHECKLIST.md): programme rules and evidence inventory, not application text.

## Numerical and layout scope

The Meep, SAX/JAX, and QuTiP stages execute real numerical calculations rather
than hardcoded or random curves, but the repository remains an exploratory
baseline rather than a fabrication-ready or measured device qualification.
Acceptance targets, material dispersion, measured loss, device coupling, and
foundry design-rule checks remain inputs to be populated or independently
verified.

The GDSII package uses a `500 x 250 um` unit-cell footprint and layer/datatype
mapping `1/0` SiO2, `2/0` Si3N4, `3/0` TFLN, and `4/0` RF electrodes. The
6-ring all-in-one mask is separate from the existing 4-ring per-layer baseline.

## Running the quantum gate simulation suite

From the repository root:

```powershell
python 04_quantum_gate\step2_phase.py
python 04_quantum_gate\step3_cz_qutip.py
python 04_quantum_gate\fusion_comparison.py
python 04_quantum_gate\step4_type1_fusion_sim.py
```

The scripts use repository-root-relative paths and write comparison artifacts
under [`results/04_quantum_gate/`](results/04_quantum_gate/).
