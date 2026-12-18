# TFLN nonlinear-index benchmark and model-input audit

**Status:** literature scalar comparison added; no raw experimental traces or project-device measurements are included.

## Source and what the numbers mean

Shams-Ansari et al., “Reduced material loss in thin-film lithium niobate waveguides,” *APL Photonics* **7**, 081301 (2022), DOI [10.1063/5.0095146](https://doi.org/10.1063/5.0095146), report:

| Source context | Polarization | Reported (n_2) |
|---|---|---:|
| Auxiliary Z-cut sample, Appendix A | TE (ordinary-axis aligned) | (1.61\times10^{-19}\,\mathrm{m^2/W}) |
| Auxiliary Z-cut sample, Appendix A | TM (extraordinary-axis aligned) | (1.74\times10^{-19}\,\mathrm{m^2/W}) |
| Averaged TE value used for X-cut samples in the main text | TE | (1.67\times10^{-19}\,\mathrm{m^2/W}) |

The paper explains that the auxiliary Z-cut sample had similar waveguide geometry and was selected to reduce uncertainty in the cascaded-(\chi^{(2)}) calculation. The paper uses the averaged TE value for the X-cut samples studied in its main text. It estimates cascaded sum-frequency contributions below 10% for the geometry in that paper. This is a geometry-specific statement, not a correction factor that can automatically be applied to this repository.

The paper's data-availability statement says supporting data are available from the corresponding author upon reasonable request. The CSV added here therefore records only scalar values transcribed from the paper; it does not contain raw resonance scans, pump-probe traces, fitted spectra, or uncertainties.

## Comparison with the current project assumptions

The current `config/cz_test_params.yaml` values remain unchanged:

- (n_2=1.90\times10^{-19}\,\mathrm{m^2/W})
- (A_{\mathrm{eff}}=0.50\times10^{-12}\,\mathrm{m^2})
- (\lambda=1550.47\,\mathrm{nm})
- configured (\gamma_0=1.54\,\mathrm{W^{-1}m^{-1}})

Using the scalar approximation

\[
\gamma_0=\frac{\omega n_2}{cA_{\mathrm{eff}}}
=\frac{2\pi n_2}{\lambda A_{\mathrm{eff}}},
\]

the configured (n_2), wavelength, and mode area imply (\gamma_0=1.53993\,\mathrm{W^{-1}m^{-1}}), which agrees with the configured 1.54 to rounding accuracy.

The selected published scalar benchmark is 13.77% below the project's current (n_2). Holding the project's wavelength and mode area fixed, substituting the literature (n_2) into the same scalar formula gives a sensitivity value (\gamma_0=1.35351\,\mathrm{W^{-1}m^{-1}}). **This is a sensitivity comparison, not a recommended parameter replacement.** The paper's crystal cut, polarization, waveguide cross-section, material stack, and modal overlap must be checked against the proposed device before treating the values as directly transferable.

No pass/fail tolerance is assigned to the 13.77% difference because the cited paper does not provide an uncertainty interval for this scalar value and the device/modal equivalence has not been established.

## Additional consistency issues recorded for review

1. `fit_tfln_xpm.py` fits the coefficient in (\phi=\gamma_0 P L_{\mathrm{eff}}). Under this convention, the fitted coefficient has units (\mathrm{W^{-1}m^{-1}}). The existing `docs/calibration/calibration_targets.csv` labels its `gamma0` unit as `m/W`. The catalogue is deliberately left unchanged; clarify the unit convention before entering a target value.
2. `config/cz_test_params.yaml` sets `chi_required_rad: 0.01`, while `04_quantum_gate/README_fusion_comparison.md` says the phase required for 1% readout error is 0.15 rad. These may represent different criteria, but the difference must be explained before quoting the phase shortfall. The existing values are left unchanged.
3. The CROW model inputs in `config/baseline_params.yaml` are documented as illustrative/unvalidated. A scalar material (n_2) benchmark does not validate the hybrid SiN/TFLN geometry, its mode area, ring coupling, group index, or slow-light scaling.

## Reproducing the audit

From the repository root:

```bash
python experiments/calibration/audit_tfln_model_inputs.py
```

The script prints a JSON audit report and can optionally write one:

```bash
python experiments/calibration/audit_tfln_model_inputs.py --output /tmp/tfln-model-input-audit.json
```

The script checks the source-record schema, recalculates the scalar (n_2\rightarrow\gamma_0) conversion, compares configured and derived (\gamma_0), and flags the catalogue-unit and readout-threshold inconsistencies. Its successful exit means the audit completed; it does **not** mean that the device has passed experimental validation.
