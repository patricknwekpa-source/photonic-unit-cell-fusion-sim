# Open PDK Step 1 — CORNERSTONE SiN300 layer-by-layer qualification

**Purpose:** begin a genuinely open, NDA-free photonic process flow while keeping the design rules traceable to an upstream PDK revision.

**Candidate process:** CORNERSTONE SiN300, pinned to upstream commit `8ee990c9cfe779afababc51a16a87ba64b7daee1` (15 December 2026). The upstream process overview identifies the platform as public and lists its 300 nm SiN stack, layer definitions, and rule metadata.

**Status:** PDK profile and layer mapping reviewed; current project GDS is NOT compatible and has NOT been remapped. No GDS mask geometry has been changed in this step.

## 1. Why this process is selected for the open-PDK path

CORNERSTONE identifies itself as an open-source, license-free silicon-photonics prototyping foundry. Its community terms state that the PDKs are public, free of cost, and do not require an NDA. The foundry's bespoke fabrication page also says an NDA is not required unless requested.

The standard SiN300 process supports 1550 nm passive SiN routing and TiN thermal heaters. It does not include a TFLN film or RF electrode layers. This means it is a suitable open process for a SiN-only photonic redesign, not a drop-in replacement for the old monolithic SiN/TFLN stack.

**Cost distinction:** the PDK has no license fee. Fabrication, packaging, testing, and optional services are separate and require a quotation / purchase order. Open-source does not mean the physical wafer run is free.

## 2. Pinned upstream source files

