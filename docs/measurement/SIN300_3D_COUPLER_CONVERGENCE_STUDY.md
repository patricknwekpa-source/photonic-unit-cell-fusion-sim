# SiN300 finite-3-D curved-coupler convergence study

**Status: convergence plan and runner implemented; physical sweep results not yet executed. The model remains NOT FABRICATION READY.**

This stage adds a reproducible driver and audit for mesh refinement, PML thickness, and computational-domain convergence of the finite 3-D Meep FDTD curved-coupler prototype. It does not change the device geometry, material inputs, or the existing single-mesh report.

## Study design

The plan is pinned in \`config/sin300_3d_curved_coupler_convergence.yaml\`.

| Sweep | Cases | Comparison |
|---|---|---|
| Mesh | 20, 25, 30, 35 px/µm | Adjacent complex S-parameters and modal/flux powers |
| PML | 1.0, 1.5, 2.0 µm at 30 px/µm | Adjacent PML settings, with the physical non-PML domain held fixed |
| Domain | X-only, Y-only, Z-only, and XYZ-expanded at 30 px/µm | Each expanded cell against the base domain |

The PML sweep increases each cell dimension by twice the PML-thickness increment. This preserves the location of the inner PML boundary and avoids conflating thicker absorbing layers with a smaller physical simulation region.

The domain sweep is one-axis-at-a-time first, so the X, Y, and Z boundary sensitivities can be separated. A final simultaneous XYZ expansion checks the combined effect.

## Acceptance criteria

The comparator checks four complex coefficients (\`S11_bus_reflection\`, \`S21_bus_through\`, \`S21_curved_guide_cross\`, and the straight-reference coefficient) and five modal/flux power quantities. Current provisional numerical tolerances are:

- Complex coefficient delta: \`0.01 + 0.02 × max(|S_ref|, |S_candidate|)\`.
- Wrapped phase delta: at most 2 degrees when both coefficients have magnitude at least 0.05.
- Each listed modal/flux power delta: at most 0.01 absolute.

These are declared engineering screening tolerances, not foundry specifications. They must be reviewed before a qualification decision. Mesh comparisons are adjacent refinements; PML comparisons are adjacent thicknesses; domain cases are compared against the base domain. A missing or failed case blocks the corresponding convergence claim.

## Running

The complete study contains ten unique physical configurations after identical baseline cases are deduplicated. Each configuration requires a straight-bus reference solve and a curved-coupler solve. The 30/35 px/µm grids are substantially larger than the existing 8 px/µm prototype, so this workflow is manual and requires a self-hosted runner labelled \`meep-3d-highmem-v2\`. Do not assign the full sweep to a standard GitHub-hosted runner. Verify RAM, scratch space, and runtime on the actual machine before launching \`all\`.

Plan-only validation (no Meep solve):

\`\`\`bash
/usr/bin/python3 tools/run_sin300_3d_coupler_convergence.py --study all --plan-only
\`\`\`

Run one group at a time, or run all groups on the high-memory runner:

\`\`\`bash
/usr/bin/python3 tools/run_sin300_3d_coupler_convergence.py --study mesh
/usr/bin/python3 tools/run_sin300_3d_coupler_convergence.py --study pml
/usr/bin/python3 tools/run_sin300_3d_coupler_convergence.py --study domain
/usr/bin/python3 tools/run_sin300_3d_coupler_convergence.py --study all
\`\`\`

The plan-only output includes each case's estimated Yee-grid dimensions and total grid-point count. These geometry-derived estimates do not include a Meep-specific memory model. The runner writes an incremental checkpoint to \`results/sin300_3d_curved_coupler_convergence.json\` after each case. It preserves each full FDTD report and the exact resolution, PML thickness, and domain dimensions. A failed case is recorded and stops that sweep rather than being silently omitted.


### Resuming an interrupted run

A checkpoint can be resumed on the same machine:

\`\`\`bash
/usr/bin/python3 tools/run_sin300_3d_coupler_convergence.py \
  --study mesh \
  --output results/sin300_3d_curved_coupler_convergence.json \
  --resume
\`\`\`

The runner fingerprints the study YAML, material inputs, base model, scope, cases, comparisons, and SHA-256 hashes of both the convergence runner and the underlying FDTD solver source. It reuses only completed cases whose report metadata, resolution, PDK revision, complex S-parameters and power metrics pass validation. A failed case is retried; previously completed cases are skipped. If the fingerprint differs, resume is rejected rather than silently mixing results from different model settings.

For GitHub Actions, enter the prior workflow run ID in the optional \`resume_from_run_id\` field when dispatching the next run. The workflow downloads that run's checkpoint artifact and passes \`--resume\` automatically when the artifact is present. Use the same study selection as the prior run. If a run ID is supplied but its artifact is unavailable, the workflow stops before launching any FDTD cases. A checkpoint with a different fingerprint also fails closed.

GitHub Actions now separates a lightweight hosted preflight from the actual Maxwell sweep. The preflight runs on `ubuntu-latest` for pull requests, relevant pushes to `main`, and manual dispatches. It prints a case-by-case estimate of Yee-grid dimensions and grid-point counts, then uploads the plan JSON. These are geometric grid-size estimates only; they are not RAM estimates and do not predict actual Meep memory use.

The physical convergence job runs only for a manual dispatch, after the hosted preflight succeeds. It still requires a self-hosted Linux x64 runner carrying the `meep-3d-highmem-v2` label and an existing system Meep/MPB Python installation. Pull-request and push preflights never request or wait for that runner.

### High-memory runner environment audit

Before the convergence cases begin, the self-hosted job runs a standard-library-only host audit:

```bash
/usr/bin/python3 tools/audit_sin300_3d_runner_environment.py \
  --workspace "$GITHUB_WORKSPACE" \
  --output results/sin300_3d_runner_environment.json
