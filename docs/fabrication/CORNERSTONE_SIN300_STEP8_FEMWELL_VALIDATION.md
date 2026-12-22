# CORNERSTONE SiN300 — Step 8: full-vector FEM and heater cross-section

**Status:** optional FEMwell runs added to CI. These are 2-D cross-section simulations and are not full-chip or foundry sign-off.

## Solver and provenance

The adapter uses FEMwell upstream commit `be2c54763f6215757fd2dac543c9385a82ca5b26`, an open-source finite-element solver released under GPL-3.0. The adapter and its license are isolated under `tools/femwell/`; the rest of this repository remains MIT-licensed. The public CORNERSTONE SiN/SiO₂ refractive-index table is used at 1545/1550/1555 nm. Missing optical material and thermal properties are labelled as literature scenarios.

## Full-vector optical calculation

The FEMwell Maxwell solver uses vector finite elements to calculate the fundamental TE-like strip mode, its wavelength slope/group index, a radius-aware single-bend mode at R=80 µm, and two TE-like supermodes for a straight parallel-guide pair at the nominal 0.5 µm edge gap. The geometry uses the pinned 300 nm SiN, 1.2 µm width, 2 µm top oxide and 3 µm BOX, with additional oxide buffer outside the nominal stack to keep artificial numerical boundaries away from the guided mode.

The straight-pair splitting is a full-vector result for that straight cross-section. It is **not** the actual temporal ring-ring coupling coefficient: it omits curved finite interaction length, phase matching around two adjacent rings, and the bus-ring junction. The single-bend result is radius-aware, but still does not solve two coupled curved rings. No TiN/Al optical complex-index data are provided, so metal-induced optical absorption is not computed.

## 2-D thermal FEM cross-section

The thermal mesh includes the SiN guide, top SiO₂, 3 µm BOX, finite silicon substrate, and a 2 µm × 220 nm TiN heater located 3 µm inward from the optical guide centreline on top of the oxide. A volumetric Joule source is normalized to 1 W/m heater length. The solver calculates the temperature rise in the core, heater and oxide and applies material-average thermal rises to a full-vector mode perturbation.

The nominal TiN thermal conductivity of 28 W/mK is taken from FEMwell's published TOPS example only as a scenario. It is not a CORNERSTONE process specification. Oxide/SiN/silicon conductivity corners are also assumptions. The 2-D model assumes an infinitely long straight heater and a fixed-temperature boundary at the bottom of a finite silicon domain; sides and top are insulated.

This does not model the full curved heater, its two leads and Al pads, interface thermal resistance, wafer chuck/package, transient response, or interaction among all eight heaters. It is substantially more physical than a hand-built line-source estimate, but it is not a 3-D ring-array thermal model.

## Reproducibility

`requirements-femwell.txt` pins the FEMwell upstream Git commit. CI installs the native Gmsh dependency, runs the FEMwell optical and thermal calculations, checks numerical report sanity, and includes the JSON report in the build artifact.

## Remaining qualification blockers

- Full-vector 3-D FDTD/eigenmode for curved ring-ring and bus-ring coupling, including actual finite coupler geometry.
- Complex optical constants for TiN and Al at 1550 nm and metal-inclusive absorption/loss analysis.
- 3-D thermal FEM or measurement for the full eight-ring geometry with leads/pads, interfaces and the actual die/package thermal boundary.
- CORNERSTONE TiN sheet/contact resistance, current-density, temperature and reliability limits.
- Heater coupon measurements for resistance, power, resonance shift, thermal crosstalk and lifetime.
- Foundry acceptance of the 0.9 µm reference/2.0 µm recommendation, custom heater geometry, empty layer-22 mask, and full foundry DRC/design review.

**Release status remains NOT FABRICATION READY.**