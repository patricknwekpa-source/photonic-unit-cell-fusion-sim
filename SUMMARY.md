# Project Summary

This repository contains exploratory simulations and planar GDS layout for a
1550 nm Si3N4 + bonded TFLN photonic unit cell. The illustrative unit-cell
mask is `500 x 250 um`, with separate SiO2 buffer, Si3N4 CROW/bus, TFLN active,
and RF electrode layers.

The GDS package is a clean pre-PDK exploratory layout, not foundry DRC/LVS
signed or fabrication-ready. See [`gds/README.md`](gds/README.md).

## Key results

- The repository's modeled bulk-LiNbO3 chi(3) CROW cross-Kerr case estimates a
  phase of approximately `5.28e-8 rad` at `Q = 1e6`. The associated idealized
  heralded CZ model gives fidelity `0.500`, indicating no useful parity
  information at that phase. This is a model-based result, not a measurement.
- The architecture comparison pivots to 50% type-I linear-optical fusion. At
  the Step 4 baseline (`eta ≈ 0.6018`, `V = 0.98`, SPDC extra-pair mean
  `mu = 0.01` per source), the screening model estimates
  `p_fusion ≈ 0.177`, `p_CZ ≈ 0.0315`, and conditional `F_CZ` proxy
  `≈ 0.942`.
- The fusion comparison model places the crossover against the 75% boosted
  alternative above total per-photon efficiency `eta ≈ 0.816`.

These are model outputs under stated assumptions, not measured device
performance.

## Proven vs simulated

Physically demonstrated components used as inputs include Si3N4 low-loss routing
(3 to 9 dB/m measured), TFLN electro-optic modulation (170 GHz, V-pi-L 3.3 V cm),
TFLN photon-pair sources, the 50% type-I fusion scheme, on-chip two-photon
interference, and SNSPDs above 90% system efficiency. The bonded stack, coupler
geometry, chip-loss budget, and circuit-level visibility and efficiency are
simulated or assumed and have not been measured. See
[`EVIDENCE_ANCHORS.md`](EVIDENCE_ANCHORS.md).

## Verification scope

Run `python verify.py` from the repository root for 14 deterministic regression
checks covering the four Stage 04 quantum-gate scripts. The mode-profile
preflight (`01_mode_profile`), Meep FDTD stage (`02_fdtd_coupler`), and
SAX/JAX CROW circuit stage (`03_crow_circuit`) are outside `verify.py`'s scope.
No physical wafer or bench measurements have been performed.

## Run

```sh
python verify.py
python tools/gds_audit.py
python experiments/bench_fusion/analyze_fusion_data.py experiments/bench_fusion/synthetic_demo.csv
```
