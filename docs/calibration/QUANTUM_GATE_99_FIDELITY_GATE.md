# 99% CZ gate-fidelity acceptance and design budget

## What the 99% gate means

The project now defines a **99.0% minimum Haar-averaged two-qubit CZ gate fidelity** as a hardware acceptance target. It is not a result already achieved. A physical pass requires the one-sided 95% bootstrap lower confidence bound of process-tomography average gate fidelity to be at least 0.99, and the one-sided 95% Wilson lower bound on heralded success probability to be at least 1%.

A simulation maximum, model proxy, ideal control point, or synthetic test fixture cannot pass the physical gate.

## Current design evidence

The active CORNERSTONE SiN300 demonstrator is a passive SiN CROW with quasi-static TiN thermal trimming. It contains no monolithic TFLN layer or fast electro-optic modulator; it is not presently an integrated time-bin CZ gate. The old TFLN XPM calculation remains a scenario study, not a SiN300 device model.

Two existing gate paths are reported separately:

1. **TFLN XPM/parity-readout scenario.** The present dossier-parameter cavity estimate is approximately \(5.28\times10^{-8}\) rad. With a coherent ancilla amplitude of 12 and a 1% Helstrom readout-error target, the required phase separation is approximately 0.1499 rad. The current scenario is about \(2.84\times10^6\) below that phase requirement. This path does not meet the present gate budget.
2. **Two Type-I fusion CZ-equivalent proxy.** The existing analytic proxy is \(F_{CZ}=[1/4+(3/4)V\exp(-2\mu)]^2\), where \(V\) is interference visibility and \(\mu\) is extra-pair mean per source. Its present reference scenario (\(V=0.98,\mu=0.01\)) gives about 94.18%. An illustrative model point (\(V=0.999,\mu=0.001\)) gives about 99.55%, but this is only a parameter-budget example. It is not a measurement, a detector-resolved simulation, or proof that the experiment can achieve those parameters.

At \(\mu=0.001\), this proxy requires \(V\geq0.99531\) just to reach 99%. The model omits several experimental error channels, so the actual engineering budget must include them before a design claim.

## Physical process-tomography gate

The acceptance analyzer is \`tools/audit_cz_process_tomography.py\`. It accepts a measured two-qubit normalized Choi matrix and at least 500 bootstrap reconstructions. It checks:

- timezone-aware measurement date, chip temperature, TE polarization and time-bin operating point;
- 16x16 Choi matrix dimensions, finite values, Hermiticity and unit trace;
- complete positivity (non-negative Choi eigenvalues within numerical tolerance);
- trace preservation under the declared output/reference subsystem ordering;
- exact process-fidelity overlap against the ideal CZ Choi state;
- conversion to average gate fidelity \(F_{avg}=(4F_{process}+1)/5\);
- a one-sided 95% bootstrap lower confidence bound for fidelity;
- the heralded success rate and its one-sided 95% Wilson lower bound;
- device/lot/die/run/calibration provenance and SHA-256 hashes of raw measurement files.

The convention is fixed to \`NORMALIZED_CHO_OUTPUT_TENSOR_REFERENCE_V1\`: normalized Choi state, output system tensor reference/input system, with the computational basis \`EE, EL, LE, LL\`. The trace over the output subsystem must equal \(I/4\).

Prepare real process-tomography data using \`experiments/quantum_gate/process_tomography_template.json\`, keep raw counts beside the JSON file, then run:

\`\`\`bash
python tools/audit_cz_process_tomography.py --input path/to/process_tomography.json
\`\`\`

An audit exits with code 0 only for a measured physical dataset that clears both lower-confidence-bound targets. A result below either target exits nonzero. Synthetic fixtures are used in the software tests and are always explicitly marked non-physical.

## Reproducible model budget

Run:

\`\`\`bash
python tools/quantum_gate_fidelity_budget.py
\`\`\`

This writes \`results/quantum_gate_99_fidelity_budget.json\` with the current XPM phase shortfall, the Type-I fusion proxy reference, an illustrative ≥99% design point, and visibility-versus-multipair boundaries. This report is a design budget only and explicitly keeps the physical process-tomography gate blocked until measured evidence is supplied.

## Remaining hardware upgrades before a real 99% gate claim

- Select and freeze the actual gate architecture. The present SiN300 passive CROW cannot be reported as a monolithic fast time-bin CZ.
- Measure the two-photon interference visibility and source multi-pair statistics over the intended operating band.
- Include detector dark counts, feed-forward, state-preparation and measurement error, spectral/temporal mode mismatch, loss, leakage and erasure handling in the channel model.
- Reconstruct the heralded process from raw counts and bootstrap the full tomography pipeline.
- Demonstrate both the 99% fidelity lower bound and the minimum heralded success-probability lower bound on a named device/run.
- Re-run after fabrication/process variation and independent calibration.

**Current physical gate status: BLOCKED — no measured process-tomography dataset is committed.** The 99% number is an acceptance threshold, not a current performance claim. The broader project remains NOT FABRICATION READY.
