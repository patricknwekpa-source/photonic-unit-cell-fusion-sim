# Step 2 — SiN300 architecture freeze candidate and MPW #14 rule audit

**Selected route:** CORNERSTONE 300 nm SiN with TiN thermal tuning.

**Why this route:** it is the open photonic process that best fits the no-NDA/no-PDK-license-fee constraint while retaining the passive SiN CROW/resonator core. The cost of this choice is that the chip no longer has monolithic TFLN or RF electro-optic modulators. Thermal heaters provide static/quasi-static tuning; any nanosecond time-bin modulation must be provided by external equipment or a separate compatible active process.

This document is the second engineering step. It freezes a candidate physical architecture for review; it does not release mask polygons.

## 1. MPW #14 is the controlling run specification

The December 2026 CORNERSTONE SiN MPW #14 design-guidelines PDF takes precedence over generic/older PDK notes for this call.

- Sign-up deadline: **20 January 2027, 23:59 UK time**.
- Design submission deadline: **17 February 2027, 23:59 UK time**.
- User cell: **11.47 × 15.45 mm**.
- Approximate physical die: **12.5 × 16.5 mm**.
- GDSII or OASIS; manufacturing grid: **1 nm**.
- Required top-cell naming pattern: `Cell0_[Name of Institution]`.
- CORNERSTONE adds alignment marks outside the user design area.
- Purchase order required with submission and institution must pre-authorise foundry terms.

Published MPW #14 access rates are £19,980 with metallisation and £9,470 without metallisation, before VAT and other charges. This design uses heater metallisation, so the with-metallisation price is the relevant public reference. A current official quotation is required before committing.

## 2. Exact process stack

| Layer | Material | Nominal thickness | Process |
|---|---|---:|---|
| Substrate | Crystalline Si | — | Single-side polished SiNOI wafer |
| BOX | Thermal SiO₂ | 3 µm | Buried oxide |
| Core | LPCVD SiN | 300 ± 15 nm | Full 300 nm etch to BOX |
| Top cladding | SiO₂ | 2 µm ± 200 nm | Deposited cladding |
| Heater filament | TiN | 220 nm ± 10 nm | Layer 39 |
| Heater contacts | Al | 220 nm ± 10 nm | Layer 41 |
| Cladding opening | SiO₂ etch | full 2 µm | Layer 22 |

No TFLN layer or RF electrode stack is offered in this standard SiN300 process.

## 3. MPW #14 layer map and mask semantics

| GDS layer/datatype | Mask function | MPW #14 rule / instruction |
|---|---|---|
| 203/0 | Silicon nitride etch 1, light field | Draw protected waveguides and retained SiN. 250 nm feature and 250 nm gap with 20 µm max feature length; features wider than 350 nm have no length restriction. |
| 204/0 | Silicon nitride etch 1, dark field | Used for etched structures such as grating features. 250 nm feature and 250 nm gap with 20 µm max feature length; long gaps use 350 nm minimum gap. Overlap 203 where the official grating/component cell requires it. |
| 39/0 | TiN heater filament | 600 nm minimum width; 5 µm minimum gap. Foundry recommends 2 µm filament width for robustness and high-load operation. |
| 41/0 | Aluminium heater contact pads/routing | 2 µm minimum width; 5 µm minimum gap. At least 2 µm overlap with layer 39 is recommended. |
| 22/0 | Top-cladding opening, dark field | 20 µm minimum feature and gap; opening at least 20 × 20 µm. |
| 100/0 | Labels | No DRC; CORNERSTONE merges labels into layer 203. |
| 99/0 | Cell outline | Information-only design boundary, exactly 11.47 × 15.45 mm. |
| 140/1, 147/1, 150/1 | Photodiode information layers | Not processed; only relevant if photodiode integration is requested. |

**Mask polarity is not cosmetic.** Layer 203 features are protected from the SiN etch. The foundry grows the 203 geometry by 5 µm to create surrounding trenches, subtracts the waveguide region, then merges the result with layer 204 and layer 100. Do not rename or convert old logical layers by number alone.

## 4. Additional MPW #14 rules that affect this design

1. A minimum 10 µm spacing between unrelated waveguides is recommended to avoid accidental optical coupling.
2. Our CROW requires intentional coupling at 0.5 µm ring-ring and bus-ring edge gaps. Those regions are deliberate exceptions to the spacing recommendation, not automatic rule waivers. They require simulation and explicit foundry review.
3. Heater filaments should use 2 µm width where possible. Their spacing must be at least 5 µm. Layer 39 and layer 41 should overlap by at least 2 µm.
4. Cladding openings should be at least 20 × 20 µm. Dense waveguide structures with gaps below 600 nm inside a cladding opening may be susceptible to undercut; the vendor's pre-DRC reports warnings for this condition.
5. The foundry's automatic DRC does not check every design requirement. The design-guidelines PDF and manual layer-by-layer review remain mandatory.

