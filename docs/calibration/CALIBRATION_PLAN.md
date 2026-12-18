# Literature calibration plan

## 1. TFLN cross-phase modulation gamma0 and alpha0

Status: implemented; no real input data yet.

- **Input data:** measured TFLN phase shift or nonlinear coefficient versus
  wavelength/power/length, with uncertainty and geometry/material metadata.
- **Script:** `experiments/calibration/fit_tfln_xpm.py`.
- **Expected output:** fitted gamma0 and alpha0 with confidence intervals,
  residual table, and no claim beyond the dataset.
- **Pass criterion:** parameter uncertainties and residuals satisfy a
  pre-registered tolerance; independently measured holdout points are
  reproduced within uncertainty.

## 2. Slow-light four-wave-mixing enhancement trend

Status: implemented; no real input data yet.

- **Input data:** cited slow-light FWM measurements or validated digitized
  figures, delay/group-index or detuning data, and extraction method.
- **Script:** `experiments/calibration/reproduce_slow_light_fwm.py`.
- **Expected output:** trend comparison and uncertainty band.
- **Pass criterion:** normalized enhancement trend falls within digitization
  uncertainty and declared model tolerance; no unvalidated absolute claim.

### Slow-light calibration anchors

- Monat et al., "Four-wave mixing in slow light engineered silicon photonic
  crystal waveguides," Optics Express 18, 22915 (2010):
  https://opg.optica.org/abstract.cfm?uri=oe-18-22-22915
- Li, O'Faolain, Rey, Krauss, "Four-wave mixing in photonic crystal waveguides:
  slow light enhancement and limitations," Optics Express 19, 4458 (2011):
  https://opg.optica.org/abstract.cfm?uri=oe-19-5-4458

"NA" in reference_value means the number must be read from the cited paper
before a fit.

## 3. CROW SAX dispersion versus measured microring transmission

Status: implemented; no real input data yet.

- **Input data:** measured microring/CROW transmission, wavelength calibration,
  loss, coupling, geometry, and material stack.
- **Script:** `experiments/calibration/compare_crow_sax.py`.
- **Expected output:** modeled and measured transmission plots plus fitted
  effective/group-index and loss residuals.
- **Pass criterion:** peak positions and linewidth trend reproduce within
  stated calibration tolerance; discrepancies are reported.


## 4. Published TFLN nonlinear-index benchmark audit

**Status:** scalar literature benchmark transcribed and compared with current model assumptions; no raw literature traces or project-device measurements are included.

- **Source:** Shams-Ansari et al., “Reduced material loss in thin-film lithium niobate waveguides,” *APL Photonics* 7, 081301 (2022), DOI: https://doi.org/10.1063/5.0095146.
- **Selected value:** the paper uses an averaged TE value of (n_2=1.67\times10^{-19}\,\mathrm{m^2/W}) for the X-cut samples in its main text. Appendix A reports (1.61\times10^{-19}\,\mathrm{m^2/W}) for TE and (1.74\times10^{-19}\,\mathrm{m^2/W}) for TM on an auxiliary Z-cut sample with similar geometry.
- **Caveat:** the authors estimate cascaded sum-frequency contribution below 10% for the waveguide geometry studied. The paper states that supporting data are available from the corresponding author upon reasonable request. No raw traces or uncertainty interval are included in this repository.
- **Audit script:** `experiments/calibration/audit_tfln_model_inputs.py`.
- **Benchmark transcription:** `experiments/calibration/data/tfln_n2_literature_benchmark.csv`.
- **Detailed report:** [TFLN nonlinear-index benchmark audit](TFLN_N2_MODEL_INPUT_AUDIT.md).
- **Interpretation:** comparison of a literature scalar with a model input only. It is not a direct measurement of the proposed SiN/TFLN unit cell and is not sufficient to replace the configured value without checking crystal orientation, polarization, mode area, material stack, and model convention.
