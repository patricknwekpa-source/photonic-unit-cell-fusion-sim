# CORNERSTONE SiN300 — Step 5: per-ring heaters, electrothermal model, and cladding decision

**Status:** preliminary 8-heater geometry candidate generated with structural checks. Not thermally qualified, optically qualified, foundry-DRC approved, or fabrication-ready.

## Current architecture

The active candidate is an eight-ring passive SiN CROW at 1550 nm on CORNERSTONE SiN300. Its planned tuning mechanism is static/quasi-static TiN heating. It does not include TFLN or an on-chip RF electro-optic modulator and therefore does not preserve the original fast monolithic time-bin gate functionality.

The optical candidate remains:
- 8 rings, (R=80,\mu\text{m}), SiN width (1.2,\mu\text{m});
- ring-ring and bus-ring edge gaps of (0.5,\mu\text{m});
- pinned standard CORNERSTONE 1550 nm grating-coupler geometry.

The 0.5 µm gaps are intentional optical coupling regions, not unrelated routing spacing. Their coupling strength is not determined by the GDS gap alone.

## MPW #14 rules used

The December 2026 CORNERSTONE SiN MPW #14 design guideline specifies:
- layer 39/0 (TiN heater filament): 0.6 µm minimum width and 5 µm minimum spacing; 2 µm filament width is recommended for robustness and thermal efficiency;
- layer 41/0 (Al contact pads/routing): 2 µm minimum feature and 5 µm minimum spacing;
- layer 39-to-41 overlap of at least 2 µm is recommended;
- layer 22/0 cladding openings: minimum 20 × 20 µm;
- dense waveguide arrangements with gaps below 600 nm inside layer-22 windows are susceptible to oxide undercut;
- the foundry recommends 10 µm separation between unrelated waveguides to suppress unintended coupling, while the CROW's sub-10 µm couplers are intentional and need optical/foundry review.

