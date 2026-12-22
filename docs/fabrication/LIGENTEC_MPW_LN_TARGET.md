# LIGENTEC MPW-LN / AN800 target for the 1550 nm SiN–TFLN unit cell

**Decision:** use LIGENTEC as the preferred foundry candidate and target its **MPW-LN TFLN-modulator offering on the 800 nm SiN (AN800) platform**, subject to written confirmation from LIGENTEC for the intended MPW run.

**Status:** platform selected for planning; PDK not acquired; current GDS remains exploratory and is not fabrication-ready.

## Why this is the best fit

The unit cell is designed around 1550 nm, which is in the telecom C-band. The required combination is low-loss passive SiN routing and TFLN electro-optic modulation on the same photonic platform.

LIGENTEC's public MPW page lists TFLN modulators through its MPW-LN runs and lists the MPW-LN SiN thickness as 800 nm. LIGENTEC's technology information describes AN800 as optimized for the C-band, while its TFLN technical specification describes a TFLN slab overlay on SiN waveguides, foundry-provided adiabatic SiN–TFLN transition components, and compatibility with both AN350 and AN800 SiN PDK libraries. LIGENTEC also describes 200 mm manufacturing.

The public technology overview gives a 200 nm minimum feature-size headline for the SiN platform. This is useful as an early screening reference only. It is not the rule deck and does not establish any particular minimum gap, taper-tip width, metal spacing, enclosure, density, or process-window limit.

## Important public-data qualification

LIGENTEC's current MPW schedule identifies MPW-LN as the TFLN-modulator route and lists 800 nm SiN for that run family. Its TFLN specification also describes both 350 nm AN350 and 800 nm AN800 platforms. Therefore this repository records **MPW-LN / AN800 as the planning target**, but the exact stack, module availability, and applicable PDK revision must be confirmed with LIGENTEC for the chosen run before geometry is changed.

## What is known, and what remains unknown

| Item | Publicly established | Still required from LIGENTEC |
|---|---|---|
| Foundry / route | LIGENTEC; MPW-LN is listed for TFLN modulators | Project acceptance and run-specific confirmation |
| SiN core thickness | MPW-LN public listing: 800 nm | Tolerance, etch depth, sidewall angle, exact AN800 variant |
| Optical band | C-band is supported; AN800 is described as C-band optimized | Validated 1550 nm cross-section and dispersion model for this design |
| TFLN integration | TFLN slab overlay; adiabatic SiN–TFLN transitions are described as PDK components | LN thickness, crystal cut/orientation, bonding interface, overlay boundary rules, transition cells and loss models |
| Feature size | 200 nm high-level minimum-feature headline on the general SiN platform page | Layer-specific min/max widths, gaps, tips, notches, radii, density and tolerances |
| RF electrodes | RF materials/terminations are available in the TFLN flow | Approved metal stack, thickness, vias, clearances, pad openings, impedance and routing rules |
| GDS layer map | No project-specific map supplied to this repository | Official layer/datatype-purpose map and layer properties |
| DRC / LVS | LIGENTEC describes a full PDK with DRC rules | Licensed rule decks, supported LVS/connectivity method and run reports |

The full PDK is distributed under a Design Kit License Agreement (DKLA) signed by an authorized representative of a company or university. The PDK is described as including validated component libraries, DRC rule files, design documentation, and simulation models. No private PDK files or rules have been assumed or copied into this repository.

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

No geometry was silently altered to match the 200 nm headline number. A blind increase of the taper tip or a guessed metal/layer assignment could make the layout less correct, not more correct.

## Required next steps

1. Obtain written confirmation from LIGENTEC that the intended MPW-LN run supports this specific 1550 nm design on the 800 nm AN800 SiN base.
2. Obtain the applicable PDK, its version, the official layer map, cross-sections, transition and RF component cells, and the foundry DRC deck under the required DKLA.
3. Rebuild the five GDS deliverables using that layer map and validated PDK cells. Replace placeholder TFLN, electrode, coupler, taper and periphery shapes.
4. Run the internal geometry audit, foundry DRC, and the foundry-approved LVS/connectivity method where supported. Record the tool versions and reports.
5. Only mark the design fabrication-ready after foundry review/acceptance for the selected run.

## Sources

- [LIGENTEC MPW runs and run schedule](https://www.ligentec.com/offering/mpw/)
- [LIGENTEC technology platforms](https://www.ligentec.com/technology/)
- [LIGENTEC TFLN modulator technical specifications (PDF)](https://www.ligentec.com/wp-content/uploads/2025/09/TFLN-Modulator-Technical-Specifications.pdf)
- [How to obtain the LIGENTEC PDK](https://www.ligentec.com/faq/how-to-get-pdk/)
- [LIGENTEC TFLN technology overview](https://www.ligentec.com/faq/tfln-technology/)

Public-source review date: 2026-12-22.
