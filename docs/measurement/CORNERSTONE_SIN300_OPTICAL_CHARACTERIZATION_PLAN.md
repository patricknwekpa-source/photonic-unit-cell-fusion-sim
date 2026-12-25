# CORNERSTONE SiN300 optical characterization plan

**Status:** specification only — no test-coupon mask geometry has been generated.

This is the first Phase 2 testability deliverable for the eight-ring 1550 nm SiN300 CROW. It complements (rather than duplicates) the existing official heater-reference coupon in layers 39/0 and 41/0. The plan uses the pinned CORNERSTONE SiN300 MPW #14 process contract and the official hash-verified grating-coupler component.

## What this plan is intended to establish

| Structure | Intended measurement | Key output |
|---|---|---|
| Waveguide cutback set | Fibre-to-fibre insertion loss versus guide length | Propagation loss in dB/cm |
| Official grating-coupler repeat set | Coupling repeatability, peak wavelength and alignment sensitivity | Device spread and calibrated coupling loss |
| Bend reference set | Excess loss versus bend radius and angle | Bend loss per bend |
| Isolated ring resonator | Resonance, linewidth, FSR and extinction | Loaded/intrinsic/external Q estimates |
| Directional-coupler sweep | Through/cross power and phase versus geometry/wavelength | Coupling response for model comparison |

The cutback length set is 0.5, 1, 2, 4 and 8 mm, with three intended repetitions per length. The nominal straight guide is the pinned 1.2 µm `strip_1550nm` cross-section. A linear fit,

`IL_total(L) = intercept + alpha * L`,

uses length in centimetres and returns propagation loss `alpha` in dB/cm. The intercept includes both grating couplers and any fixed transitions; it must not be interpreted as twice the loss of one grating unless symmetry and reference calibration justify that assumption.

The public MPW #14 reference target is 0.6 dB/cm for TE strip waveguide loss. It is a quality-assessment target, not a guaranteed result for this custom design.

## Reference grating-coupler contract

Use the official `SiN300_1550nm_TE_strip_GC` cell without redrawing its teeth. The GDS and YAML source hashes are pinned in `config/sin300_optical_characterization.yaml`. The on-chip port is `o1`, TE00 at 1550 nm on `strip_1550nm`; the vertical fibre port is `vertical_1`, specified for SMF-28.

The pinned YAML reports a **13.7° coupling angle in the cladding**. A separate architecture note contains a 19–20° fibre-angle value. These may use different angle conventions, so the test layout must not choose one by assumption. Confirm the external fibre-stage angle and array pitch with CORNERSTONE before generating GDS.

## Coupler and ring structures are intentionally not yet mask geometry

The proposed ring bus-gap and directional-coupler gap lists are design-of-experiment ranges only. The current curved-coupler calculation is an adiabatic local-supermode screen, not a finite curved-coupler Maxwell solution. Interaction lengths are therefore left unset. A full-wave finite-coupler result must guide the final test structures and the eight-ring circuit model.

Likewise, the bend-radius list is a characterization proposal, not a foundry-approved waiver or mask release. Every candidate still needs the detailed centerline-radius, transition, spacing, floorplan and rule checks.

## Measurement procedure

1. Calibrate the fibre-to-fibre path with a suitable reference and record the calibration reference and launch power.
2. Set TE polarization and record the polarization state, wavelength sweep and chip temperature.
3. Measure every cutback device at the same optical reference plane. Save raw spectra; do not retain only a single insertion-loss number.
4. Fit insertion loss against the measured routed centerline length. Report slope, intercept, (R^2), residuals and uncertainty. Reject or flag devices with anomalous fit residuals rather than silently dropping them.
5. Measure the official grating repeats across wavelength and fibre alignment. Keep grating peak loss and waveguide propagation loss as separate metrics.
6. For bend, ring and directional-coupler structures, save the complete spectra and fit parameters. Report the fitting model and residuals alongside each extracted value.

The measurement CSV template is `experiments/optical_test_structures/measurement_template.csv`. Preserve raw spectra and keep **predicted**, **simulated** and **measured** results in separate data fields. No synthetic or unmeasured values should be entered as measurements.

## Remaining blockers before GDS generation

- Confirm CORNERSTONE's fibre-array pitch and external fibre-angle convention.
- Finalize physically accessible grating-pair placement and verify the exact routed optical length of each cutback.
- Complete the finite curved-coupler full-wave model before choosing coupling gaps and interaction lengths.
- Review all test structures against the pinned MPW #14 design rules and public pre-DRC.
- Obtain foundry review; the public pre-DRC is not the final foundry DRC.

**Release status remains NOT FABRICATION READY.** This deliverable is a test-design specification, not a fabricated test coupon, measured device, full DRC pass or foundry approval.
