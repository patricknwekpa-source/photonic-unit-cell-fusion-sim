# Independent technical review checklist

This document is intended to help a photonics researcher review a bounded technical question. It is not a request for endorsement and does not imply that anyone has reviewed the repository.

## Suggested review scope

Please review one specific result or model component at a time. The reviewer should be free to disagree, identify missing evidence, or conclude that the assumptions are not sufficiently supported.

## Questions for a reviewer

### Material and nonlinear-response assumptions
- Is the cited TFLN n₂ benchmark appropriate for the project's crystal cut, polarization, wavelength, and material stack?
- Is the conversion γ₀ = ωn₂/(cA_eff) appropriate for the stated mode normalization and geometry?
- Is the effective mode area independently calculated from a defined cross-section and field profile, or is it only a provisional assumption?
- Are cascaded-χ⁽²⁾, photothermal, photorefractive, and other relevant contributions addressed at the stated measurement bandwidth and operating conditions?

### Calibration and uncertainty
- Are input uncertainties measured or properly sourced?
- Are raw measurements, digitized figures, and synthetic test data clearly distinguished?
- Does the fitting method match the physical model and input variables?
- Are parameter correlations, confidence intervals, residuals, and holdout checks adequate?

### Resonator and slow-light model
- Do the CROW equations and coupling-rate conventions match the model's S-parameter implementation?
- Are measured and modeled ports, normalization, resonance definitions, and linewidth definitions equivalent?
- Are group index, dispersion, and loss derived over a valid bandwidth and transmission range?
- Is any slow-light enhancement scaling justified for the specific waveguide and resonance regime being claimed?

### Interpretation
- Which conclusions are supported by the supplied evidence?
- Which conclusions remain model-only or illustrative?
- What single additional measurement or analysis would most reduce uncertainty?
- Are any software tolerances being mistaken for scientific acceptance criteria?

## Suggested review record

A review record should include:
- repository commit reviewed;
- exact files, equations, and result reviewed;
- review date;
- reviewer's role/area of expertise (only with their permission);
- findings, corrections, and unresolved questions;
- whether the reviewer permits public attribution.

Do not describe a review as an endorsement. Do not publish a reviewer's name, affiliation, email, or comments without their permission.
