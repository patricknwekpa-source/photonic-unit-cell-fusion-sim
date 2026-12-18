# CROW CZ gate test: exact setup

This fusion-comparison package uses a script located under
`04_quantum_gate/`, its reports are under `results/04_quantum_gate/`, and it
uses `config/cz_test_params.yaml`.

Generated plot:

- [`assets/fusion_vs_loss.png`](../assets/fusion_vs_loss.png)

The script generates both `assets/fusion_vs_loss.png` and
`results/04_quantum_gate/fusion_vs_loss.png`.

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


## Additive model-input audit (configuration unchanged)

The current `config/cz_test_params.yaml` values (n_2=1.90\times10^{-19}\,\mathrm{m^2/W}),
(A_{\mathrm{eff}}=0.50\times10^{-12}\,\mathrm{m^2}), and
(\lambda=1550.47\,\mathrm{nm}) imply
(\gamma_0=1.53993\,\mathrm{W^{-1}m^{-1}}) under
(\gamma_0=2\pi n_2/(\lambda A_{\mathrm{eff}})). This agrees with the
configured 1.54 to rounding accuracy.

The Shams-Ansari et al. (2022) paper uses an averaged TE (n_2) of
(1.67\times10^{-19}\,\mathrm{m^2/W}) for its X-cut samples. With this
value substituted only for a sensitivity calculation, while holding this
project's wavelength and mode area fixed, the scalar formula gives
(\gamma_0=1.35351\,\mathrm{W^{-1}m^{-1}}). This is not an automatic
parameter replacement: polarization, crystal cut, material stack, and modal
area must be shown to be comparable first. See
[the full benchmark audit](../docs/calibration/TFLN_N2_MODEL_INPUT_AUDIT.md).

Two pre-existing inconsistencies are recorded but not silently edited:
`chi_required_rad` is 0.01 rad in the configuration while this README quotes
0.15 rad for 1% readout error; and the calibration target catalogue labels the
fitted `gamma0` as `m/W`, whereas the fitter's
(\phi=\gamma_0 P L_{\mathrm{eff}}) convention implies
(\mathrm{W^{-1}m^{-1}}). Resolve these definitions before quoting a
calibrated phase shortfall. No baseline parameter, target value, or existing
calculation was changed by this audit addition.