- Repository: [cornerstone-uos/cornerstone-pdk](https://github.com/cornerstone-uos/cornerstone-pdk)
- Pinned commit: `8ee990c9cfe779afababc51a16a87ba64b7daee1`
- Process profile: `SiN300/process_overview.yaml`
- KLayout layer display: `SiN300/layers.lyp`
- KLayout pre-DRC: `SiN300/drc_rules.lydrc`
- Optical cross-sections: `SiN300/cross-sections/cross_sections.yaml`
- PDK changelog: `SiN300/CHANGELOG.md` (version 1.1.0, 29 July 2026)
- DRC script version: 4.2, released 11 December 2026.

The public PDK repository currently has no GitHub license metadata entry at the pinned snapshot. CORNERSTONE Community documentation states that community repository contributions are under the TAPR Open Hardware License. This project therefore pins and references upstream files rather than copying foundry assets into this repository. Confirm the applicable terms before redistributing any official PDK files.

## 3. Physical stack

| Stack element | Material | Nominal thickness | Tolerance | Patterned mask? |
|---|---|---:|---:|---|
| Substrate BOX | SiO2 | 3.0 µm | Not stated in process YAML | No |
| Waveguide core | SiN | 0.300 µm | ±0.015 µm | Yes, 203/0 or alternative polarity 204/0 |
| Top cladding | SiO2 | 2.0 µm | ±0.2 µm | Opening defined by 22/0 |
| Heater filament | TiN | 0.220 µm | ±0.010 µm | Yes, 39/0 |
| Heater contact / routing | Al | 0.220 µm | ±0.010 µm | Yes, 41/0 |
| TFLN | Not included | — | — | No |
| RF electrode stack | Not included in SiN300 | — | — | No |

## 4. Layer map — use these exact layer/datatype pairs

| Layer/datatype | PDK name | Physical meaning | Rule summary |
|---|---|---|---|
| 203/0 | SiN_Etch1_LF_300nm | Light-field SiN waveguide/core area; protected SiN remains | Min feature 0.25 µm; min gap 0.25 µm; long-feature width rule 0.35 µm per process metadata |
| 204/0 | SiN_Etch1_DF_300nm | Dark-field alternative etch definition | Min feature 0.25 µm; min gap 0.25 µm; extended-gap rule 0.35 µm per process metadata |
| 22/0 | Clad_Open_DF | Top-oxide opening | Min feature 20 µm; min gap 20 µm |
| 39/0 | Heat_Fil_LF | TiN heater filament | Min width 0.6 µm; min gap 5 µm |
| 41/0 | Heat_CP_LF | Aluminium heater contacts / electrical routing | Min width 2.0 µm; min gap 5 µm |
| 99/0 | Floorplan | Information-only cell outline | Standard design area 11.47 × 15.45 mm; final chip 12.5 × 16.5 mm |
| 100/0 | Label_Etch_DF | Text labels | Min feature 0.25 µm; min gap 0.25 µm |
| 140/1 | PD_BBox | Photodetector bounding-box marker | Information-only |
| 147/1 | PD_Active | Photodetector active-area marker | Information-only |
| 150/1 | PD_Exclusion | Photodetector exclusion marker | Information-only |

### Important mask-polarity rule

The PDK exposes two SiN etch definitions: light-field 203/0 and dark-field 204/0. The standard 1550 nm cross-section and reference components use 203/0. Use 203/0 as the initial reference polarity. Do not write both 203/0 and 204/0 for the same waveguide geometry unless CORNERSTONE explicitly instructs the project to use a different mask tone.

The 3 µm BOX is a physical substrate layer, not a patterned GDS mask. The old layer 1/0 “SiO2 buffer” polygon must not be copied into the new mask stack as though it defined the BOX.

## 5. Optical cross-section and components at 1550 nm

The upstream `strip_1550nm` cross-section specifies:

- SiN strip width: 1.2 µm
- Reference wavelength: 1550 nm
- Minimum bend radius: 30 µm
- TE00 and TM00 modes
- Optical geometry on layer 203/0

The public PDK contains reference components for straight waveguides, 90-degree bends, 1×2 MMIs, 2×2 MMIs, and grating couplers at 1550 nm. Use these validated reference components as the starting library rather than copying custom 0.8 µm waveguides or 20 µm couplers from the old exploratory layout.

A CROW/ring component is not listed as a fixed 1550 nm standard component in the SiN300 directory inspected for this step. Any custom ring geometry therefore needs its own modal, bend-loss, coupling, and process-corner validation.

## 6. Mapping the old five-file layout to SiN300

| Old logical layer | Old meaning | SiN300 disposition |
|---|---|---|
| 1/0 | SiO2 buffer / BOX placeholder | Remove as a mask. The BOX is part of the physical stack. |
| 2/0 | SiN optical geometry | Rebuild on 203/0 using the PDK cross-section. |
| 3/0 | Continuous TFLN film | No equivalent layer. This standard process cannot fabricate it. |
| 4/0 | RF/electrode placeholders | No RF layer. Redesign as functional TiN heaters on 39/0 and Al contacts on 41/0 if thermal tuning is adopted. |
| 10/0 | Labels | Rebuild on 100/0. |

The old layout cannot be mechanically layer-renumbered. Layer 3/0 and layer 4/0 represent physical features absent from the SiN300 stack, and the old heater-like polygons are not a functional heater circuit.

## 7. Current geometry incompatibilities discovered

| Current value | SiN300 reference | Assessment |
|---|---|---|
| Bus taper tip 0.15 µm | Public minimum feature 0.25 µm | Potential DRC failure; redesign required |
| Waveguide width 0.8 µm | Reference strip width 1.2 µm | Not the validated standard cross-section |
| Ring radius 10 µm | Minimum bend radius 30 µm | Outside the PDK reference bend specification |
| Six rings in GDS | Eight rings in simulation baseline | Physical/model baseline mismatch |
| 0.5 µm ring/bus gaps | Minimum gap 0.25 µm | Clears this scalar rule only; coupling still needs optical simulation |
| Continuous TFLN layer | No TFLN layer | Unsupported |
| RF electrodes | SiN300 has heater and contact layers, no RF stack | Unsupported as an RF modulator |

The public DRC script labels itself a **pre-DRC** and explicitly says CORNERSTONE performs a full DRC run on submission. The local script is valuable for engineering screening, but a local PASS is not foundry sign-off. No connectivity/LVS sign-off method has been confirmed for this photonic process.

## 8. Architecture consequence — decision required before GDS rewrite

There are two honest paths:

**Path A — strict open/no-NDA path:** redesign the mask as a SiN300 passive photonic circuit with TiN thermal phase shifters. Remove the TFLN layer and RF electrode assumptions. This is the path selected for the first open-PDK layer-map exercise.

**Path B — preserve TFLN electro-optic operation:** use a TFLN PDK such as Luxtelligence LNOI400 or a custom hybrid process. Luxtelligence publishes an MIT-licensed sample PDK with TFLN optical/electrical cells and a 1550 nm balanced directional coupler, but its DRC runset is separately obtained and its public documentation does not yet establish that every fabrication constraint is available without an NDA. It also describes an all-LNOI stack, not the old monolithic SiN/TFLN stack.

Do not merge the two layer maps into one GDS. A SiN300 mask and an LNOI400 mask are different process stacks. A two-die hybrid assembly would require a separate optical packaging/integration specification.

## 9. DRC and manufacturing sequence

1. Freeze the architecture: SiN300 + thermal tuning, or a separate TFLN/dual-die integration route.
2. Freeze ring count and all physical dimensions. Resolve the six-ring GDS versus eight-ring simulation mismatch.
3. Replace 0.15 µm taper tips, 0.8 µm guides, and 10 µm bends with PDK-compatible and optically validated structures.
4. Rebuild the optical routing using the SiN300 1550 nm standard cells and layer 203/0.
5. Add only functional TiN heaters and Al contacts on layers 39/0 and 41/0; use layer 22/0 only where the foundry-approved cladding opening design requires it.
6. Run the public KLayout pre-DRC and the project's geometric checks.
7. Submit the design for CORNERSTONE's full foundry DRC and correct all issues.
8. Record foundry DRC acceptance, any connectivity disposition, GDS checksums, and the final quotation / purchase order before calling it fabrication-ready.

## Sources

- [CORNERSTONE SiN300 PDK repository](https://github.com/cornerstone-uos/cornerstone-pdk/tree/main/SiN300)
- [CORNERSTONE community terms (free PDK, no NDA; TAPR OHL)](https://cornerstone-community.readthedocs.io/en/stable/guidelines/index.html)
- [CORNERSTONE bespoke fabrication process (NDA not required unless requested)](https://cornerstone.sotonfab.co.uk/bespoke-fabrication/)
- [CORNERSTONE SiN300 MPW #14 schedule](https://cornerstone.sotonfab.co.uk/mpw/live-calls/)
- [Luxtelligence LNOI400 open PDK repository](https://github.com/Luxtelligence/lxt_pdk_gf)
- [Luxtelligence PDK README and DRC access instructions](https://github.com/Luxtelligence/lxt_pdk_gf/blob/main/README.md)

Public-source review date: 2026-12-22.
