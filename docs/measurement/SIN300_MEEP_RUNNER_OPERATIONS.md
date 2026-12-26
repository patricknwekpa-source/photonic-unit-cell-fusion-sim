# SiN300 Meep high-memory runner operations

**Current device status: NOT FABRICATION READY.** This runbook covers runner registration and operation only. It does not certify machine capacity, start a Maxwell solve, or qualify the photonic design.

## Why a dedicated runner is required

The 3-D curved-coupler convergence workflow has two distinct jobs:

- **Hosted preflight:** computes the case plan and Yee-grid dimensions. This is lightweight and runs on GitHub-hosted infrastructure.
- **Meep convergence:** runs the 3-D FDTD cases and requires a repository self-hosted Linux x86-64 runner labelled `meep-3d-highmem-v2`.

The full study contains ten unique physical configurations across mesh, PML, and domain sweeps. Grid-point counts are geometric estimates, not Meep RAM predictions. Do not infer that a machine is sufficiently provisioned from the preflight plan alone.

## Security warning for this repository

This repository is public. GitHub recommends using self-hosted runners only with private repositories because workflows from forked pull requests can execute untrusted code on a self-hosted machine. The current Meep job is restricted to manual `workflow_dispatch`, but this guard must not be weakened to run the Meep job for pull requests or other untrusted events.

Before registering any runner, a repository administrator should review the public-repository risk and the workflow permissions. Use a dedicated, isolated machine or disposable virtual machine for this workload; do not place personal files, credentials, broad network access, or unrelated projects on it. Permit only trusted maintainers to run the manual dispatch, inspect the selected workflow ref before launch, and never expose registration tokens or other credentials in logs or repository files.

See GitHub's current guidance on [adding self-hosted runners](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners) and [assigning custom runner labels](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/apply-labels).

## Register the runner

A repository administrator should:

1. Open the repository's **Settings → Actions → Runners** page and choose **New self-hosted runner**.
2. Select **Linux** and **x64**, then follow the runner version and registration commands shown by GitHub for this repository. Those commands include a short-lived registration token; keep it private and do not paste it into issues, pull requests, logs, or chat.
3. Register the runner for this repository, then add the custom label exactly as shown below. The default labels are also required by the workflow.

Required labels:

- `self-hosted`
- `linux`
- `x64`
- `meep-3d-highmem-v2`

4. Provision and test the system Python environment with Meep and MPB installed. The workflow audit checks the specific APIs used by this repository, the Linux architecture, Python version, CPU affinity, memory telemetry, workspace disk, and cgroup v1/v2 limits.
5. Keep the runner dedicated to trusted repository work. Do not expose a self-hosted runner to untrusted pull-request code or unrelated jobs while it has access to the machine or its files.

GitHub's runner setup page generates the correct download and configuration commands for the selected repository and runner version. Use those generated commands rather than copying an old token or an old runner package command.

## First dispatch: audit only

After the runner is online:

1. Open **Actions → SiN300 3-D coupler convergence study → Run workflow**.
2. Choose `study=all` and leave `preflight_only=true`.
3. Confirm the hosted plan preflight passes and the self-hosted job is assigned to the intended runner.
4. Download and inspect the `sin300-3d-runner-environment-<run_id>` artifact. Confirm the expected OS, architecture, Python, Meep APIs, and valid process-visible resource telemetry. Investigate any failed or unresolved checks before proceeding.

Important interpretation:

- `environment_compatible=true` means software/API and telemetry checks passed. It does not mean the machine has enough memory to run the whole study.
- `capacity_assessment=NOT_ASSESSED` is intentional. The audit does not predict Meep memory demand, runtime, MPI scaling, or scratch use.
- If a cgroup membership path or resource file is unresolved, the audit fails closed; do not work around this by substituting host-only memory/CPU figures.
- Estimate the operational resource budget independently for the selected case group and monitor actual resource use during a controlled run.

## Launching and resuming the numerical study

Only after the audit artifact and an independent resource review are acceptable should an operator dispatch again with `preflight_only=false`.

For a staged execution, use the workflow's `study` selector in this order:

1. `mesh`
2. `pml`
3. `domain`

Review the complete report and checkpoint artifact after each group before proceeding to the next. The workflow supports `study=all` as well, but the staged sequence makes resource behaviour and numerical failures easier to isolate.

If a run is interrupted, use the exact prior run ID in `resume_from_run_id` and repeat the same `study` selection. The runner validates the checkpoint fingerprint and skips only validated completed cases; it rejects mismatched checkpoints. Do not manually combine case reports from different fingerprints.

A completed sweep supports only a numerical convergence statement within this model and the declared comparison tolerances. It does not by itself establish foundry material correctness, physical measurement agreement, or fabrication readiness.

## Stale queued job and runner labels

An older convergence run, ID `51930484068`, was queued using the retired label `meep-3d-highmem`. The current workflow uses `meep-3d-highmem-v2`.

Keep the retired label off the new runner while the old job remains queued. This prevents that stale workflow revision from being assigned to the new machine. The current GitHub connection cannot cancel that historical run; an administrator can review and cancel it from **Actions → SiN300 3-D coupler convergence study** if repository permissions and the UI allow.

Do not add both old and new custom labels merely to clear the queue. Keep the runner bound to the current versioned label and launch a fresh manual run against the current `main` workflow.

## Evidence required after execution

Before claiming numerical convergence, retain and review:

- the runner environment audit artifact;
- the hosted plan artifact;
- the convergence JSON report and checkpoint;
- all ten case records, with no missing or failed cases;
- every adjacent mesh/PML and base-to-expanded-domain comparison;
- the complex S-parameter and modal/flux power deltas against the configured tolerances.

Even if every comparison passes, independent material/substrate review and an independent solver or measured test-coupon comparison remain open qualification gates.

**No 3-D Meep convergence results, foundry approval, or fabrication qualification are claimed by this runbook.**
