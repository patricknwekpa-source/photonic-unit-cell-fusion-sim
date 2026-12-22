# CORNERSTONE SiN300 — Step 7: electrical, optical-mode and thermal screening

**Status:** additional numerical screening is implemented in CI. This is not full-vector optical qualification, 3-D thermal FEM, electrical process characterization, or foundry approval.

## 1. Heater resistance and power sensitivity

The candidate path is approximately 483.17 µm long: a 300° arc at 77 µm centerline radius plus two 40 µm radial leads. TiN thickness is 220 nm nominal and width is 2.0 µm. For a uniform resistive line, R = ρ L/(w t).

The prior 1.10 kΩ result used a single 10⁻⁶ Ω·m (=100 µΩ·cm) literature assumption. It must not be treated as a CORNERSTONE parameter. The new scenario model spans 80, 220 and 400 µΩ·cm (0.8×10⁻⁶, 2.2×10⁻⁶ and 4.0×10⁻⁶ Ω·m). These are ALD TiN literature examples from different precursor chemistry/deposition temperatures; none is asserted to represent the foundry's TiN film. See ACS Applied Electronic Materials 5 (2023), DOI [10.1021/acsaelm.3c00245](https://doi.org/10.1021/acsaelm.3c00245).

At the purely illustrative 3 V scenario, ideal line-only values span approximately 0.88–4.39 kΩ per heater, 0.68–3.42 mA current, and 2.05–10.25 mW dissipated power. These exclude contact resistance, film variation, lead/pad details, current crowding, temperature-dependent resistivity, ageing and electromigration. **3 V is a model sweep point, not an operating recommendation.** No safe voltage, current-density, temperature or lifetime limit is available in the public PDK.

## 2. Why the 0.9 µm vs 2.0 µm discrepancy remains open

The pinned official straight heater reference geometry has an approximately 0.9 µm TiN filament. The hard public DRC minimum is 0.6 µm, while MPW #14 separately recommends 2.0 µm. Thus 0.9 µm is above the published minimum and is not automatically a DRC error. The custom ring-heater candidate uses 2.0 µm because that is the MPW recommendation, but this does not prove a ring heater needs that width or that the foundry has qualified this custom topology.

A foundry response is required to clarify the purpose of the 2.0 µm recommendation, the correct interpretation of the standard reference heater, sheet resistance, contact design, current-density/temperature limits and custom heater acceptance. The public repository cannot provide that response.

## 3. Optical cross-section mode screen

The pinned PDK supplies wavelength-dependent refractive-index tables for SiN and SiO₂. The solver uses the tabulated values interpolated near 1550 nm: n(SiN)≈2.06255 and n(SiO₂)≈1.44835. Source: pinned PDK files SiN300/materials/SiN.csv and SiN300/materials/SiO2.csv at commit 8ee990c9cfe779afababc51a16a87ba64b7daee1.

