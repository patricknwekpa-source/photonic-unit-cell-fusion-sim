# PDK selection and layer-by-layer qualification plan

**Status: Step 0 complete as a project decision record; Step 1 source/layer contract automated. No mask release or fabrication approval is implied.**

## 1. Correct PDK family for this device

The design is a 1550 nm silicon-nitride photonic CROW. It needs optical waveguide, bend, grating-coupler, ring-coupler and optical material definitions. A CMOS PDK is not interchangeable with that process.

| PDK / route | Technology | Use in this project |
|---|---|---|
| CORNERSTONE SiN300 | 300 nm silicon nitride photonics | **Active optical mask-set target** |
| SiEPIC EBeam | Silicon-on-insulator photonics | Alternative optical platform only; requires a full process/architecture migration |
| SkyWater SKY130 | Bulk CMOS electronics | Possible separate heater-controller / monitor ASIC; not the photonic mask set |
| GlobalFoundries GF180MCU | Bulk CMOS electronics | Possible separate controller ASIC; not the photonic mask set |
| Tiny Tapeout | ASIC shuttle service using specified CMOS PDKs | Potential separate electronics-die route, not a SiN photonics process |
| Efabless | Historical ASIC shuttle provider | Do not assume it is currently operating; Tiny Tapeout reported its shutdown in March 2025 |

The SKY130 and GF180MCU releases are useful open-source electrical PDKs, but their published process definitions are CMOS technologies and their upstream documentation labels the open releases experimental preview / alpha. They do not supply the SiN300 optical cross-section, ring-resonator cells, optical coupler models or photonic DRC contract needed by this CROW. Tiny Tapeout currently documents SKY130A, IHP SG13G2 and GF180MCU shuttles; this can be considered later for a **separate** electrical controller die. Shuttle fabrication is priced separately from open PDK access.

SiEPIC EBeam is a genuine open silicon-photonics PDK with KLayout layer definitions, photonic PCells, verification and circuit-simulation support. It is a technically relevant alternate photonics platform, but it is not the same material stack as CORNERSTONE SiN300. We must never combine its layers or cells with the active SiN300 GDS.

CORNERSTONE's public SiN300 PDK is the closest match to the existing architecture: 300 nm SiN on 3 µm BOX, 2 µm top oxide, TiN heater filament and aluminium contacts. The pinned source commit and files are recorded in \`config/open_pdk_target.yaml\`. CORNERSTONE's PDK repository separates process overview, components, cross-sections, materials, floorplans, DRC and layer-property files. The current public live call lists SiN 300 nm MPW #14 with a 20 January 2027 sign-up deadline and 17 February 2027 design-submission deadline; confirm capacity, cost and terms directly before planning a tape-out.

**Open PDK does not mean free wafer fabrication.** The PDK can be publicly accessible while shuttle area, metallisation, packaging, import charges and engineering services remain chargeable. Any subsidy is eligibility-dependent and must be confirmed with the foundry.

## 2. Physical stack contract (pinned CORNERSTONE SiN300)

| Physical stratum | PDK nominal | Mask treatment |
|---|---:|---|
| Buried oxide (BOX) | 3.0 µm SiO₂ | Unpatterned; no GDS mask layer |
| Optical core | 0.300 ± 0.015 µm SiN | Layer 203/0 selected light-field definition; 204/0 is an alternative dark-field definition |
| Top cladding | 2.0 ± 0.2 µm SiO₂ | No opening mask by default; optional openings on 22/0 require a specific foundry-approved reason |
| Heater filament | 0.220 ± 0.010 µm TiN | Layer 39/0 |
| Heater contacts / routing | 0.220 ± 0.010 µm Al | Layer 41/0 |

The process has heaters but no standard TFLN layer and no RF-electrode layer. The current route is a thermally trimmed SiN resonator demonstrator, not a monolithic fast electro-optic TFLN gate.

## 3. GDS layer register and acceptance boundaries

