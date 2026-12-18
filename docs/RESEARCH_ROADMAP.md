# Research roadmap and evidence gates

**Status:** proposed work plan; none of the future milestones below is claimed as completed.

The roadmap is deliberately staged. A later stage should not be described as achieved until its evidence exists.

## Gate 0 — resolve definitions before interpreting calibration outputs

**Purpose:** ensure the existing quantities being compared mean the same thing.

Actions:
- Reconcile the gamma0 unit label in docs/calibration/calibration_targets.csv with the convention in fit_tfln_xpm.py, where φ = γ₀ P L_eff gives γ₀ units of W⁻¹m⁻¹.
- Explain the difference between chi_required_rad: 0.01 in config/cz_test_params.yaml and the 0.15 rad figure described as the approximately 1% readout-error threshold in 04_quantum_gate/README_fusion_comparison.md. Do not choose one silently.
- Confirm the definition and units of each attenuation parameter (power versus field/amplitude convention; dB/m versus inverse metres) before comparing losses across scripts.
- Check whether the parameter values refer to the same wavelength, crystal cut, polarization, waveguide geometry, and mode normalization.

**Evidence to retain:** reviewed equation sheet, unit table, and a change log explaining any later parameter updates.

**Gate condition:** no unresolved unit or threshold ambiguity in the result being presented.

## Gate 1 — source a real TFLN nonlinear-response dataset

**Purpose:** move from a scalar literature comparison toward a reproducible calibration.

Actions:
- Start from the cited Shams-Ansari et al. paper (DOI 10.1063/5.0095146). The paper's supporting-data statement says underlying supporting data are available from the corresponding author upon reasonable request. Any request or response should be recorded accurately; do not imply that data have been received before they have.
- Confirm the dataset's crystal cut, polarization, orientation, wavelength, waveguide cross-section, launched power calibration, measurement method, and uncertainty.
- Keep raw files unchanged. Create a separate normalized CSV with a source record, extraction method, units, uncertainty, and notes.
- If only a published figure can be digitized, mark the data as digitized-from-figure and estimate/report digitization uncertainty. Do not call digitized values raw measurements.
- Keep the material n₂ comparison distinct from the fitted effective γ₀ in the project's phase model. They are connected only through a specified physical model and mode-area assumptions.

**Evidence to retain:** source citation, raw-data permission or source link, immutable raw-file checksum where appropriate, transformed CSV, extraction script, and uncertainty notes.

**Gate condition:** the dataset provenance and physical compatibility are sufficient for a qualified comparison.

## Gate 2 — calibrate one model quantity and test a holdout

**Purpose:** show whether one clearly defined prediction is supported by data.

Actions:
- Use fit_tfln_xpm.py only with phase/power/length observations that match its input model and coefficient convention.
- Use uncertainty estimates from the source, not invented error bars.
- Predeclare which observations are fitting data and which are held out for a separate check.
- Report parameter estimates, confidence intervals, residuals, normalized residuals, and limitations.
- Report failure or poor fit as a valid result. Do not adjust assumptions after seeing the holdout result without marking a new model version.

**Evidence to retain:** data manifest, fit command, software version, JSON summary, residual CSV, plot, holdout result, and reviewer comments.

**Gate condition:** an independent reviewer agrees that the comparison is methodologically fair and that the conclusion matches the data.

## Gate 3 — compare CROW transmission against real measurements

**Purpose:** test the coupled-mode model rather than only testing its software.

Required measurement metadata:
- wavelength axis and calibration uncertainty;
- through/drop transmission definition and normalization;
- measurement uncertainty and instrument resolution;
- ring count, radius, waveguide cross-section, bus coupling, inter-ring coupling, and material stack;
- propagation loss and coupling-loss method;
- temperature and other operating conditions where relevant.

Actions:
- Compare the same measured port response and same normalization in the model.
- Fit resonance centres and linewidths, report residuals and uncertainty, and record unmatched resonances.
- Do not use the software's 0.10 nm and 10% tolerances as if they were literature standards or instrument specifications. Justify any scientific acceptance tolerance before using it.

**Gate condition:** the model reproduces selected measured observables within predeclared, defensible uncertainty and tolerance.

## Gate 4 — independent technical review and external reproduction

Ask a qualified reviewer to examine the model assumptions and evidence, not to endorse the project as a whole.

A useful review checks:
- dimensional consistency and definitions of n₂, γ₀, A_eff, n_g, S, and attenuation;
- whether the literature benchmark is transferable to the project's material orientation, polarization, wavelength, and geometry;
- whether the XPM fit and CROW resonance fits are statistically appropriate;
- whether the CROW/FWM comparisons are being interpreted within the scope of the cited platforms;
- whether the conclusions distinguish model output from measurement.

An external reproduction should record the repository commit, environment, command, outputs, and any deviations.

**Gate condition:** a dated review record and at least one independent reproduction report are available, with permission to publish any reviewer name or affiliation.

## Gate 5 — decide whether fabrication work is justified

Fabrication is a later decision, not an assumed next step.

Before considering a tape-out:
- select a real foundry PDK and its supported SiN/TFLN process;
- replace illustrative dimensions and material assumptions with PDK-supported values;
- obtain mode-solver results for the actual cross-sections;
- characterize or source measured coupling and loss;
- complete the foundry's required DRC/LVS and layer-stack reviews;
- document packaging, RF, thermal, and measurement requirements.

**Gate condition:** a qualified fabrication partner or foundry confirms that the design is compatible with its process and that unresolved risks are understood.

## Public deliverables

A useful sequence of public outputs is:
1. a source-and-units manifest for each calibration dataset;
2. a reproducible model-to-data report with residuals and uncertainty;
3. an independent review summary that records scope and limitations;
4. a tutorial showing how to rerun one validated analysis;
5. a versioned research note that preserves negative findings and design changes.

Do not publish raw data without permission, private correspondence, personal contact details, or confidential lab information.
