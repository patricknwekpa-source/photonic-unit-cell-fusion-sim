# CORNERSTONE SiN300 — Step 8: full-vector 2-D optical FEM screen

**Status:** pinned FEMWELL full-vector eigenmode job added as a separate CI job. Its output is a cross-sectional optical-mode screen, not full CROW coupling validation or foundry sign-off.

## Solver and geometry

The workflow uses FEMWELL at upstream commit `be2c54763f6215757fd2dac543c9385a82ca5b26` (GPL-3.0-or-later) as an optional build-time simulation dependency. It solves the vector Maxwell transverse eigenproblem at second-order finite-element order for:

- one 1.2 µm × 300 nm SiN strip at 1550 nm, with effective/group index across 1545/1550/1555 nm;
- a single curved waveguide at the nominal 80 µm radius using FEMWELL's effective-curvature formulation;
- two straight parallel SiN guides at the nominal 0.5 µm edge gap, extracting the two TE-dominant supermodes, effective-index split and straight-guide transfer-length diagnostic.

Material refractive indices are interpolated from the pinned CORNERSTONE SiN300 SiN.csv and SiO2.csv files. The core mesh target is 30 nm; outer mesh target is 0.5 µm. The finite oxide computational window is 14 µm wide by 12 µm tall.

## What this improves

This replaces the scalar Helmholtz approximation for the computed straight cross-section modes with a vector Maxwell FEM formulation. It can assess modal confinement, TE polarization fraction, dispersion-derived group index, the effect of single-guide bend curvature, and straight two-guide mode splitting.

## What it does not prove

- The outer domain is oxide-only and truncates before modeling the full silicon substrate below the 3 µm BOX. An expanded-oxide-window sensitivity comparison is now reported, but substrate-boundary convergence remains outstanding.
- The pair is straight, not the finite curved ring-ring coupler. The two adjacent rings have opposing bend centers and finite interaction geometry not represented by this pair model.
- The bus-ring coupling, temporal CROW coupling rates, external loading, intrinsic loss, and heater-inclusive optical absorption remain unknown.
- No sidewall roughness, lithographic bias, thickness variation, or disorder is included.
- FEMWELL's single-bend approximation is a local cross-sectional curvature calculation, not the full eight-ring resonator spectrum.

## Numerical optical FEM results (CI run, 22 December 2026)

- Full-vector strip neff at 1550 nm: 1.6436885; TE fraction: 0.99704.
- Group index from the 1545/1550/1555 nm wavelength sweep: 2.036486.
- 80 µm single-bend effective-curvature neff: 1.6438765 (Δneff vs straight: +1.88×10⁻⁴).
- Straight parallel pair at 0.5 µm edge gap: TE-like supermode neff values 1.6481546 and 1.6395484; Δneff=0.0086062.
- Corresponding straight-guide diagnostic κ=1.7443×10⁴ m⁻¹ and 3-dB transfer length≈45.03 µm.
- Ring FSR from the calculated group index: 292.87 GHz (about 2.347 nm).

These are finite-element cross-section results using the pinned PDK refractive-index data. The straight-pair κ/transfer length is **not** the ring-ring temporal coupling coefficient and must not be inserted into the CROW model. Curved opposing ring couplers, bus-ring loading and intrinsic loss remain uncomputed.

## Reproducibility

Run `python -m pip install -r requirements-femwell.txt`, then `python tools/solve_sin300_full_vector_modes.py`. Run the integration assertions with `python -m unittest discover -s tests -p 'test_sin300_full_vector_fem.py' -v`.

The same optional FEMwell CI job now also runs the 2-D heater thermal cross-section in Step 9. It uploads `results/sin300_full_vector_fem_screen.json` and `results/sin300_femwell_thermal_cross_section.json` together in artifact `sin300-femwell-optical-and-thermal-cross-section`.

**Release remains NOT FABRICATION READY.** Use the FEM results to inform a full-vector finite curved coupler/FDTD study and an explicit silicon-substrate boundary-convergence study. Do not substitute the straight-pair splitting directly into the CROW SAX model.

## Mesh and computational-window sensitivity (added in the follow-on upgrade)

The FEM report now runs two additional numerical checks at 1550 nm:

- Refines the core target mesh from 30 nm to 20 nm for the single-guide mode and the straight two-guide supermode split.
- Expands the oxide-only computational window from 14 × 12 µm to 18 × 16 µm for the single-guide mode.

The JSON report records node counts, the refined outputs, relative changes against the nominal run, and a 1% numerical-sensitivity screen. A screen result above 1% is labelled for review; it does not silently pass as converged. A result below 1% is only a local 2-D numerical check. It does **not** close the outstanding silicon-substrate boundary, full curved-coupler, material-uncertainty, or fabrication-qualification gaps.