All dimensions below are in micrometres unless stated otherwise. Rules are transcribed from the pinned \`SiN300/process_overview.yaml\` and \`SiN300/drc_rules.lydrc\`; the automated audit downloads and verifies both source files against their Git blob hashes.

| GDS layer/datatype | PDK name | Physical / logical role | Public pre-DRC values | Current policy |
|---|---|---|---|---|
| 203/0 | SiN_Etch1_LF_300nm | Light-field protected SiN waveguide/core mask | 0.25 min feature, 0.25 min gap; conditional 0.35 width rule for long features | **Selected** for the SiN optical core |
| 204/0 | SiN_Etch1_DF_300nm | Dark-field etch geometry | 0.25 base feature/gap; conditional 0.35 gap rule for long gaps | Present in the pinned official 1550 nm grating-coupler cell; preserve the upstream cell exactly. Do not use as a second general strip-waveguide mask |
| 39/0 | Heat_Fil_LF | TiN heater filament | 0.60 min feature, 5.0 min gap | Candidate heater geometry only; electrical/thermal qualification remains open |
| 41/0 | Heat_CP_LF | Aluminium heater contact pads / routing | 2.0 min feature, 5.0 min gap | Candidate contacts only; contact resistance and process sign-off remain open |
| 22/0 | Clad_Open_DF | Top-oxide opening mask | 20.0 min feature, 20.0 min gap | Intentionally empty in the current CROW candidate; do not add windows without foundry review |
| 99/0 | Floorplan | Cell outline / design-area control | 1 nm grid; pre-DRC checks 11.47 × 15.45 mm user area | Information layer, but required for the pinned pre-DRC area check |
| 100/0 | Label_Etch_DF | Labels / text | Process overview and macro disagree on whether label geometry is DRC-checked | Keep labels conservative; ask CORNERSTONE to resolve the rule-source conflict |
| 140/1 | PD_BBox | Photodetector bounding-box marker | Information-only | Include only when the corresponding detector component requires it |
| 147/1 | PD_Active | Photodetector active-area marker | Information-only | Include only when the corresponding detector component requires it |
| 150/1 | PD_Exclusion | Photodetector exclusion marker | Information-only | Include only when the corresponding detector component requires it |

### Source inconsistency found: layer 100/0

The pinned process overview describes layer 100/0 labels as not checked in DRC. The pinned DRC macro nevertheless defines 0.25 µm width and spacing checks for that layer. This audit records the contradiction as a warning and asks for foundry clarification. It does not silently choose one source over the other.

### Layer 203/0 versus 204/0: waveguide cross-section and official grating-coupler exception

The pinned `strip_1550nm` cross-section references the 1.2 µm straight SiN waveguide on 203/0. The project therefore selects 203/0 as its general CROW waveguide/core definition.

There is an important standard-component exception: the pinned official `SiN300_1550nm_TE_strip_GC.gds` contains **one 203/0 polygon and thirty 204/0 polygons**. The existing generator imports this exact foundry component, checks its upstream Git blob SHA `0be67914a4907d61f5765d9fce91ec383782cd35`, and retains its layer geometry in the optical candidate. Thus 204/0 is not empty in the complete optical candidate, even though it is not the selected straight-strip cross-section.

Do not redraw the grating, move its polygons between layers, or interpret 203/0 and 204/0 as two interchangeable general waveguide masks. Keep the foundry component intact and obtain foundry clarification before changing its layer assignment or mask polarity. CI already checks the pinned component hash, its layer polygon counts, and the two grating-coupler instances in the candidate GDS.

### Why 22/0 stays empty for now

The pinned DRC macro flags a void/undercut warning when 203/0 or 204/0 features narrower than 0.6 µm overlap a cladding-opening window. The CROW's nominal 0.5 µm coupling gaps make cladding openings a process-sensitive choice. The current layer-22 export therefore remains empty pending a written process recommendation.

## 4. Optical cross-section check

The pinned \`cross_sections/cross_sections.yaml\` defines \`strip_1550nm\` as a 1.2 µm SiN strip on layer 203/0, with a 30 µm minimum bend-radius reference and TE00/TM00 modes at 1550 nm. The design uses an 80 µm nominal ring radius, which is above that reference value, but the exact curved ring-to-ring and bus-to-ring coupling still requires a full-vector finite-coupler model. The straight-guide supermode result is not a CROW coupling-rate extraction.

## 5. Step 2 optical coupler screening: current evidence and boundary

The pinned official 1550 nm grating-coupler **GDS and YAML metadata** are now both fetched from the same pinned PDK commit and checked against their Git blob SHA-1 values. CI verifies the cell name/type, 203/0 and 204/0 polygon counts, the vertical SMF-28 fibre port, the 1550 nm TE00 strip_1550nm on-chip port, and the two instances in the candidate layout. The upstream geometry itself is copied unchanged; no grating teeth are redrawn.

The port contract is recorded explicitly: `vertical_1` is at (-200.342, 0) µm, orientation 180°, width 10 µm, with a 13.7° cladding coupling angle and SMF-28 at 1550 nm; `o1` is at (0, 0) µm, orientation 0°, using the `strip_1550nm` TE00 mode. The generator derives its die-edge clearance guard from the pinned `vertical_1` coordinate and adds a 1 µm margin.

A separate local-supermode screen uses the full-vector FEM straight-pair split at the nominal 0.5 µm edge gap and computes additional full-vector 2-D local straight-pair splits at increasing gaps. For an 80 µm radius, the local edge gap varies with tangent coordinate (y) as:

- Adjacent equal-radius ring arcs: `g_rr(y) = g0 + 2(R - sqrt(R^2 - y^2))`.
- Straight bus tangent to a ring: `g_br(y) = g0 + (R - sqrt(R^2 - y^2))`.

The local supermode splitting gives `kappa(y) = pi * delta_neff(g(y)) / lambda`; the adiabatic, lossless two-guide approximation integrates this as `P_cross = sin^2(integral(kappa(y) dy))`. The report records the sampled local gaps, phase integral, ideal cross-power fraction and a conditional upper bound for the omitted weak-coupling tails.

**This is a reduced screening model, not a full curved-device Maxwell solution.** It uses straight local cross-sections and omits curvature-induced mode deformation, bend radiation, back-reflection, metal absorption, sidewall disorder and the finite silicon-substrate boundary. It must not be used to populate the CROW SAX coupling rates. A full-wave 3-D curved-coupler S-matrix or measured coupling test coupon remains a release blocker.

The official grating geometry/port contract and the local-supermode screen are independent checks: a verified standard grating cell does not validate the custom ring coupler, and a local coupler screen does not certify grating efficiency or fibre alignment.

## 6. Step-by-step qualification sequence

| Step | Scope | Required evidence before it can pass |
|---|---|---|
| 0 — PDK family selection | Choose photonics vs CMOS process | Technology class, target material stack, foundry service and licence/access terms recorded |
| 1 — Source and layer contract | Every layer in this register | Pinned source hashes, layer-map equality, KLayout layer properties, DRC-layer references and cross-section match; automated in CI |
| 2 — Optical masks 203/0 and 204/0 | CROW strip waveguides plus official grating-coupler layer geometry | 203/0 remains the selected strip cross-section; preserve the exact pinned GC GDS + YAML; local-supermode curved-gap screen is informational only; full-wave 3-D curved-coupler S-matrix, disorder sensitivity and foundry review remain required |
| 3 — Heater masks 39/0 and 41/0 | TiN filaments and Al pads | Per-ring geometry, connectivity, contact overlap, foundry sheet/contact resistance, current-density/temperature limits and 3-D thermal cross-talk |
| 4 — Cladding mask 22/0 | Oxide openings | Either intentionally empty or a written foundry-approved window design; overlap warning and optical/heater impact evaluated |
| 5 — Control and annotation layers 99/0, 100/0, 140/1, 147/1, 150/1 | Cell area, labels and optional detector markers | Top-cell / area / grid validation, label rule clarification, only required detector markers present |
| 6 — Full-mask integration | Composite GDS/OASIS | Deterministic layer exports, checksum manifest, public pre-DRC, foundry full DRC, connectivity review and foundry design review |
| 7 — Release | Foundry submission package | All prior evidence, written foundry acceptance, run slot, final price and institutional terms confirmed |

No layer receives a fabrication-ready PASS from a geometry-only audit. Optical, electrical, thermal and foundry checks remain separate evidence classes.

## 7. Automated audit commands

Run the pinned source download and layer-contract check:

\`\`\`bash
bash tools/fetch_and_audit_sin300_pdk.sh
python -m unittest discover -s tests -p "test_sin300_pdk_layer_contract.py" -v
\`\`\`

The report is written to \`results/sin300_pdk_layer_contract_audit.json\`. It includes source Git blob SHA checks, every layer's GDS ID/name, KLayout layer-property presence, DRC macro references, stack checks and the optical cross-section comparison.

This **PDK contract PASS is not a GDS mask PASS**. The existing current-layout compatibility audit remains blocked, and the fabrication-readiness gate must stay fail-closed until all foundry evidence is supplied.

## 8. Primary references

- CORNERSTONE PDK repository: https://github.com/cornerstone-uos/cornerstone-pdk
- Pinned SiN300 process overview: https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/8ee990c9cfe779afababc51a16a87ba64b7daee1/SiN300/process_overview.yaml
- Pinned SiN300 KLayout layer properties: https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/8ee990c9cfe779afababc51a16a87ba64b7daee1/SiN300/layers.lyp
- Pinned SiN300 DRC macro: https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/8ee990c9cfe779afababc51a16a87ba64b7daee1/SiN300/drc_rules.lydrc
- Pinned SiN300 optical cross-sections: https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/8ee990c9cfe779afababc51a16a87ba64b7daee1/SiN300/cross-sections/cross_sections.yaml
- SiEPIC EBeam photonics PDK: https://github.com/SiEPIC/SiEPIC_EBeam_PDK
- SkyWater SKY130 PDK: https://github.com/google/skywater-pdk
- GlobalFoundries GF180MCU PDK: https://github.com/google/gf180mcu-pdk
- Tiny Tapeout process specifications and shuttles: https://tinytapeout.com/specs/analog/ and https://tinytapeout.com/chips/
