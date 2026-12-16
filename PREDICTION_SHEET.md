# Pre-Hardware Prediction Sheet

**Baseline date:** 2026-12-16

**Status:** Model predictions only; no physical wafer or bench measurements
are available.

This sheet records expected baseline outputs before hardware validation. Shared
inputs are in [`config/baseline_params.yaml`](config/baseline_params.yaml);
fusion-specific defaults are defined in
[`04_quantum_gate/step4_type1_fusion_sim.py`](04_quantum_gate/step4_type1_fusion_sim.py).

## Type-I fusion baseline

Inputs marked "anchor" are bound to published measurements listed in
[`EVIDENCE_ANCHORS.md`](EVIDENCE_ANCHORS.md); inputs marked "assumption" are
chosen for this design and remain to be measured on hardware.

| Input or predicted output | Baseline | Status and anchor |
| --- | ---: | --- |
| Wavelength | 1550 nm | Platform choice (telecom C-band) |
| Chip loss | 1.5 dB | Assumption (packaging + modulator insertion); Si3N4 routing loss itself is measured at 3 to 9 dB/m (Bauters 2011; Zhang 2024) |
| Detector efficiency | 0.85 | Anchor: SNSPD system efficiency above 90% demonstrated (Venza 2025); input kept below the record |
| Total per-photon efficiency, `eta` | 0.6018 | Derived from the two inputs above |
| Two-photon interference visibility, `V` | 0.98 | Assumption within demonstrated on-chip HOM range (Chen 2026; Huang 2025) |
| SPDC extra-pair mean per source, `mu` | 0.01 | Assumption for a TFLN pair source (Maeder 2026; Chen 2025) |
| Clean herald probability, one fusion, `p_fusion` | 0.1775 | Model output |
| Clean herald probability, two-fusion CZ, `p_CZ` | 0.0315 | Model output |
| Conditional two-fusion CZ fidelity proxy, `F_CZ` | 0.9418 | Model output |

The screening script uses
`p_fusion = 0.5 * eta^2 * exp(-2*mu)`,
`p_CZ = p_fusion^2`, and
`F_CZ = (0.25 + 0.75 * V * exp(-2*mu))^2`.
These are analytic screening estimates, not detector-resolved network
predictions. The fusion comparison model places the crossover against the
75%-boosted alternative at approximately `eta = 0.816`; see
[`04_quantum_gate/fusion_comparison.py`](04_quantum_gate/fusion_comparison.py).

## Physical basis of the inputs

- Si3N4 low-loss routing at 1550 nm is measured at 3 to 9 dB/m in high-aspect-ratio
  waveguides and 5 dB/m in 8-inch foundry films (Bauters 2011; Zhang 2024).
- TFLN electro-optic modulation is measured at 170 GHz bandwidth and
  V-pi-L = 3.3 V cm (Wang 2025; Hu 2025), covering the 2 ns time bins.
- Linear-optical 50% type-I fusion and the 75% ancilla-assisted variant are
  established schemes, and type-I fusion has been realized experimentally
  (Bartolucci 2021; Lee 2012; Hauser 2025).

What has not been measured is the integration: the bonded stack, the coupler
geometry, the 1.5 dB chip loss, and the visibility on this circuit. See
[`EVIDENCE_ANCHORS.md`](EVIDENCE_ANCHORS.md) for the full table.

## Native cross-Kerr comparison

The Stage 04 cross-phase and QuTiP scripts predict approximately
`5.28e-8 rad` single-photon conditional phase at `Q = 1e6`, with idealized
heralded CZ fidelity `0.500` at that phase:

- [`04_quantum_gate/step2_phase.py`](04_quantum_gate/step2_phase.py)
- [`04_quantum_gate/step3_cz_qutip.py`](04_quantum_gate/step3_cz_qutip.py)

## Reproduction

Run `python verify.py` from the repository root. The verifier runs 14
deterministic regression checks on the four Stage 04 quantum-gate scripts.
The Step 4 sweep is written to
[`results/type1_fusion_sweep.csv`](results/type1_fusion_sweep.csv).
Predictions depend on the stated model assumptions and do not establish
measured device performance.
