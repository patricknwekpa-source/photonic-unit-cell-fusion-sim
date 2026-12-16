# Pre-Hardware Prediction Sheet

**Baseline date:** 2026-12-16

**Status:** Model predictions only; no physical wafer or bench measurements
are available.

This sheet records expected baseline outputs before hardware validation. Shared
inputs are in [`config/baseline_params.yaml`](config/baseline_params.yaml);
fusion-specific defaults are defined in
[`04_quantum_gate/step4_type1_fusion_sim.py`](04_quantum_gate/step4_type1_fusion_sim.py).

## Type-I fusion baseline

| Input or predicted output | Baseline |
| --- | ---: |
| Wavelength | 1550 nm |
| Chip loss | 1.5 dB |
| Detector efficiency | 0.85 |
| Total per-photon efficiency, `eta` | 0.6018 |
| Two-photon interference visibility, `V` | 0.98 |
| SPDC extra-pair mean per source, `mu` | 0.01 |
| Clean herald probability, one fusion, `p_fusion` | 0.1775 |
| Clean herald probability, two-fusion CZ, `p_CZ` | 0.0315 |
| Conditional two-fusion CZ fidelity proxy, `F_CZ` | 0.9418 |

The screening script uses
`p_fusion = 0.5 * eta^2 * exp(-2*mu)`,
`p_CZ = p_fusion^2`, and
`F_CZ = (0.25 + 0.75 * V * exp(-2*mu))^2`.
These are analytic screening estimates, not detector-resolved network
predictions. The fusion comparison model places the crossover against the
75%-boosted alternative at approximately `eta = 0.816`; see
[`04_quantum_gate/fusion_comparison.py`](04_quantum_gate/fusion_comparison.py).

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
