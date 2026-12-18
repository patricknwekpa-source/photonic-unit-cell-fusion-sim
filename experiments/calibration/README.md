# Calibration scripts

The calibration scripts are implemented. No real calibration data is in this
repository yet. The CSV files in data/ are templates, not observations.

## Inputs and provenance

- TFLN XPM: provide measured phase versus optical power and interaction length,
  with phase uncertainty, wavelength, sample identifier, and notes. The
  required data and metadata are described in docs/calibration/CALIBRATION_PLAN.md
  under “TFLN cross-phase modulation gamma0 and alpha0”.
- Slow-light FWM: provide cited measurements or validated digitized figures,
  including group-index (or delay/detuning) information, normalized enhancement,
  extraction method, uncertainty, and source citation. See the “Slow-light
  four-wave-mixing enhancement trend” section in the calibration plan.
- CROW/SAX: provide measured microring/CROW transmission, wavelength
  calibration, loss, coupling, geometry, and material-stack information as
  described under “CROW SAX dispersion versus measured microring transmission”.
  The modeled transmission is a separate input to compare_crow_sax.py.

Do not fill any NA reference_value in docs/calibration/calibration_targets.csv
by inference. Read and document a cited source before entering a real reference
value. The scripts do not embed literature values or experimental results.

## Running

From the repository root:

    python experiments/calibration/fit_tfln_xpm.py --input path/to/measured.csv --output-dir path/to/output
    python experiments/calibration/reproduce_slow_light_fwm.py --input path/to/measured.csv --output-dir path/to/output
    python experiments/calibration/compare_crow_sax.py --measured path/to/measured.csv --model path/to/model.csv --output-dir path/to/output
    python experiments/calibration/run_calibration_checks.py

The self-test creates labelled SYNTHETIC fixtures in a temporary directory and
writes no test outputs into the repository. A Python 3.12 environment with
NumPy, SciPy, and Matplotlib is sufficient; no JAX, SAX, or Meep dependency is
required by these scripts.

TEMPLATE or SYNTHETIC data must never be presented as measured data. Outputs
from synthetic fixtures are for testing the software pipeline only. The FWM
comparison checks a qualitative non-decreasing trend and explicitly makes no
unvalidated absolute claim. The TFLN fit is an empirical model fit whose
coefficient definition must be checked before comparing it with a literature
parameter.


## Published TFLN material benchmark audit

A literature scalar benchmark and a reproducible input-consistency audit have
been added. They do not replace measured phase-versus-power data and do not
validate the proposed hybrid device.

From the repository root:

    python experiments/calibration/audit_tfln_model_inputs.py

The audit compares the current CROW/TFLN (n_2) and (gamma_0) assumptions
with the published Shams-Ansari et al. scalar value. It also flags the existing
`gamma0` unit-label and readout-threshold discrepancies for review. It does not
modify configuration values or fill any `NA` calibration target.

The benchmark CSV is a transcription of scalar values from the cited paper,
not its raw experimental data. The authors state that supporting data are
available from the corresponding author upon reasonable request. See
[the detailed audit](../../docs/calibration/TFLN_N2_MODEL_INPUT_AUDIT.md).
