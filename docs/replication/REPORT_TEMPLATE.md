# Independent Replication Report

**Replicator:**
**Affiliation (optional):**
**Date:**
**OS:**
**Python version:**
**Package versions:**
**Commit hash:**

## Commands

```sh
git clone https://github.com/patricknwekpa-source/photonic-unit-cell-fusion-sim
cd photonic-unit-cell-fusion-sim
python -m pip install -r requirements.txt
python -m pip install -r requirements-gds.txt
python verify.py
python tools/gds_audit.py
```

## Physics checks (14 automated checks, grouped in 7 rows)

| Check | Expected | Observed | PASS/FAIL |
|---|---:|---:|---|
| Cavity XPM phase at Q=1e6 | 5.28e-8 rad |  |  |
| Q=1e6 threshold shortfall | 1.9e5 |  |  |
| Gaussian split-step phase | 1.44e-10 rad |  |  |
| Heralded CZ fidelity | 0.500 |  |  |
| 1% readout phase | 0.1499 rad |  |  |
| Fusion comparison baseline/crossover | 0.602 / 0.816 |  |  |
| Step 4 baseline | eta=0.6018, p_fusion=0.177469, p_CZ=0.031495, F_CZ=0.941765 |  |  |

## GDS audit checks

Record all 26 checks from `python tools/gds_audit.py`; expected status is PASS
for each geometry check. Attach the full audit table or paste a pass/fail table.

| Area | Expected | Observed | PASS/FAIL |
|---|---|---|---|
| Unit and precision | 1e-6 / 1e-9 |  |  |
| Polygon validity/duplicates/layers/bounds | PASS |  |  |
| Ring, bus, TFLN, electrode, and per-layer checks | PASS |  |  |
| Labels, taper, spiral, and fusion coupon checks | PASS |  |  |

## Manual formula review

- Single-photon peak power `P = hbar*omega/tau_el`: findings:
- Helstrom parity-readout bound `p_err=(1-sqrt(1-|c|^2))/2`: findings:
- Fusion loss scaling and two-fusions-per-CZ count: findings:
- Step 4 fidelity proxy formula and assumptions: findings:

## Conclusions

Free text:

## Discrepancy log

| Item | Observed discrepancy | Likelihood/source | Follow-up |
|---|---|---|---|

## Signature

Replicator signature: ____________________  Date: __________
