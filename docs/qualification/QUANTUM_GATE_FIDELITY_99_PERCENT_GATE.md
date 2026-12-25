# 99% conditional average CZ fidelity qualification gate

## What this gate measures

The acceptance target is a **conditional two-qubit average gate fidelity of at
least 0.9900**, relative to an ideal CZ operation and conditioned on a clean
herald in the logical computational subspace. Photon loss and erasure are
reported separately as clean-herald success probability; they are not hidden
inside a conditional fidelity number.

The gate has two independent sides:

1. **Numerical-model verification.** A closed-form average-fidelity calculation
   is cross-checked against an explicit 16-element two-qubit Pauli Kraus
   representation with Gauss-Hermite averaging of the Gaussian controlled
   phase error. The reference comparison and trace-preservation error must
   each be no greater than 2e-12. This validates the implementation of the
   declared channel, not the physics assumptions used to populate it.
2. **Physical gate acceptance.** The conservative one-sided 95% family-wise lower bound from calibrated
   visibility, SPDC extra-pair statistics and phase-noise measurements
   **and** the independent process-tomography lower bound must both be at
   least 0.9900. A separate one-sided family-wise Wilson lower bound on clean
   herald probability must be at least 0.0100. A Bonferroni correction is
   applied across five model inputs, process-tomography fidelity and clean
   herald success (seven estimates total). The measurement data must be
   hashed, independently checked and linked to a gate architecture that has
   passed device-level integration review.

## Declared channel model and scope

The initial model is deliberately explicit so that each assumption can be
replaced rather than hidden:

- Each Type-I fusion stage is represented by a two-qubit depolarizing channel
  with lambda_stage = V * exp(-2 mu), where V is the measured two-photon
  interference visibility and mu is the mean unwanted extra-pair number per
  source per attempt.
- Two independent stages compose to lambda_total = lambda_stage squared.
- A relative controlled-phase error diag(1, 1, 1, exp(i delta)) follows the
  depolarizing channel. The phase error is Gaussian with a measured mean and
  standard deviation.
- The resulting conditional average gate fidelity is calculated from the
  entanglement fidelity using F_avg = (4 F_e + 1) / 5 for a two-qubit
  computational space.

This is a **phenomenological channel approximation**. Visibility and
multi-pair generation do not universally reduce to an isotropic two-qubit
depolarizing channel. Before physical sign-off, the map must be calibrated
against a detector-resolved optical-network/SPDC model and independent
process tomography. The code must not be described as a full optical-network
simulation.

## What the current baseline says

The legacy Type-I fusion screening inputs are V=0.98 and mu=0.01 extra
pairs per source. The initial design-budget screen sets phase error to zero,
an explicitly optimistic assumption. Under the declared channel model, this
gives a conditional average CZ fidelity of approximately **94.21%**, below
the 99% target. The former F_CZ field in the fusion sweep is a proxy and is
not the acceptance metric used by this new gate.

Even with zero phase noise, reaching 99% under this two-stage model requires
approximately:

- per-stage channel parameter lambda_stage >= 0.99331;
- visibility of at least 99.331% if extra-pair generation is zero;
- extra-pair mean mu <= 0.003356 per source if visibility is perfect.

At the current assumed mu=0.01, the required visibility exceeds 100%, so
the current nominal parameter combination cannot reach 99% under this model.
Nonzero phase noise and uncertainty make the target stricter. These are
model-derived design constraints, not validated hardware specifications.

## Evidence required to open the physical gate

The configuration deliberately has no physical calibration or process-
tomography dataset. A physical PASS requires hashed raw calibration data and
a hashed process-tomography JSON file. The calibration tool reads the raw CSV
and derives the number of independent DEVICE samples, sample means and
standard errors. YAML cannot supply or override those measured values.

