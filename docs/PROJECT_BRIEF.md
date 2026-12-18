# Project brief: exploratory integrated quantum-photonic unit cell

**Snapshot date:** 18 December 2026  
**Status:** simulation and layout exploration; calibration software in place; no measured project-device data.

## Project in one sentence

An open, simulation-first exploration of a 1550 nm silicon-nitride (SiN) and thin-film lithium-niobate (TFLN) photonic unit cell for time-bin quantum-photonic processing, with explicit separation between literature-based inputs, model predictions, and device properties that remain unmeasured.

## Problem being explored

Integrated quantum photonic systems need low-loss routing, stable optical interference, sources and detectors, and controllable optical operations. A proposed hybrid SiN/TFLN architecture could combine SiN routing and resonant delay/filtering structures with TFLN electro-optic control. Whether this particular combination and geometry can meet useful device-level requirements is an open engineering and experimental question.

The project is therefore not presented as a completed quantum processor. It is an attempt to make the architecture, assumptions, trade-offs, and tests reproducible enough that other researchers can evaluate them.

## What the repository currently contains

- Numerical models using NumPy/SciPy, SAX/JAX, Meep, and QuTiP for different parts of the exploratory design.
- A coupled-ring optical-resonator (CROW) model and related dispersion/transmission outputs using explicitly documented illustrative inputs.
- An exploratory GDS layout with geometry-audit tooling. The layout is pre-PDK and is not signed off for fabrication.
- A linear-optical fusion comparison and a documented pivot away from relying on a native single-photon Kerr phase that the current model estimates to be inadequate under its stated assumptions.
- Calibration scripts for TFLN cross-phase modulation (XPM), slow-light four-wave mixing (FWM), and measured-versus-modelled resonator transmission.
- A literature scalar benchmark audit for TFLN nonlinear index and automated software checks. The benchmark transcription is not raw data and is not a measurement of this project's device.

See [Evidence Anchors](../EVIDENCE_ANCHORS.md), [Prediction Sheet](../PREDICTION_SHEET.md), [calibration plan](calibration/CALIBRATION_PLAN.md), and [TFLN benchmark audit](calibration/TFLN_N2_MODEL_INPUT_AUDIT.md) for the provenance and limitations behind these statements.

## Current evidence boundary

| Category | What can be said now | What cannot yet be claimed |
|---|---|---|
| Literature inputs | Published effects and component results are cited as model inputs. | That those results have been reproduced in this repository's device geometry. |
| Numerical software | Scripts execute and the automated Python 3.12 workflow passes. | That passing software tests prove the physical model is correct. |
| Synthetic fixtures | They test parsers, fitting paths, output generation, and template handling. | That synthetic records are measurements or scientific validation. |
| Optical architecture | A candidate SiN/TFLN layout and coupled-mode models exist. | That the stack, couplers, loss, dispersion, yield, or quantum performance have been measured. |
| GDS layout | Geometry generation and repository audit checks run. | Foundry DRC/LVS approval, PDK compliance, or fabrication readiness. |
| Independent review | Review questions and evidence are being prepared. | Endorsement or validation by an external researcher until one has actually reviewed the work. |

## The research contribution being tested

The immediate contribution is a transparent, reproducible workflow for evaluating an integrated photonic architecture before claiming that it works in hardware. It includes negative results and design pivots rather than hiding them, tracks the assumptions that dominate predictions, and adds calibration entry points for real data.

The longer-term contribution would be stronger if independent users can reproduce the calculations, find model weaknesses, and use the workflow as a starting point for their own photonics studies. That wider adoption is a goal to test, not an outcome already achieved.

## Potential public value and how to test it

A freely accessible and well-documented simulation/calibration workflow may help students and research groups learn how integrated quantum photonic designs are evaluated without first needing access to a fabrication run. The project has not yet demonstrated that it lowers research costs or has been adopted by external groups.

Evidence to collect:
- feedback from at least one independent photonics researcher on the technical model;
- a real, permission-cleared dataset or traceable source extraction with units and uncertainties;
- a reproducible comparison with held-out observations;
- evidence that an external student or research group can run the workflow and report useful feedback.

## What further support would unlock

The next useful support is staged de-risking, not an immediate claim that the full chip is ready to fabricate:

1. Independent technical review of equations, material parameters, units, and the current model thresholds.
2. Access to suitable experimental data, including a documented request for supporting data where the paper says they are available on request, or a collaboration with a laboratory that can provide appropriately characterized measurements.
3. Recalibration of the XPM and CROW models against data that actually match the crystal cut, polarization, geometry, material stack, and wavelength assumptions.
4. A reviewed model update, uncertainty report, and reproducible example that an external group can run.
5. Only after these gates, a decision about PDK-specific layout review and any supervised fabrication/measurement work.

No funding amount or equipment cost is stated here because no current vendor quotation, lab quotation, or agreed institutional access plan is recorded in this repository. Any future budget should be derived from actual scoped quotes.

## What success would look like

The first meaningful success is not a bigger layout or another synthetic demo. It is one independently reviewed result that compares a clearly specified model quantity against real, traceable experimental evidence, with uncertainty and a documented explanation of any mismatch.

A stronger later success would be an external group reproducing that result using the repository and providing documented feedback.
