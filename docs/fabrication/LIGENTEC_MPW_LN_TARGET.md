# LIGENTEC MPW-LN / AN800 target for the 1550 nm SiN–TFLN unit cell

**Decision:** use LIGENTEC as the preferred foundry candidate and target its **MPW-LN TFLN-modulator offering on the 800 nm SiN (AN800) platform**, subject to written confirmation from LIGENTEC for the intended run.

**Status:** superseded historical candidate. No LIGENTEC PDK is being used by the current open-PDK workstream. The current GDS remains exploratory and is not fabrication-ready.

## Why AN800 / MPW-LN is the best fit

The unit cell is designed around 1550 nm, which is in the telecom C-band. The required combination is low-loss passive SiN routing and TFLN electro-optic integration on the same photonic platform.

LIGENTEC's current MPW schedule lists the TFLN-modulator **MPW-LN** route with an **800 nm SiN** layer. LIGENTEC's platform FAQ explicitly recommends **AN800 for quantum PICs**, and describes its 800 nm high-confinement core as optimized for C-band and beyond. Its TFLN specification describes a TFLN slab overlay on SiN waveguides, adiabatic SiN–TFLN transition components supplied as PDK black boxes, compatibility with both AN350 and AN800 SiN PDK libraries, and RF termination structures.

AN350 remains a valid LIGENTEC SiN technology, especially for dense passive routing and C-band linear photonics. For this project's quantum-photonic / CROW concept, the foundry's own platform guidance makes AN800 the more directly aligned first choice. The exact cross-section and process module still require project-specific confirmation.

The public technology overview gives a **200 nm minimum-feature-size headline** for the general SiN platform. This is useful as an early screening reference only. It is not the rule deck and does not establish any particular minimum gap, taper-tip width, metal spacing, enclosure, density, or process-window limit.

## MPW timing (public schedule checked 2026-12-22)

The published schedule lists the preceding MPW-LN-09 submission window as 1–10 December 2026, which has closed. The next listed run is:

| Item | Published date |
|---|---|
| Run | LGT-MPW-LN-10 |
| Registration deadline | 1 February 2027 |
| Submission window opens | 1 February 2027 |
| Submission window closes | 22 February 2027 |

These are the dates shown on the public MPW schedule as reviewed on 22 December 2026. Confirm current availability, capacity, requirements and any schedule changes directly with LIGENTEC before planning a tape-out around these dates.

## What is known, and what remains unknown

| Item | Publicly established | Still required from LIGENTEC |
|---|---|---|
| Foundry / route | LIGENTEC; MPW-LN is listed for TFLN modulators | Project acceptance and run-specific confirmation |
| SiN core thickness | MPW-LN public listing: 800 nm | Tolerance, etch depth, sidewall angle, exact AN800 variant |
| Optical band | C-band is supported; AN800 is recommended for quantum PICs | Validated 1550 nm cross-section and dispersion model for this design |
| TFLN integration | TFLN slab overlay; adiabatic SiN–TFLN transitions are described as PDK components | LN thickness, crystal cut/orientation, bonding interface, overlay boundary rules, transition cells and loss models |
| Feature size | 200 nm high-level minimum-feature headline on the general SiN platform page | Layer-specific min/max widths, gaps, tips, notches, radii, density and tolerances |
| RF electrodes | RF materials/terminations are available in the TFLN flow | Approved metal stack, thickness, vias, clearances, pad openings, impedance and routing rules |
| GDS layer map | No project-specific map supplied to this repository | Official layer/datatype-purpose map and layer properties |
| DRC / LVS | LIGENTEC describes a PDK with DRC rules and characterized components | Licensed rule decks, supported LVS/connectivity method and run reports |

The PDK access form requires an organization and the name of its legal representative. LIGENTEC states that the full PDK is provided under a Design Kit License Agreement (DKLA) signed by an authorized representative of the company or university. The PDK includes validated component libraries, DRC rule files, design documentation and simulation models. The form also asks for organizational contact information. This needs to be arranged through the project's participating institution/company; no private PDK files or rules have been assumed or copied into this repository.

