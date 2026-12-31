# Eight-ring engineering study

The baseline is R0. R1 changes only the heater and landing geometry in this comparison. The same optical masks and dielectric screening results apply to both. The analysis writes reports under results/ and leaves calibration, active design, masks and fabrication permissions unchanged.

## Evidence at a glance

| Quantity | R0 | R1 | Evidence |
|---|---:|---:|---|
| TiN centerline | 483.166 µm | 154.376 µm | Mask-generator geometry |
| Ideal resistance | 2415.8 Ω | 771.9 Ω | Assumed 2.2 µΩ m, full centerline, no contact correction |
| Mean self response | 274.4 K/W | 279.8 K/W | Steady 3D spreading model |
| Largest off-ring / driven response | 7.09% | 2.44% | Single-heater scenario, receiver rows and source columns |
| Largest relative change on refining thermal quadrature | 1.52% | 0.91% | Two quadrature grids only |
| Physical measurements | None supplied | None supplied | No wafer or process qualification |

These are local reference calculations using the archived optical candidate and R1 masks. Use the generated JSON for each run. Reduced crosstalk warrants a comparison on test structures. Differences in lead shunting, package heat sinking and film conductivity could change this ordering. At equal voltage the ideal dissipated powers differ. The dashboard therefore compares the designs at equal *power*. Never derive an approved drive setting from these screens.

## Field-grid comparison

| Patch | 10 pixels/µm | 20 pixels/µm |
|---|---:|---:|
| Bus beside ring | 2.3145% | 3.1808% |
| Two arcs | 1.9205% | 3.5754% |

These are cross-window fractions of accumulated squared E field for the local dielectric diagnostic. Both change substantially under refinement. Do not use them as coupling probabilities or to update the ring network. The higher-resolution run alone does not settle the discrepancy.

## Methods and limits

1. **Mask integrity.** Inspect flattened 1 nm GDS regions. Require matching 203, 204 and 99 geometry, empty 22 and etched-label polygons, eight TiN components, sixteen Al components, two assigned contacts per heater and positive projected optical clearance. The existing R1 generator, radial cuts, KLayout checks and pinned pre-DRC remain separate checks. Text labels are excluded from polygon comparisons. The readiness check reads public reports generated in the same CI workspace. Independent users should regenerate reports with each mask revision.
2. **3D electrodynamics.** The C++ diagnostic advances six staggered Maxwell components for a local 12 × 8 × 8 µm interaction segment. A Gaussian transverse current pulse centered at 1550 nm excites the lower guide. Compare a straight bus beside a curved guide and two opposing arcs at 10 and 20 pixels/µm. The time step is 0.48 grid spacings in c=1 units. Integrate squared electric field in two finite observation windows at x=4 µm and divide the upper sum by the combined sum. The result is sensitive to launch, window position, staircasing, pulse bandwidth and the graded sponge. The sponge overlaps the lower substrate region. No modal power, calibrated insertion loss or scattering coefficients follow from this quantity. Both layouts share this dielectric-only diagnostic. Keep [the high-memory Meep study](measurement/SIN300_3D_COUPLER_CONVERGENCE_STUDY.md) separate. It requires port normalization, mesh, domain and PML sweeps and independent review. The entire eight-ring device has not been simulated with 3D Maxwell fields.
3. **Electrothermal response.** Compute ideal resistance ρL/(wt). For each dissipated watt distribute heat uniformly across the GDS TiN footprint including leads. The insulating top surface bounds an oxide slab over semi-infinite silicon. Approximate the SiN layer by oxide for heat spreading. At depth z and lateral distance r the surface point response is 1/(2πk) times the sum of 1/hypot(r,z) and image pairs at depths 2nh ± z weighted by [(k−kSi)/(k+kSi)]ⁿ. Use 1,200 pairs, interpolate in distance and average over ring centerlines. Compare 1 µm / 256 angles with 0.5 µm / 512 angles. Apply ΔT = ZP. A homogeneous-medium test removes all images. This linear model omits Al heat spreading, contact resistance, spatial current crowding, TCR, mount, transients and measured boundary conductance. It cannot qualify drive limits.
4. **Metal sensitivity.** Solve symmetric TE slabs vertically then laterally using the pinned dielectric indices. Sample separable normalized intensity over each metal footprint on a 250 nm grid. Integrate the evanescent tail through 220 nm at the oxide surface for either metal independently. The first-order coefficient is (10/ln 10) × 10⁴ × k₀ × overlap / n_eff in dB/cm per unit imaginary relative permittivity, with k₀ in inverse µm. This scalar weak-perturbation derivative excludes metal field redistribution and bends. Very small tails are unreliable. Actual absorption stays null pending complex film constants and a vector metal-inclusive solution.
5. **Tolerance and optimization.** A vertical slab solution feeds a lateral tridiagonal scalar eigensolver. Half the propagation-constant difference gives a straight-pair coupling proxy. Evaluate five gaps on the same 1,024 seeded uniform draws of common width and height errors. The width changes the edge gap at fixed pitch. Bounds are exploration assumptions. Minimize RMS deviation from the nominal R0 coupling proxy. The 500 nm baseline remained the best tested option. This objective tests retention of baseline coupling. It cannot establish an ideal circuit target or production yield. The half-grid result offers a discretization check.
6. **Loss and quantum process.** In the separate two-fusion CZ scenario the depolarization multiplier is (visibility × exp(−2μ))². Gaussian controlled-phase noise attenuates coherence by exp(−σ²/2). Integrate the trace overlap with the ideal CZ and convert process fidelity to conditional average using (4Fₑ+1)/5. Independent Gauss–Hermite integration checks the formula. The legacy scenario gives 92.76% process fidelity and 94.21% conditional average, below the 99% target. Single-photon availability equals detector efficiency times 10^(−loss_dB/10). This assumes erasures are flagged and separates availability from conditional fidelity. The phase slider adds independent jitter. The passive CROW cannot demonstrate this logical process. Existing tomography and qualification checks remain authoritative.

## Replication

Use Python 3.12, a C++17 compiler (g++), and the repository dependencies. Follow [the R1 build](architecture/SIN300_R1_EXTERNAL_CONTACT.md) first. Generate and audit the R0 ring heater mask in the same checkout. Run the commands below from the repository root.

```sh
python -m pip install -r requirements.txt -r requirements-gds.txt -r requirements-r1-geometry.txt
python tools/generate_sin300_ring_heater_candidate.py
python tools/audit_sin300_ring_heater_candidate.py
OPENBLAS_NUM_THREADS=1 python tools/research_screen.py
python -m unittest discover -s tests -p test_research_screen.py -v
python tools/replicate_research.py
python tools/build_research_console.py
```

Open results/research_console.html locally. No network is needed to operate the console. The Verify workflow archives it alongside research_screen.json and research_readiness.json. Local replication reports missing public reports explicitly. CI requires both. For independent review record the commit, compiler, dependency versions, mask hashes and input seed. GDS timestamps can change file digests. Compare regions before attributing differences to physics. Compare the channel integral, all 64 matrix entries, geometry search and both field grids. Investigate discrepancies before using the results in designs.

## Release decision

**Blocked.** A public rule screen only checks a subset of layout constraints. Review the current foundry submission requirements, final cell naming and label polarity, wafer stack, cladding, metal interface, package and fiber access, bonding, current density, full DRC and connectivity. Obtain signed process and independent design review, then measure reference and heater coupons. Record uncertainty and correlate optical, thermal and electrical data before promotion. The dashboard is an offline scenario twin with no measured feedback. No production yield, 99% hardware fidelity or manufacturing authorization is inferred.