```

It checks Linux/x86-64, Python 3.10 or newer, required Meep geometry/source/flux APIs, the modal-decomposition method, and whether CPU, Linux memory, and workspace disk telemetry can be read. The report separates host CPU and RAM figures from process-visible resources. On cgroup v2 and v1 systems it inspects the current process's cgroup and its parent groups, records memory limits/current usage and CPU quotas, and conservatively reports the tightest visible limits. CPU affinity is included when the operating system exposes it. Workspace disk free space is measured from the workspace filesystem. The report also records Python and Meep versions. If the process membership path cannot be mapped safely to the mounted cgroup directory, or a required cgroup file is unreadable, the affected telemetry is marked `UNRESOLVED`; the audit does not substitute host-only RAM or CPU figures for unknown process-visible limits. The same audit can be run locally with `make curved-coupler-runner-audit` when system Meep is installed.

A passing audit means only that the required software interfaces and basic host telemetry are present. It does **not** certify enough memory or disk for a particular sweep, because Meep's true memory use depends on grid allocation, fields, material arrays, PML, runtime behaviour, and build configuration. Resource values are point-in-time observations. If a cgroup limit is detected but current usage cannot be read, the effective available memory is reported as unknown and the audit fails closed rather than falling back to host-only availability. If the cgroup membership path itself cannot be resolved, the effective resource figures are also withheld and the compatibility audit fails closed; this prevents missing mount mappings or unreadable telemetry from being mistaken for an unconstrained process. The report always sets `capacity_assessment = NOT_ASSESSED`, `simulation_executed = false`, and `fabrication_ready = false`; it must not be used as a RAM prediction or convergence result. An audit JSON artifact is retained even when the runner audit fails.

The updated workflow uses the versioned self-hosted label `meep-3d-highmem-v2`. Keep the retired `meep-3d-highmem` label off this runner while the earlier queued workflow run is still pending: that older run was created from a workflow revision that only requests the retired label. This separation prevents the stale queued job from being picked up by the newly registered runner.

The manual workflow dispatch includes a `preflight_only` boolean that defaults to `true`. The first dispatch on a newly registered runner should keep this default: it runs the software/resource audit and uploads the report and plan without launching any FDTD cases. Review the captured resources and independently confirm that the machine is provisioned for the selected sweep before dispatching again with `preflight_only = false`. Turning off preflight-only is an operator decision; it does not change the audit's capacity status or make the reported grid-point count a memory estimate.

## Interpretation and release gate

A completed sweep with all comparisons passing establishes only numerical convergence within the declared tolerance for this model and these ports. It does not establish that the material model is correct, that the external silicon substrate index is foundry-approved, or that the result agrees with an independent Maxwell solver or measured device.

The report therefore always keeps:

- \`fabrication_ready = false\`;
- \`promotion_to_circuit_model_allowed = false\`;
- material dispersion/substrate review incomplete; and
- independent solver or measurement comparison incomplete.

Even if all three numerical sweep groups pass, a separate material-data review and independent-solver or measurement comparison remain required before coupler parameters can be promoted into the eight-ring circuit model.

**This PR adds the study infrastructure only. No 20/25/30/35 px/µm convergence result is claimed until the manual high-memory workflow has completed and its JSON artifact has been audited.**
