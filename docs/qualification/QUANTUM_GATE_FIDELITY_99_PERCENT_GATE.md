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

The configuration in config/quantum_gate_fidelity.yaml deliberately has no
measurement dataset. A physical PASS requires all of the following:

- raw measurement dataset and SHA-256 digest;
- at least 100 independent calibration samples and a passing independent
  reference-device check;
- measured total per-photon efficiency, two-photon visibility, extra-pair
  mean, phase-error mean and phase-error standard deviation, each with a
  standard uncertainty;
- a normalized 16×16 Choi process-tomography JSON file whose SHA-256 is
  verified, with at least 500 bootstrap Choi reconstructions checked for
  Hermiticity, unit trace, complete positivity and trace preservation;
- at least 1,000 gate attempts and clean-herald success counts, audited
  directly from the Choi-tomography input; the corrected Wilson lower bound
  must be at least 1%;
- evidence that the target gate architecture is integrated, that a
  device-level gate test passed, and that the relevant photonic stack has
  been qualified;
- both Bonferroni-corrected one-sided 95% family-wise lower bounds at or above 99%.

Scenario defaults and synthetic unit-test fixtures can validate software
logic only. They cannot populate the evidence fields or pass the gate.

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
least 500 bootstrap Choi matrices, heralded attempt/success counts, device/run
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
