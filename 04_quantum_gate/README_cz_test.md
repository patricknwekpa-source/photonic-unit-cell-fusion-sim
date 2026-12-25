# CROW CZ gate test: exact setup

This CZ-test package is kept under
[`04_quantum_gate/`](./) and uses `config/cz_test_params.yaml`; it does not
replace the repository's existing `config/baseline_params.yaml`.

Package parameters: `config/cz_test_params.yaml`. Edit starred values there.

## Install
```
pip install numpy scipy pyyaml qutip sax gdsfactory
micromamba install -y -c conda-forge pymeep      # for 3D FDTD of the CROW unit cell
# optional: Tidy3D (GPU FDTD) or Lumerical if you do not want Meep
```

## Steps
0. Edit `config/cz_test_params.yaml`: replace n0, A_eff, alpha0, Q, n_rings,
   chi_required with your measured or fitted values. Keep every star comment.
1. Linear CROW (SAX, then Meep):
   - Build 3 and 5 ring CROWs, R = 20 um, sweep coupling kappa and loss alpha0.
   - Fit ng(w), beta2(w), Q from transmission; target ng = 77.5, beta2 = 0.
   - Monte Carlo 200 draws of ring radius (+/-0.05%) and width (+/-0.5%).
   - Pass: flat beta2 across the 2 ns pulse bandwidth (~0.6 pm), Q > 1e6 survives jitter.
2. Photon-level cross-phase (numpy/scipy split-step, no FDTD needed):
   `python 04_quantum_gate/step2_phase.py`
   Computes Delta_phi = 2 gamma_eff P_peak L_eff for a single 2 ns photon and the
   cavity estimate Delta_phi = delta_omega_Kerr * tau_photon.
3. Heralded parity readout fidelity (QuTiP):
   `python 04_quantum_gate/step3_cz_qutip.py`
   Helstrom error for the two ancilla branches, reports heralded CZ fidelity and
   the theta needed for 1%, 10%, 0.1% readout error.
4. Validate before quoting anything:
   Fit gamma0 and alpha0 to a measured TFLN XPM dataset (Shams-Ansari 2022) and
   reproduce a slow-light FWM enhancement trend (Monat 2010; Li 2011).
   Report the fit residuals next to the gate prediction.
5. Credibility package:
   - one `results/summary.json` with seeds, tool versions, convergence checks
   - tests for: photon number conservation, energy conservation, mesh/time-step convergence
   - pre-register thresholds in `config/cz_test_params.yaml`
   - rerun one command: `python3 src/run_all.py` (add when Step 1 scripts exist)

## Result already obtained with dossier parameters (generous assumptions)
- S = 35.2, S^2 = 1239, gamma_eff = 1908 /W/m
- single-photon peak power (2 ns) = 6.4e-11 W
- single pass 0.63 mm: 7.7e-11 rad
- cavity Q = 1e6: 5.3e-8 rad
- required for 1% readout error: 0.15 rad  (2.8e6x larger)
- Q needed at this gamma: 1.9e11
- parity fidelity at 5.3e-8 rad: 0.500 (no information)


## 99% acceptance gate (added)

The project-defined two-qubit CZ acceptance target is now 0.99 average gate
fidelity. The original scenario is **not** a pass: the dossier-derived XPM
phase is about 5.28e-8 rad, while the 1% coherent-ancilla Helstrom readout
error target requires about 0.1499 rad for |alpha|=12. This is a phase shortfall
of approximately 2.84e6.

A physical gate pass now requires a measured 16x16 normalized Choi process
matrix, at least 500 bootstrap reconstructions, a one-sided 95% bootstrap
fidelity lower bound >=0.99, a one-sided 95% Wilson heralded-success lower
bound >=0.01, and SHA-256-verified raw measurement files.

Use the template
`experiments/quantum_gate/process_tomography_template.json` and run:

```bash
python tools/audit_cz_process_tomography.py --input path/to/measured_process.json
```

Software tests use synthetic channels only. Their output is explicitly marked
as synthetic and can never set the physical gate pass flag. Full acceptance
criteria and Choi convention are documented in
`docs/calibration/QUANTUM_GATE_99_FIDELITY_GATE.md`.