## Existing layout risks against the selected target

The present GDS is a custom logical-layer demonstrator, not a foundry-mapped design. Its current layer numbers (1/0, 2/0, 3/0, 4/0, 10/0) must **not** be interpreted as LIGENTEC layer numbers.

The current geometry contains the following high-priority items to resolve after the PDK is supplied:

1. **150 nm bus taper tips.** The generator uses 0.15 µm tips. This is below the 0.20 µm headline minimum-feature value on LIGENTEC's general SiN overview. Treat it as a potential rule violation or as a candidate for replacement by a foundry-qualified spot-size converter; do not claim it passes. The exact TFLN MPW rule and taper design must decide the final geometry.
2. **10 µm ring radius and 0.8 µm guide width.** These are provisional geometry values. Check bend loss, single-mode behavior, dispersion, sidewall sensitivity, and the actual AN800 PDK cross-section with the foundry models.
3. **0.5 µm ring/bus gaps and the 0.5 µm fusion-coupler gap.** These are geometric placeholders, not calibrated coupling targets. Recalculate coupling using the foundry cross-section and verify through the agreed mode solver/FDTD or compact-model workflow.
4. **20 µm fusion-coupler length.** It is explicitly a placeholder. Derive the required coupling length from validated supermode/eigenmode data and the intended 50:50 transfer target.
5. **Continuous rectangular TFLN layer.** This does not represent an approved TFLN mask. Replace it with the PDK-defined overlay window and foundry-provided SiN–TFLN transitions.
6. **RF/electrode polygons.** Layer 4 is an electrical placeholder. Replace it with approved RF metal, via, termination and pad structures, and verify RF/optical clearances.
7. **Footprint and periphery.** Die outline, scribe streets, seal structures, edge couplers, fibre interfaces, probe pads, density fill and pad openings all need foundry-specific definitions.
8. **Simulation/layout ring-count mismatch.** The shared simulation baseline models an 8-ring CROW, while the GDS layout baseline contains 6 rings. The ring count and physical parameters need one approved design baseline before final mask generation.

No geometry was silently altered to match the 200 nm headline number. A blind increase of the taper tip or a guessed metal/layer assignment could make the layout less correct, not more correct.

## Required next steps

1. Obtain written confirmation from LIGENTEC that MPW-LN-10 (or the selected later run) supports this 1550 nm design on the AN800 / 800 nm SiN base.
2. Obtain the applicable PDK, its version, the official layer map, cross-sections, transition and RF component cells, and the foundry DRC deck under the required DKLA.
3. Resolve the 6-ring GDS versus 8-ring simulation baseline and freeze a single approved physical specification.
4. Rebuild the five GDS deliverables using that layer map and validated PDK cells. Replace placeholder TFLN, electrode, coupler, taper and periphery shapes.
5. Run the internal geometry audit, foundry DRC, and the foundry-approved LVS/connectivity method where supported. Record tool versions and output checksums.
6. Only mark the design fabrication-ready after foundry review/acceptance for the selected run.

## Sources

- [LIGENTEC MPW runs and run schedule](https://www.ligentec.com/offering/mpw/)
- [LIGENTEC AN800 vs AN350 selection guidance](https://www.ligentec.com/faq/an800-vs-an350/)
- [LIGENTEC technology platforms](https://www.ligentec.com/technology/)
- [LIGENTEC TFLN modulator technical specifications](https://www.ligentec.com/tfln-modulator-technical-specifications/)
- [How to obtain the LIGENTEC PDK](https://www.ligentec.com/faq/how-to-get-pdk/)
- [LIGENTEC TFLN technology overview](https://www.ligentec.com/faq/tfln-technology/)

Public-source review date: 2026-12-22.
