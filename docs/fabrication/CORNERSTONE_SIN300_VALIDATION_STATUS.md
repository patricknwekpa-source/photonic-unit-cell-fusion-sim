# SiN300 validation status after Step 2 optical coupler screening

Step 5's eight-ring layout/heater candidate and public CORNERSTONE pre-DRC are in the current review branch and CI-verified. Step 7 adds reproducible electrical sensitivity, scalar optical-mode and reduced thermal screening; Step 8 adds pinned full-vector 2-D FEM optical modes, local mesh/domain sensitivity and a FEMwell 2-D heater thermal cross-section screen. The next optical stage adds a reduced local-supermode curved-gap screen and an independently hash-verified official grating-coupler port contract.

Completed in software/CI:
- Heater layer geometry, grid, spacing, contacts and inward lead clearance audits.
- Pinned public-PDK KLayout pre-DRC macro; 22 expected categories and zero marker items in the clean candidate report.
- Electrical resistance/current/power sensitivity across 80–400 µΩ·cm external ALD-TiN literature scenarios (at the illustrative 3 V point: 0.88–4.39 kΩ, 0.68–3.42 mA, 2.05–10.25 mW).
- Scalar TE-like mode estimate from pinned SiN/SiO₂ tables: neff≈1.70670, ng≈2.07686, straight-pair Δneff≈0.008197 (not a bent-ring coupling coefficient).
- Straight parallel-guide supermode splitting diagnostic at the nominal 0.5 µm edge gap.
- A FEMWELL full-vector 2-D Maxwell job for straight strip modes, an 80 µm single-bend curvature approximation, and the straight 0.5 µm-gap pair, with an added 30-to-20 nm core-mesh and 14×12-to-18×16 µm oxide-window sensitivity screen. This still does not solve the actual bent ring-ring/bus-ring coupler.
- A separate FEMWELL 2-D heater/oxide/BOX/silicon thermal cross-section solve, normalized to 1 W/m heater length, with a piecewise-average full-vector thermo-optic mode perturbation. This is local infinite-length behaviour, not an eight-ring thermal model.
- Reduced 2-D layered thermal line-source 8×8 matrix: nominal self resistance about 153.7 K/W, mean modeled neighboring-ring contribution 40.9%, and sensitivity corners.
- Regression tests for these numerical and geometry assumptions.

Implemented in the current PR; latest dedicated FEM CI result still pending:
- The official SiN300 1550 nm grating-coupler GDS and its YAML port metadata are independently pinned by Git blob SHA. The generated candidate checks the 203/0 + 204/0 polygon counts, component identity, vertical SMF-28 fibre port and on-chip TE00 strip_1550nm port. The edge-clearance guard is now derived from the pinned fibre-port coordinate.
- A FEMWELL full-vector 2-D local straight-pair supermode sweep at increasing edge gaps feeds an adiabatic local-supermode integral for ring-ring arcs and tangent bus-ring geometry. It reports the coupling phase integral and ideal lossless cross-power screening estimate. It is explicitly a reduced model, not a 3-D curved-coupler S-matrix, and it must not populate the CROW SAX coupling rates.

Not completed and not claimable from the public data:
- Full-wave 3-D finite curved ring-ring and bus-ring coupler simulation/FDTD and extracted temporal coupling rates. The current local-supermode screen is only a reduced adiabatic approximation.
- Metal-inclusive absorption, thermal-optical feedback and fabrication disorder.
- Silicon-substrate boundary convergence of the oxide-truncated full-vector cross-section screen; the new mesh/window sensitivity screen does not model the actual 3 µm BOX-to-silicon boundary.
- Full 3-D thermal FEM or measured eight-ring heater-to-ring thermal impedance; the 2-D FEMwell cross-section omits curved arc, leads/pads, interface resistance and package boundaries.
- Reconcile the different π-equivalent power estimates from the 2-D FEM cross-section (~225 mW) and the reduced array line-source screen (~385 mW) using converged full-geometry modelling and measurement.
- CORNERSTONE-specific TiN sheet/contact resistance, current-density, temperature and reliability limits.
- Foundry interpretation/acceptance of the 0.9 µm reference vs 2.0 µm recommended width.
- Fabricated heater characterization, full foundry DRC, design review or tape-out approval.

Screening risk flags: the reduced thermal model predicts about 40.9% mean adjacent-ring thermal contribution and about 385 mW/π-equivalent heater power; neither is a foundry-qualified result, but both warrant 3-D FEM and possible heater/control redesign before accepting independent thermal tuning.

Therefore release remains NOT FABRICATION READY. A public pre-DRC pass and successful reduced-model CI do not replace process-specific simulation, measurement or foundry approval.

## Phase 2 optical characterization plan — initial specification

The repository now includes `config/sin300_optical_characterization.yaml`,
`docs/measurement/CORNERSTONE_SIN300_OPTICAL_CHARACTERIZATION_PLAN.md` and a
measurement CSV template. The plan covers waveguide cutback, official grating
repeatability, bend-loss references, isolated ring-resonator measurements and
directional-coupler characterization.