Source: [CORNERSTONE SiN MPW #14 Design Guidelines (December 2026)](https://cornerstone.sotonfab.co.uk/wp-content/uploads/2026/12/CORNERSTONE-Silicon-Nitride-MPW-14-Design-Guidelines.pdf).

## Candidate ring-heater geometry

The generated GDS places one independent open 300-degree TiN arc and two radial leads around each ring:
- TiN line width: 2.0 µm (the MPW #14 recommendation);
- TiN heater centerline radius: 77.0 µm, i.e. 3.0 µm inside the 80 µm optical ring centerline;
- two 40 µm radial leads run inward to 20 × 20 µm Al contact pads inside the ring;
- each ring has two pads, for 8 heaters and 16 pads total;
- ring 0 routes its terminals away from the upper input bus; ring 7 routes away from the lower output bus; interior rings alternate terminal sides.

The nearest projected edge separation between the 2 µm-wide heater arc and the 1.2 µm optical waveguide is 1.4 µm. The leads run inward and stay within each ring's interior rather than crossing the SiN guide; the earlier outward lead routing draft was corrected. The metal lies on the top surface of the nominal 2 µm SiO2 cladding, above the optical core. This is a geometry guard only: MPW #14 does not publish a ring-specific heater-to-waveguide spacing rule. CORNERSTONE must review the position, heater absorption risk, and optical loss before release.

The theoretical same-layer gap between adjacent circular heater arcs is:
[
161.7 - 2(77.0+1.0) = 5.7\,\mu\text{m}.
]
The polygon audit independently measures the actual layer-39 gap and requires at least 5 µm; it also checks that the maximum radial extent of each heater/contact remains inside the waveguide's inner edge. Layer-41 pad spacing is also measured and must be at least 5 µm.

The layer-39/41 association audit additionally requires eight disconnected TiN heater traces, 16 Al pads, exactly two pads assigned to each individual heater, and each pad to overlap exactly one heater. It checks the area-normalized overlap against the 2 µm recommended contact-overlap guidance and verifies the 20 × 20 µm pad dimensions. This catches a geometrically misplaced or unpaired terminal that a global count of 16 overlaps could miss. It is still a polygon-level association check, **not electrical LVS**: the public process reference does not give this custom structure's verified interlayer contact stack, contact resistance, sheet resistance, via/contact resistance, or electrical reliability limits. No electrical continuity or ohmic resistance is claimed from the GDS overlap alone.

This layout is a **candidate**, not a claim that an independent ring heater has already been validated. A 3D thermal model must determine whether the inner-arc placement provides enough and sufficiently uniform resonance tuning, and a mode solver must assess metal-induced optical loss.

## Layer 22/0 cladding openings: intentionally none

The candidate exports an empty layer-22 GDS cell and places no layer-22 shapes in the combined mask. This is a deliberate process choice, not an omitted file.

The CROW has 0.5 µm waveguide gaps, below the MPW #14 guideline's 0.6 µm threshold for dense structures susceptible to undercuts inside cladding-opening windows. The guideline describes a warning, not a blanket prohibition on layer-22 openings. No optical or packaging requirement currently justifies removing the nominal 2 µm oxide above the resonators. Retaining the oxide also preserves the designed oxide separation between the waveguide and top-surface heater.

Do not add broad windows over the resonator array or heater film without written foundry guidance and a thermal/optical reason. Ask CORNERSTONE whether any local window is required for the selected grating-coupler or probe strategy.

## Electrical model

The script estimates heater resistance using:
[
R=\rho\frac{L}{wt},\quad I=\frac{V}{R},\quad P=\frac{V^2}{R}.
]

Geometry uses the 300-degree arc and two 40 µm radial leads. It uses the MPW stack's nominal 220 nm TiN thickness. The single-point TiN resistivity value used in the original screening run was only an external assumption, not a CORNERSTONE specification. Step 7 supersedes it with an 80–400 µΩ·cm literature sensitivity range from different ALD TiN processes. The range is not a proxy for this foundry's film. Contact resistance, process variation, current-density limits and ageing remain unknown.

The MPW #14 quality-assessment target of less than 175 mW/π is for the foundry's standard straight-waveguide MZI test structure, not this custom ring-heater geometry. It is included only as a platform reference, not a measured or predicted result for this design.

## Temperature rise and thermal crosstalk

A defensible temperature-rise estimate needs an 8 × 8 steady-state thermal-impedance matrix (R_{\theta,ij}), including coupling among adjacent rings:
[
\Delta T_i=\sum_j R_{\theta,ij}P_j.
]

Neither the pinned CORNERSTONE public process overview nor the MPW #14 guideline provides that matrix, the custom heater/contact resistance, or a validated (dn_\text{eff}/dT) for this exact cross-section. A separate reduced 2-D layered line-source screen is now implemented in Step 7. It produces a screening 8×8 matrix and sensitivity corners, but does not replace 3-D FEM or a measured matrix; no foundry-qualified temperature rise, crosstalk, tuning range or safe drive limit is declared.

## Optical coupling calibration

The repository now includes a calibration ingestion script. For an adjacent-ring pair, the even/odd supermode frequency split (Delta f) gives the coupled-mode rate (J=\pi|\Delta f|). The eight-ring nearest-neighbour matrix is then diagonalized. The code does not assign a fabricated (kappa) from the 0.5 µm GDS gap.

Still required:
1. eigenmode/supermode or FDTD calculation using the 300 nm SiN / 1.2 µm guide and exact 0.5 µm gap;
2. bus-to-end-ring external coupling and intrinsic loss extraction;
3. measured/group index and dispersion data for the actual process/cross-section;
4. full circuit response validation against the intended resonance and coupling targets;
5. optical loss assessment with the metal arcs included.

## Local CORNERSTONE pre-DRC

The pinned public PDK includes a KLayout DRC macro (`SiN300/drc_rules.lydrc`, Git blob SHA `76b2fece16f4ade23b0bf9a6acd532e4bd514b38` at PDK commit `8ee990c9cfe779afababc51a16a87ba64b7daee1`). CI downloads this exact macro at build time and runs it in KLayout batch mode against the combined optical + ring-heater master. The `.lyrdb` marker report is uploaded as a workflow artifact and `tools/audit_sin300_cornerstone_pre_drc.py` parses the report, checks for the expected rule categories, and fails CI if any non-warning rule markers are present. The summary JSON records marker, violation and warning counts. The macro identifies itself as a **pre-DRC**; CORNERSTONE explicitly performs the full DRC after submission. A zero-marker result is not foundry approval.

The current CI command is equivalent to:

`klayout -b -rd input=<candidate.gds> -rd report=<pre_drc_report.lyrdb> -r <pinned drc_rules.lydrc>`.

## Generated outputs

- Combined optical + eight-ring heater candidate: `gds/open_pdk_sin300/Cell0_INSTITUTION_PENDING_RING_HEATER_CANDIDATE.gds`
- TiN heater layer: `gds/open_pdk_sin300/layer_39_tin_ring_heaters_candidate.gds`
- Al contact layer: `gds/open_pdk_sin300/layer_41_al_ring_heater_contacts_candidate.gds`
- Empty cladding-opening layer: `gds/open_pdk_sin300/layer_22_no_cladding_openings_by_design.gds`
- Manifest: `gds/open_pdk_sin300/sin300_ring_heater_candidate_manifest.json`
- Structural pre-audit: `gds/open_pdk_sin300/sin300_ring_heater_candidate_audit.json`
- CORNERSTONE public-PDK pre-DRC marker database: `results/sin300_cornerstone_pre_drc.lyrdb` (CI artifact)
- Parsed pre-DRC result summary: `results/sin300_cornerstone_pre_drc_summary.json` (CI artifact)
- Electrical/thermal screening model: `results/sin300_heater_electrothermal_screen.json`
- Optical calibration report: `results/sin300_crow_optical_calibration.json`

## What remains external before fabrication

- Obtain foundry acceptance of the heater-to-waveguide geometry, the intentional 0.5 µm optical couplers, and the empty layer-22 decision.
- Confirm actual TiN sheet resistance, pad/contact resistance, and any current-density/temperature operating limits with CORNERSTONE.
- Run a full 3D thermal FEM model, derive the 8 × 8 thermal-impedance matrix, and verify adjacent-ring crosstalk and resonance tuning range.
- Run eigenmode/FDTD coupling extraction and account for heater-induced optical loss.
- Run CORNERSTONE's KLayout pre-DRC and obtain the foundry's pre-submission design review/full DRC feedback.
- Set the institution-specific `Cell0_[Name of Institution]` top-cell name, pre-authorise foundry terms, complete MPW sign-up, and provide the required purchase order with submission.

**Release status remains: NOT FABRICATION READY.** The geometry and software checks are candidate engineering steps only; they do not replace foundry review or measured/physics-solver validation.
