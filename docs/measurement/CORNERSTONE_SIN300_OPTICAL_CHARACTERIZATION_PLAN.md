# CORNERSTONE SiN300 optical characterization plan

**Status:** optical test-coupon GDS candidate plus measurement specification; not package-aligned, not measured, and not foundry-approved.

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

The pinned YAML reports a **13.7° coupling angle in the cladding**. A separate architecture note contains a 19–20° fibre-angle value. These may use different angle conventions, so the test layout must not choose one by assumption. Confirm the external fibre-stage angle and selected array pitch with CORNERSTONE before any package-aligned layout; the current candidate remains for individual probing.

## Coupler and ring structures are intentionally not yet mask geometry

The proposed ring bus-gap and directional-coupler edge-gap lists are design-of-experiment ranges only. The current curved-coupler calculation is an adiabatic local-supermode screen, not a finite curved-coupler Maxwell solution. Interaction lengths are therefore left unset. The YAML audit now validates the coupler gap sweep and records a finite 3-D full-vector Maxwell solver acceptance specification: complex scattering parameters, through/cross power, phase and excess loss, with mesh, open-boundary-domain, port-normalization and power-balance convergence checks. This is a specification only; the solver is **not implemented or run**, and no coupling rate or interaction length is qualified. A converged finite-coupler result must guide the final test structures and the eight-ring circuit model.

Likewise, the bend-radius list is a characterization proposal, not a foundry-approved waiver or mask release. Every candidate still needs the detailed centerline-radius, transition, spacing, floorplan and rule checks.

## Measurement procedure

1. Calibrate the fibre-to-fibre path with a suitable reference and record the calibration reference and launch power.
2. Set TE polarization and record the polarization state, wavelength sweep and chip temperature.
3. Measure every cutback device at the same optical reference plane. Save raw spectra; do not retain only a single insertion-loss number.
4. Fit insertion loss against the measured routed centerline length. Report slope, intercept, (R^2), residuals and uncertainty. Reject or flag devices with anomalous fit residuals rather than silently dropping them.
5. Measure the official grating repeats across wavelength and fibre alignment. Keep grating peak loss and waveguide propagation loss as separate metrics.
6. For bend, ring and directional-coupler structures, save the complete spectra and fit parameters. Report the fitting model and residuals alongside each extracted value.

The measurement CSV template is `experiments/optical_test_structures/measurement_template.csv`. Preserve raw spectra and keep **predicted**, **simulated** and **measured** results in separate data fields. No synthetic or unmeasured values should be entered as measurements.

## First GDS candidate

The first geometry increment adds a separate test coupon at
`gds/open_pdk_sin300/Cell0_INSTITUTION_PENDING_OPTICAL_TEST_COUPON.gds`.

It contains 20 straight optical paths:
- Five identical 0.5 mm grating-reference paths.
- Three repeats at each cutback length: 0.5, 1, 2, 4 and 8 mm.

Each path has two instances of the unchanged, hash-verified official
`SiN300_1550nm_TE_strip_GC` cell. The straight waveguide length is the
port-to-port centreline distance. The GDS exports layers 203/0 and 204/0
separately, retains the information-only 99/0 outline, and labels device IDs
on 100/0.

**Probe arrangement:** the device rows are separated by 250 µm, but that is
only a layout separation; it is not declared to be a fibre-array pitch.
Because the output-grating x-position varies with cutback length, this
candidate requires individual two-fibre alignment per device. It is not a
single fixed 15-channel fibre-array layout and is not a package template.

The official CORNERSTONE/PHIX packaging page lists 127 µm or 250 µm waveguide
pitch and up to 32 optical channels, but this generic option does not by itself
confirm the chosen package configuration for this custom coupon. External
fibre-stage angle and package alignment remain unset pending confirmation.

The generator, structural auditor and regression tests are:
- `tools/generate_sin300_optical_test_coupon.py`
- `tools/audit_sin300_optical_test_coupon.py`
- `tests/test_sin300_optical_test_coupon.py`

A structure/grid pass is not an optical measurement. It does not measure
propagation loss, absolute grating coupling loss, alignment sensitivity,
polarization sensitivity or device yield.

## Cutback measurement data analysis

The repository includes a data-analysis utility for the cutback measurements:

- Script: `tools/analyze_sin300_cutback_measurements.py`
- Tests: `tests/test_sin300_cutback_measurements.py`
- CSV schema: `experiments/optical_test_structures/measurement_template.csv`
- Default JSON report: `results/sin300_cutback_measurement_analysis.json`

Run it only after filling the CSV with actual device measurements:

```bash
python tools/analyze_sin300_cutback_measurements.py \
  --input path/to/measured_cutback.csv
```

or use the Makefile target:

```bash
make cutback-analyze MEASUREMENTS=path/to/measured_cutback.csv
```

