# Replication Protocol: Photonic CZ and Fusion Baseline

Version: `v0.1-baseline`
Repository: `patricknwekpa-source/photonic-unit-cell-fusion-sim`
Estimated runtime: under two minutes on a typical laptop. The checks run locally
and do not require a GPU, network access, or external data files after
dependencies are installed.

## 1. Environment setup

Use Python 3.12 or a compatible version supported by the installed QuTiP and
JAX packages.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

macOS/Linux:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## 2. Run the verification

From the repository root, run:

```sh
python verify.py
```

The verifier locates all scripts and configuration relative to its own
repository-root path. It runs:

- `04_quantum_gate/step2_phase.py`
- `04_quantum_gate/step3_cz_qutip.py`
- `04_quantum_gate/fusion_comparison.py`
- `04_quantum_gate/step4_type1_fusion_sim.py`

Exit code `0` and `RESULT: ALL 14 CHECKS PASSED` indicate the configured
numerical comparisons, paths, output files, and fusion CSV consistency checks
passed.

The stages may also be run individually from the repository root:

```sh
python 04_quantum_gate/step2_phase.py
python 04_quantum_gate/step3_cz_qutip.py
python 04_quantum_gate/fusion_comparison.py
python 04_quantum_gate/step4_type1_fusion_sim.py
```

## 3. Inputs and outputs

Shared project values are in `config/baseline_params.yaml`. The IterSCI CZ
phase and gate stages use the separate `config/cz_test_params.yaml`; neither
file is modified by `verify.py`.

The verification checks representative results within tolerances:

- Cavity XPM phase at `Q = 1e6`: `5.28e-8 rad` (2%).
- Shortfall against the CZ test config's `0.01 rad` threshold: `1.9e5` (2%).
- Gaussian split-step phase estimate: `1.44e-10 rad` (5%).
- Heralded CZ fidelity for the configured tiny phase: `0.500` (0.1%).
- Phase required for 1% parity-readout error at `|alpha| = 12`: `0.1499 rad`
  (2%).
- Fusion-comparison baseline total efficiency: `0.602`, crossover efficiency:
  `0.816` (2%).
- Step 4 screening baseline: `eta = 0.6018`, `p_fusion = 0.177469`,
  `p_CZ = 0.031495`, `F_CZ` proxy `0.941765` (0.2%).

Generated artifacts include `results/04_quantum_gate/step2.npy`,
`results/04_quantum_gate/comparison_table.csv`,
`results/type1_fusion_sweep.csv`, and
`assets/type1_fusion_fidelity_vs_loss.png`.

## 4. Model limitations

The phase and fusion values are outputs of explicit idealized numerical models,
not measured hardware performance. Step 4 is an analytic screening
approximation: it combines chip transmission and detector efficiency, models
visibility and SPDC extra-pair contamination phenomenologically, and assumes
independent fusion attempts for the two-fusion CZ equivalent. It is not a
detector-resolved optical-network simulation. No foundry, fabrication, or
device-level acceptance test is performed.

For independent review, check the formulas and assumptions in the referenced
scripts and both parameter files, especially the single-photon peak-power
estimate, Helstrom parity-readout bound, fusion-loss scaling, and the Step 4
conditional-fidelity approximation.