## 5. Candidate CROW geometry

To reconcile the prior GDS/simulation mismatch, the candidate uses the eight-ring count already configured in the SAX model.

| Parameter | Candidate value | Basis / status |
|---|---:|---|
| Ring count | 8 | Matches the present simulation baseline |
| Centreline radius | 80 µm | Matches the MPW #14 standard 1550 nm 90° bend component's suggested radius; not a ring-specific DRC rule |
| Waveguide width | 1.2 µm | PDK `strip_1550nm` reference cross-section |
| Ring outer radius | 80.6 µm | 80 µm centreline radius + half-width |
| Ring-to-ring edge gap | 0.5 µm | Intentional coupling candidate; not optically calibrated |
| Ring centre pitch | 161.7 µm | 2 × 80.6 µm + 0.5 µm |
| Bus-to-end-ring edge gap | 0.5 µm | Intentional coupling candidate; not optically calibrated |

The nominal eight-ring array span is 1,293.1 µm. This is a starting geometric estimate only. The 0.5 µm coupler gaps do not establish the requested coupling coefficient, loss, bandwidth, or CROW group delay.

The public standard-component document lists 1550 nm grating couplers (10 µm width, 200 µm length, 30 periods, 1.32 µm pitch, 0.5 fill factor, 19–20° fibre angle) and a 1550 nm 90° bend with suggested 80 µm radius. Use the official PDK GDS cells rather than reconstructing these components from summary dimensions.

## 6. Functional architecture consequence

The original design included an illustrative continuous TFLN region and RF-electrode shapes. Neither exists in this standard SiN300 process. They will be removed from the new mask architecture; they will not be mapped onto arbitrary process layers.

The new on-chip function is:
- passive SiN CROW/resonator array;
- independent TiN heater tuning, subject to a validated heater design and thermal-crosstalk model;
- grating-coupled optical I/O using standard PDK components.

Fast electro-optic modulation for 2 ns time-bin operations must be external to this die in the present process choice. The thermally tuned resonators must not be described as nanosecond switches or a complete monolithic time-bin gate.

## 7. Why no mask geometry was changed yet

The 203/204 optical layout can be drawn only after the optical coupler model is calibrated against the 300 nm SiN / 1.2 µm reference cross-section. Layer 39 and 41 cannot be safely drawn until the heater path, electrical contact topology, resistance, dissipated power, tuning range, and thermal crosstalk are defined. Layer 22 openings must be placed only where the actual component/process design requires them.

The public standard component library includes measured/characterised building blocks, but a CROW ring and its coupling regions are custom. We will use the official grating couplers and bend component, and keep the ring geometry custom but separately simulated.

## 8. Mask deliverables planned

One integrated MPW GDSII/OASIS submission will contain the full layer map and the correctly named top cell. Layer-specific GDS exports will be generated for independent review:

- `layer_203_sin_waveguides.gds`
- `layer_204_sin_grating_features.gds`
- `layer_39_tin_heaters.gds`
- `layer_41_al_contacts.gds`
- `layer_22_cladding_openings.gds`

Layers 99 and 100 remain in the integrated master as information/label data.

## 9. Release gates

- [ ] Calibrate the ring-ring and bus-ring coupling for the exact PDK cross-section.
- [ ] Verify 8-ring CROW spectrum/group delay and compare with the simulation model.
- [ ] Design and validate one independent TiN heater/contact pair per ring.
- [ ] Verify heater spacing, pad overlap, resistance, power and thermal crosstalk.
- [ ] Place official grating-coupler and bend GDS components.
- [ ] Place cladding openings only after checking the undercut warning conditions.
- [ ] Apply 1 nm grid, standard user cell floorplan and institutional top-cell name.
- [ ] Generate the integrated GDS/OASIS and all five audit exports.
- [ ] Run the KLayout pre-DRC and the full internal geometry audit.
- [ ] Obtain CORNERSTONE pre-submission review and full foundry DRC feedback.
- [ ] Record foundry acceptance before any fabrication-ready claim.

## Sources

- [CORNERSTONE SiN MPW #14 Design Guidelines (December 2026)](https://cornerstone.sotonfab.co.uk/wp-content/uploads/2026/12/CORNERSTONE-Silicon-Nitride-MPW-14-Design-Guidelines.pdf)
- [CORNERSTONE SiN300 Standard Components Library](https://cornerstone.sotonfab.co.uk/wp-content/uploads/2026/12/CORNERSTONE-Silicon-Nitride-MPW-14-Standard-Components.pdf)
- [CORNERSTONE MPW #14 Live Call](https://cornerstone.sotonfab.co.uk/mpw/live-calls/)
- [CORNERSTONE SiN300 open PDK source](https://github.com/cornerstone-uos/cornerstone-pdk/tree/8ee990c9cfe779afababc51a16a87ba64b7daee1/SiN300)

Public source review: 22 December 2026.