The cutback design is a proposed 0.5/1/2/4/8 mm length set with three intended
repeats per length. The pinned MPW #14 TE strip loss reference is 0.6 dB/cm;
this is a quality-assessment target, not a guaranteed result. The official
grating-coupler GDS/YAML hashes and TE00/SMF-28 port contract are carried into
the plan without redrawing the grating.

**Angle convention needs confirmation:** the pinned component YAML reports
13.7° as the coupling angle in the cladding, while a separate architecture
field contains a 19–20° fibre-angle value. The external fibre-stage angle and
array pitch must be confirmed with CORNERSTONE before layout; these values
must not be silently treated as the same angle.

At the initial specification stage, no optical test-coupon GDS had yet been
generated. The following Phase 2 entry records the separate candidate added
after this plan. The ring and directional-coupler sweep geometries remain
blocked until full-wave finite-coupler modelling and foundry review are
complete. `fabrication_ready` remains `false`.


## Phase 2 optical test-coupon GDS candidate

A separate optical test-coupon candidate has been added without modifying the
eight-ring CROW master or the heater reference coupon. The candidate includes
five repeated 0.5 mm grating-reference paths and fifteen cutback paths across
0.5, 1, 2, 4 and 8 mm (three repeats per length). Each uses the official
CORNERSTONE grating-coupler GDS copied unchanged after verifying its GDS and
YAML Git blob hashes and TE00/SMF-28 port contract.

The layout is a 1 nm-grid candidate with layers 203/0, 204/0 and the 99/0
information outline; labels are on 100/0. It requires individual two-fibre
probing: the output grating x-position depends on cutback length. The 250 µm
device-row spacing is not a fibre-array pitch. The external fibre-stage angle
and package alignment remain unset pending CORNERSTONE confirmation.

The new generator/auditor/tests run in standard CI, and the candidate is
submitted separately to the pinned public-PDK pre-DRC. Even a clean pre-DRC
would be only a public-PDK marker result, not full foundry DRC, optical
performance measurement or fabrication approval. Propagation loss and grating
repeatability remain unmeasured. The official CORNERSTONE chip-level testing
service lists cutback and ring-resonator loss measurements among its
characterization capabilities.

Release remains **NOT FABRICATION READY**.


## Cutback measurement analysis implementation

A user-supplied-data analyzer has been added at
`tools/analyze_sin300_cutback_measurements.py`. It groups cutback records by
run/die/wafer, wavelength, polarization, temperature and calibration reference,
then fits insertion loss versus the measured centreline length to estimate
propagation loss in dB/cm. It reports the combined two-grating/fixed-transition
intercept, fit quality, slope uncertainty, residuals and repeatability by
length. A fit with fewer than the planned repeats is labelled as having
replicate gaps; insufficient unique lengths are separately marked incomplete.

The 0.6 dB/cm MPW #14 reference is carried as a non-guaranteed quality target,
not a pass/fail criterion. The analyzer accepts only a supplied measurement
CSV and explicitly marks physical measurement provenance as unauthenticated.
No fabricated-device measurements or synthetic example results are committed.
The analyzer's unit tests use deterministic synthetic fixtures solely to test
the regression implementation.



## Paired-bend optical test-coupon candidate

A separate bend-loss candidate has been generated after the cutback coupon.
The candidate contains 24 individual-probe paths: radii 30, 50, 80 and
120 µm; 90-degree and 180-degree bend classes; and three repeats for every
radius/angle pair. Each route contains two bends, with the output optical
grating returned to the same 180-degree orientation used by the cutback
structures. The official grating component is re-fetched and SHA-verified
against the pinned CORNERSTONE PDK before being instantiated unchanged.

The 90-degree route uses two quarter-circle arcs connected by 450 µm of
straight guide. The 180-degree route uses two semicircular arcs connected by
1,000 µm of straight guide. The analyzer uses the true sampled centreline
length rather than the endpoint separation. The row pitch is a layout value
only and is not a declared fibre-array pitch. The external fibre angle,
package alignment and array pitch remain unset.

A separate analyzer now extracts excess loss per bend by subtracting the
matched cutback fit evaluated at each bend path's actual length, then dividing
by the two bends in that path. Bend and cutback datasets must match on
run/die/wafer, wavelength, polarization, temperature and calibration
reference. Device IDs and geometry metadata are checked against the generated
GDS manifest. Regression tests use synthetic fixtures only; no physical
measurement data are committed.

The generator, geometry auditor, analysis tool, unit tests and public-PDK
pre-DRC step are integrated into CI. These are not full CORNERSTONE DRC or
foundry approval. Ring-resonator and directional-coupler sweep geometry
remains blocked on full-wave finite-coupler modelling and foundry review.

Release remains **NOT FABRICATION READY**. The final composite mask is not
generated or released.


## Bend-to-grating seam correction

The bend-coupon pre-DRC initially found 24 minimum-gap markers at the
waveguide-to-grating interfaces. The bend generator now overlaps each
unchanged official grating core by 1.0 µm on layer 203. This is a geometry
continuity correction only: the reported propagation path remains the
o1-port-centre to o1-port-centre centreline length, excluding the overlap
inside the grating cores. The revised candidate must pass the pinned public
pre-DRC again; full foundry DRC and review remain unperformed.