The scalar solver solves a 2-D TE-like Helmholtz eigenproblem for the 1.2 µm × 0.3 µm strip and a straight parallel pair at 0.5 µm edge gap. It calculates approximate effective/group index, core intensity fraction, straight-pair supermode splitting and transfer length. Thermo-optic resonance sensitivity uses external literature dn/dT and expansion scenarios; these are not CORNERSTONE measurements. One published SiN/oxide thermo-optic study reports dn(SiN)/dT≈2.45×10⁻⁵ K⁻¹ and dn(SiO₂)/dT≈0.95×10⁻⁵ K⁻¹, DOI [10.1364/OL.38.003878](https://doi.org/10.1364/OL.38.003878).

**Important boundary:** scalar TE-like fields do not enforce full-vector Maxwell boundary conditions. A straight parallel pair does not reproduce finite curved ring-ring interaction length, phase matching, radius, bus-to-ring interaction or temporal CROW coupling. It does not model TiN/Al absorption, sidewall scattering or fabrication disorder. The straight-pair coupling is a screening diagnostic only; it must not be inserted as the ring coupling coefficient.

## 4. Reduced 2-D thermal screen

The thermal script builds an 8×8 linear thermal-impedance matrix with a Fourier-domain layered line-source approximation: 2 µm top SiO₂, 300 nm SiN, 3 µm SiO₂ BOX, and a finite-depth silicon heat sink. Two tangent-line sources per ring share a normalized unit heater-power scenario. The code runs nominal material inputs and a wide conductivity-corner sensitivity.

Thermal conductivity inputs are explicit scenarios, not PDK specifications. The SiO₂ range 1.35–1.55 W m⁻¹ K⁻¹ is based on thin-film measurements (Okuda & Ohkubo, Thin Solid Films 213 (1992), DOI [10.1016/0040-6090(92)90280-O](https://doi.org/10.1016/0040-6090(92)90280-O)). The SiN range is intentionally broad because thin-film microstructure can materially change conductivity; bulk-like values must not be assumed for this wafer. Silicon and all interface/boundary values are also screening assumptions.

The model omits full 3-D curved arc, terminal leads and Al pad geometry; TiN/oxide, oxide/SiN and BOX/substrate thermal boundary resistance; wafer chuck, die attach, package, convection and transient response; temperature-dependent conductivity/resistance; and local current crowding. The resulting matrix is **not** a 3-D FEM result or measured thermal-impedance matrix. Use it to identify sensitivity and size the next FEM/measurement study, not to choose safe heater drive or claim a validated tuning range.

## 5. Numerical results from the CI run (22 December 2026)

The reproducible CI job produced the following results on the 50 nm scalar optical grid and the nominal layered thermal screen.

**Electrical sensitivity at the illustrative 3 V point (line resistance only):**

| TiN resistivity scenario | Heater resistance | Current | Power |
|---:|---:|---:|---:|
| 80 µΩ·cm | 878 Ω | 3.415 mA | 10.245 mW |
| 220 µΩ·cm | 2.416 kΩ | 1.242 mA | 3.725 mW |
| 400 µΩ·cm | 4.392 kΩ | 0.683 mA | 2.049 mW |

Contact resistance and the foundry's film resistivity are unknown. The 3 V point is a numerical scenario, not an operating recommendation.

**Scalar optical screen:**

- Single-guide effective index: 1.70670; estimated group index: 2.07686.
- Estimated core intensity fraction: 0.6625.
- Literature-coefficient thermo-optic resonance sensitivity: 19.42 pm/K.
- Estimated 80 µm ring FSR: 287.17 GHz (2.301 nm).
- Straight parallel pair at 0.5 µm gap: even/odd scalar effective indices 1.71093 / 1.70274, split 0.008197.
- Straight-guide spatial coupling diagnostic: 1.66×10⁴ m⁻¹; approximate 3 dB transfer length 47.28 µm.

These pair results are **not** the bent-ring or bus-ring coupling coefficient. The solver is scalar TE-like, not full-vector, and the thermo-optic coefficients are literature scenarios.

**Reduced 2-D thermal line-source screen:**

- Nominal self thermal impedance: about 153.7 K/W per ring.
- Nominal row-sum impedance: 218.8–279.7 K/W.
- Mean neighboring-ring contribution: 40.9%; per-ring range 29.8–45.0%.
- At the illustrative all-eight-on 3 V scenario (3.725 mW per heater): mean ring temperature rise 0.980 K (range 0.815–1.042 K) and mean resonance shift 19.0 pm.
- Single-heater π-equivalent thermal-power estimate: approximately 385.4–385.5 mW per ring.
- Conductivity-corner sensitivity: self thermal impedance 124.5–290.2 K/W and row-sum impedance 182.4–502.6 K/W.

The estimated π-equivalent heater power is above the MPW #14 standard MZI test-structure reference of 175 mW/π. These are different geometries and different thermal boundary conditions, so this is a **warning for redesign/3-D validation**, not a direct foundry pass/fail comparison. The 40.9% mean crosstalk screen is also a significant design risk: independent thermal tuning may not be sufficiently independent without changing the heater layout, thermal environment or control strategy.

The output matrix is generated by a reduced 2-D layered line-source calculation. It is not 3-D FEM or measured wafer data; the figures are useful for prioritising what to validate, not for selecting drive conditions.

## 6. Full-vector optical FEM follow-on

A separate FEMWELL full-vector 2-D Maxwell eigenmode workflow is now added at the pinned upstream commit `be2c54763f6215757fd2dac543c9385a82ca5b26` (GPL-3.0-or-later; build-time simulation dependency). It solves the 1.2 µm × 300 nm straight strip, FEMWELL's single-bend effective-curvature approximation at R=80 µm, and the straight parallel-guide pair at 0.5 µm gap. It estimates the group index from 1545/1550/1555 nm solves using the pinned CORNERSTONE n(λ) tables.

The FEM mesh uses a 30 nm target in the SiN core and a 0.5 µm outer target over an oxide computational window. The model does not include the finite silicon substrate below the 3 µm BOX; that boundary and mesh convergence must be checked before treating the effective index as calibrated. It does not simulate the adjacent curved-ring or bus-ring coupling region, the finite interaction length, metal loss, or the thermal state. It is therefore a full-vector cross-sectional mode screen—not a 3-D ring-coupler validation.

The independent report is `results/sin300_full_vector_fem_screen.json` and the CI artifact is `sin300-full-vector-optical-fem`.

## 7. Validation outputs and qualification boundary

CI generates:

- results/sin300_heater_electrothermal_screen.json — nominal electrical estimate;
- results/sin300_scalar_mode_screen.json — scalar mode and straight-pair coupling diagnostic;
- results/sin300_thermal_line_source_screen.json — reduced 2-D thermal matrix and sensitivity corners;
- results/sin300_crow_optical_calibration.json — ingestion of actual even/odd supermode data, still unpopulated until a full solver provides it.

Automated tests cover PDK-index interpolation, bound-mode range, positive straight-pair supermode splitting, thermal matrix dimensions/positivity/crosstalk, energy normalization of line sources, conductivity sensitivity and electrical scenario ordering.

Still needed for genuine sign-off: full-vector eigenmode/FDTD of bent ring-ring and bus-ring couplers; metal-inclusive optical loss and heater-to-mode overlap; process-specific measured neff/ng/dispersion, TiN sheet resistance, contact resistance and current limits; 3-D thermal FEM or measured 8×8 heater-to-ring thermal impedance using actual wafer/package boundaries; measured heater resistance/phase shift/resonance tuning and cross-heating coupon; and CORNERSTONE review of custom heater geometry and the 0.9/2.0 µm interpretation.

**Release status remains NOT FABRICATION READY.** Public-data software and reduced-model checks can be completed, but foundry-specific physical validation cannot be honestly marked complete without actual process data, full-vector/3-D simulation or measurement, and CORNERSTONE's full DRC and review.