The analyzer fits `IL_total_dB = intercept_dB + alpha_dB_per_cm * length_cm` and
reports propagation loss, combined intercept, (R^2), slope standard error,
per-device residuals and per-length repeatability. It separates data groups by
run, wafer/lot, die, wavelength, polarization, temperature and calibration
reference. It rejects lengths outside the configured set and measurements
outside the planned 1500–1600 nm TE band.

The report distinguishes a complete five-length dataset from missing planned
replicates or insufficient unique lengths. The 0.6 dB/cm MPW #14 quality
reference is included for context only; it is not a guaranteed performance
result or an automatic pass/fail threshold.

**Interpretation boundary:** the fitted intercept contains both grating
couplers and fixed transitions. It must not be divided by two and claimed as
absolute single-grating loss without an appropriate symmetric calibrated
reference. The tool marks physical measurement provenance as unverified; it
does not authenticate the CSV, create synthetic measurements or claim that a
device has been fabricated. Unit-test fixtures are explicitly synthetic test
data and are not experimental results.

## First GDS candidate and remaining blockers

- Confirm the external fibre-stage angle and intended package configuration with CORNERSTONE/PHIX; the present GDS is for individual probing.
- Review the generated GDS, port-to-port lengths, top-cell naming and device access.
- Run the pinned CORNERSTONE public pre-DRC on this coupon and review every marker.
- Complete the finite curved-coupler full-wave model before adding ring/coupler test geometries.
- Obtain foundry review; the public pre-DRC is not the final foundry DRC.

**Release status remains NOT FABRICATION READY.** This deliverable is a test-design specification, not a fabricated test coupon, measured device, full DRC pass or foundry approval.


## Paired-bend characterization coupon candidate

A second, separate GDS candidate now covers the planned 90-degree and
180-degree bend sweeps. It contains four centreline radii (30, 50, 80 and
120 µm), two bend-angle classes and three repeats per radius/angle: 24 paths
and 48 instances of the unchanged official grating coupler.

Each route contains **two** bends of the selected angle. The 90-degree
structures use a +90-degree and a -90-degree quarter-circle arc connected
by a 450 µm straight section. The 180-degree structures use two sequential
180-degree semicircular turns connected by a 1,000 µm straight section. Both routes start and finish with
the same +x waveguide tangent, so the input grating is at 0 degrees and the
output grating is at 180 degrees, matching the cutback coupon's grating
orientation pair. The generated centreline is sampled at 0.25-degree angular
increments, snapped to the 1 nm grid and audited against the configured
radii. The layer-203 strip polygon overlaps each unchanged official grating
core by 1.0 µm at both ends to prevent nanometre-scale pre-DRC seams. The
reported measurement length remains the centreline distance between the
two grating o1 port centres; the geometry-only overlap inside the GC cores
is not added to that length.

The layout uses two separated device columns and individual two-fibre probing.
The 1,150 µm row separation is only a device-layout separation; it is not a
fibre-array pitch. The external fibre-stage angle, array pitch and package
configuration remain unset. The official GC GDS/YAML hashes and port contract
are rechecked before generation.

The candidate and audit files are:

- tools/generate_sin300_bend_test_coupon.py
- tools/audit_sin300_bend_test_coupon.py
- tests/test_sin300_bend_test_coupon.py
- gds/open_pdk_sin300/Cell0_INSTITUTION_PENDING_SIN300_BEND_LOSS_COUPON.gds
- gds/open_pdk_sin300/sin300_bend_loss_coupon_manifest.json

### Bend-loss data reduction

Run the new analyzer with a measured bend CSV and a separate cutback CSV
collected in the same measurement context:

    python tools/analyze_sin300_bend_measurements.py --input path/to/measured_bends.csv --cutback-reference path/to/measured_cutback.csv

or:

    make bend-analyze BEND_MEASUREMENTS=path/to/measured_bends.csv CUTBACK_MEASUREMENTS=path/to/measured_cutback.csv

For each bend device, the analyzer predicts the straight-path insertion loss
from the matched cutback regression at the **actual generated centreline
length**. It subtracts this baseline from measured bend-path insertion loss
and divides the excess by the two bends in that route. It requires matching
run, wafer/lot, die, wavelength, TE polarization, chip temperature and
calibration reference. It also verifies device ID, bend radius, angle, bend
count, path configuration and path length against the audited GDS manifest.

Negative excess-loss estimates are retained rather than clipped. They should
trigger review of fit uncertainty, calibration and device-to-device grating
variation, not be replaced with zero. This analysis is based on user-supplied
physical measurements; provenance is not independently authenticated, and
unit-test fixtures are synthetic software tests only.

The bend GDS audit and public-PDK pre-DRC remain geometry checks only. The
coupon is not fabricated, measured, package-aligned or foundry-approved.
**Release remains NOT FABRICATION READY.**
