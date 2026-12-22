# GDS Layout Notes

This directory contains a **clean, self-consistent pre-PDK exploratory layout**
for architectural review. It is **not** foundry DRC/LVS signed, fabrication
ready, or a substitute for a real Si3N4 + TFLN bonding PDK.

The current preferred manufacturing target is documented in
[docs/fabrication/LIGENTEC_MPW_LN_TARGET.md](../docs/fabrication/LIGENTEC_MPW_LN_TARGET.md).
The target is LIGENTEC MPW-LN on the 800 nm SiN (AN800) platform, pending
written confirmation of the run-specific stack and receipt of the licensed PDK.
The current GDS is not mapped to LIGENTEC layers.

## Layer map

| Layer/datatype | Role |
|---|---|
| 1/0 | SiO2 buffer, die-edge and dicing/seal placeholders |
| 2/0 | Si3N4 buses, legacy CROW, loss-spiral placeholder, fusion coupon |
| 3/0 | Continuous bonded-TFLN-film placeholder over the CROW |
| 4/0 | Local per-ring RF/electrode placeholders and probe pads |
| 10/0 | Text labels |

**These are repository-local logical layers, not LIGENTEC layer numbers.**
They must be remapped using the licensed PDK layer-purpose table before any
foundry submission.

## Shared parameters

The layout uses `config/baseline_params.yaml` for the 500 x 250 um footprint
and 6-ring 21.3 um-pitch CROW. The ring waveguide outer radius is 10.4 um,
giving a 0.5 um ring-to-ring edge gap and 0.5 um bus-to-ring edge gap.
Each ring has a local electrode pair outside the optical and TFLN regions.
The current layout uses a 1.5 um configured clearance parameter; no electrode
polygon intersects layer 2 or layer 3. Local probe pads are used because full
die-edge GSG routing would require a PDK and could not be routed without
crossing optics in this coupon.

The TFLN is represented as one continuous film polygon covering the complete
CROW region plus 2 um margin. Ridge definition and bonding alignment remain
pending a real Si3N4 + TFLN PDK.

The buses use 0.15 um tips at x=0 and x=500, 50 um inverse tapers, and straight
0.8 um sections. The 0.15 um tip is below LIGENTEC's publicly advertised
0.20 um general SiN minimum-feature headline and is therefore a high-priority
potential DRC issue. The public headline is not a replacement for the
layer-specific PDK rule; the final taper must use a foundry-approved component
or pass the actual rule deck. Do not treat the current tip as qualified.

The loss spiral is compacted to a bounded, non-self-crossing lower-left
placeholder. The post-pivot `TYPE1_FUSION_COUPON` is an all-optical 4-port
balanced-coupler layout with a 0.50 um edge-to-edge coupler gap and 20 um
parallel coupling length; no phase-shifter electrode is included.
The 20 um length is a placeholder; the real coupling length for a 50:50 split
must come from a supermode FDTD or SAX calculation using the selected
foundry cross-section.

## Generate and audit

```powershell
python tools/generate_gds_layout.py
python tools/gds_audit.py
python tools/fabrication_readiness.py
```

Install the GDS audit dependencies with:

```sh
python -m pip install -r requirements-gds.txt
```

The geometry audit reports internal geometric consistency only. It checks
unit/precision, polygon validity and duplicates, layer whitelist, die bounds,
6-ring 2/0 annuli and centres, ring-ring and bus-ring clearances,
continuous-TFLN containment, electrode/optical separation, per-layer
consistency, taper tips, labels, fusion clearance, and bounded loss-spiral
geometry. A geometry-audit PASS is **not** a foundry DRC pass.

The fabrication-readiness script writes
`results/fabrication_readiness.json`. It intentionally remains BLOCKED until
the licensed foundry PDK evidence, foundry DRC, supported LVS/connectivity
result, and foundry review are recorded. The CI step is informational while
the project is exploratory; it does not silently waive missing qualification.

## Remaining PDK items

Etch/cladding layers, TFLN overlay boundary and transition cells, metal/via
details, bond alignment, pad openings, foundry DRC rules, seal-ring rules,
density fill, layer-purpose names, die-edge rules, and calibrated
edge/grating couplers are all pending the selected LIGENTEC PDK. The inverse
taper, loss-spiral, label, dicing, seal, electrode, and fusion-coupon features
in this package remain placeholders.
