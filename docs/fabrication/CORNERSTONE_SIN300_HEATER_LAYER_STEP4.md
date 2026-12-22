# CORNERSTONE SiN300 — heater layers 39/0 and 41/0 (Step 4)

**Status:** official heater-reference coupon generated as a candidate. This is not a per-ring heater implementation and is not fabrication-ready.

## Chosen architecture

The open-PDK route is CORNERSTONE SiN300 with eight passive SiN rings and eventual TiN thermal trimming. The route no longer contains monolithic TFLN or an on-chip RF electro-optic modulator. Thermal tuning is quasi-static; it does not reproduce the original fast Pockels-effect time-bin gate.

## What the official PDK actually provides

The pinned upstream file is `SiN300/components/Heater.gds` from CORNERSTONE PDK commit `8ee990c9cfe779afababc51a16a87ba64b7daee1`. Its Git blob SHA is checked before the generator uses it:

`354dbeae9cbbf9a6c99065137fc5b3db0259448d`.

The associated `Heater.yaml` names the cell `Heater`, classifies it as a TOPM component, and defines two electrical-DC ports. The GDS cell contains one 39/0 filament polygon and two 41/0 contact polygons. The observed reference cell bounding box is approximately 249.1 × 180.9 µm.

| Layer | Foundry name | Material | Function | Public MPW #14 rule/guidance |
|---|---|---|---|---|
| 39/0 | Heat_Fil_LF | TiN | Heater filament | 0.6 µm minimum width; 5 µm minimum gap; 2.0 µm recommended width |
| 41/0 | Heat_CP_LF | Al | Electrical contact pads / routing | 2.0 µm minimum width; 5 µm minimum gap |

The pinned upstream reference heater's straight filament is approximately 0.9 µm wide. It exceeds the 0.6 µm hard minimum in the public process data but is below the MPW #14 recommended 2.0 µm width. This discrepancy is explicitly flagged for foundry clarification and performance review. The upstream reference is not silently widened.

## Generated test coupon

The repository generator imports and hash-verifies the official GDS and places eight identical reference heaters in a separate test area, away from the CROW optical circuit. The copies are placed with 50 µm clear space between their bounding boxes. This is a small characterization array intended to make the process reference visible and to permit future resistance / thermal-efficiency characterization.

It does **not** mean that each CROW ring has a heater. The reference cell is a straight thermo-optic phase-shifter, not a curved ring heater. The project still needs a custom per-ring thermal design, electrical routing, resistance and power calculations, temperature-rise modelling, tuning-range simulation, and thermal-crosstalk evaluation before ring tuning can be claimed.

## Files generated in CI

- Combined optical + heater-reference master: `gds/open_pdk_sin300/Cell0_INSTITUTION_PENDING_HEATER_TEST_CANDIDATE.gds`
- Layer 39/0 export: `gds/open_pdk_sin300/layer_39_tin_heater_test_coupons_candidate.gds`
- Layer 41/0 export: `gds/open_pdk_sin300/layer_41_al_contact_test_coupons_candidate.gds`
- Manifest: `gds/open_pdk_sin300/sin300_heater_test_coupon_manifest.json`
- Structural audit: `gds/open_pdk_sin300/sin300_heater_test_coupon_audit.json`

The generator and audit scripts do not mirror the upstream PDK binary into source control; they download it from the pinned upstream commit, check its Git blob SHA, and record the downloaded file's SHA256.

## Checks

The structural audit checks the master cell, 1 nm grid, expected layer/datatype whitelist, official source component counts, eight heater references, 16 Al contact shapes, contact-to-filament geometric overlap, 5 µm same-layer spacing, layer-only exports, and manifest checksums.

A structural PASS is not an electrical connectivity/LVS pass. It does not calculate heater resistance or thermal efficiency and is not KLayout DRC, CORNERSTONE pre-DRC, full foundry DRC, or foundry approval.

## Remaining work for actual ring heating

1. Obtain written clarification from CORNERSTONE on the 0.9 µm upstream reference versus the 2.0 µm MPW #14 recommended filament width.
2. Design a curved / locally coupled TiN heater per ring using the actual top-cladding stack and foundry-approved heater-to-waveguide separation.
3. Define non-crossing 39/0 routes and 41/0 contact/pad geometries with 5 µm minimum spacing.
4. Calculate resistor length, resistance, drive current, dissipated power, steady-state temperature rise and maximum safe drive.
5. Model thermal crosstalk between the eight rings and the induced resonance shifts.
6. Simulate the optical response after thermal tuning and check the full optical/electrical candidate against the MPW #14 runset.
7. Obtain CORNERSTONE pre-submission review and full foundry DRC.

## Source references

- [Pinned CORNERSTONE heater GDS](https://github.com/cornerstone-uos/cornerstone-pdk/blob/8ee990c9cfe779afababc51a16a87ba64b7daee1/SiN300/components/Heater.gds)
- [Pinned CORNERSTONE heater metadata](https://github.com/cornerstone-uos/cornerstone-pdk/blob/8ee990c9cfe779afababc51a16a87ba64b7daee1/SiN300/components/Heater.yaml)
- [Pinned SiN300 process overview](https://github.com/cornerstone-uos/cornerstone-pdk/blob/8ee990c9cfe779afababc51a16a87ba64b7daee1/SiN300/process_overview.yaml)
- [CORNERSTONE MPW #14 live call](https://cornerstone.sotonfab.co.uk/mpw/live-calls/)

Review date: 2026-12-22.