Use `experiments/quantum_gate/calibration_measurements_template.csv` for the
calibration records. It must contain at least 100 unique DEVICE sample IDs,
a separate REFERENCE-device record with a passing reference check, timezone-
aware timestamps, and consistent device, wafer-lot, die, run, calibration and
measurement-date fields. Each DEVICE row records chip temperature,
wavelength, TE polarization, time-bin separation, total per-photon
efficiency, two-photon visibility, extra-pair mean and phase-error mean/sigma.
The parser validates the run/device provenance and derives means and
standard errors directly from those rows.

The process-tomography JSON is based on
`experiments/quantum_gate/process_tomography_template.json`. Its measured
16×16 normalized Choi matrix and at least 10,000 bootstrap Choi matrices are
checked for Hermiticity, unit trace, complete positivity and trace
preservation. The Choi audit computes process fidelity, Haar-averaged gate
fidelity and the Bonferroni-adjusted lower confidence bound. The JSON must
carry a SHA-256 manifest for unmodified raw detector-count files; the
qualification tool verifies that manifest and matches the Choi data to the
same device, wafer lot, die, run, calibration and measurement conditions as
the calibration CSV.

The process-tomography JSON also carries the integer gate-attempt total and
clean-herald count. At least 1,000 attempts are required, and the separately
corrected Wilson lower bound for clean-herald probability must be at least
1%. Both the model-derived 99% fidelity lower bound and the independent
Choi-derived 99% fidelity lower bound must pass. Architecture integration,
device-level gate testing and reference-stack qualification are additional
mandatory gates.

The calibration CSV template contains headers only. Synthetic Choi matrices
are accepted only by hidden unit-test mode and can never create a physical
PASS. Do not use synthetic measurements, fabricated process-tomography
matrices or test fixtures as device evidence.

## Architecture boundary

The active CORNERSTONE SiN300 branch is a passive eight-ring CROW with
quasi-static TiN thermal trimming. It is not a demonstrated time-bin CZ gate
and does not contain the original monolithic TFLN/RF modulator. This
qualification screen is for a two-fusion Type-I CZ-equivalent model and does
not certify the active SiN300 chip as a quantum gate. A separate, compatible
gate architecture and device-level data are required.

## Reproducibility

Run (with an evidence-root directory when measured files are available):

    python tools/qualify_quantum_gate_fidelity.py --evidence-root path/to/raw_measurement_data

The configured relative paths and SHA-256 values are verified against the
actual files; a hash-shaped string by itself cannot satisfy the evidence gate.
The process-tomography JSON must include the normalized CZ Choi matrix, at
least 10,000 bootstrap Choi matrices, heralded attempt/success counts, device/run
metadata, and a SHA-256 manifest for the raw detector-count files. The
qualification tool runs `tools/audit_cz_process_tomography.py` internally
and uses its computed bootstrap lower bound instead of a manually entered
fidelity percentage.

Then run:

    python -m unittest discover -s tests -p "test_quantum_gate_fidelity.py" -v

The JSON report is written to
results/quantum_gate_fidelity_qualification.json. A numerical-reference PASS
with physical status BLOCKED_MISSING_PHYSICAL_EVIDENCE is an intentional,
honest result—not a 99% physical gate PASS. Fabrication readiness and final
composite-mask release remain independent gates.


## Heralded success requirement

Conditional fidelity is not a yield metric. The physical gate also requires
at least 1,000 CZ attempts, a recorded clean-herald count, and a one-sided
Bonferroni-corrected Wilson lower confidence bound of at least 1% for the
clean-herald success probability. A high conditional fidelity with near-zero
heralded yield therefore fails the combined acceptance rule.


### Bootstrap-tail resolution

The family-wise one-sided 95% Bonferroni correction across seven reported
quantities puts the process-tomography lower percentile at approximately
0.714%. A minimum of 10,000 bootstrap Choi reconstructions gives about 71
samples in that lower tail. The former 500-sample minimum yielded only about
3–4 tail samples and was too coarse for this confidence gate. More bootstrap
replicates reduce percentile Monte Carlo noise; they do not replace a valid
reconstruction model or independent raw detector data.
