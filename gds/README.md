# GDS Layout Notes

This directory contains a **clean, self-consistent pre-PDK exploratory layout**
for architectural review. It is **not** foundry DRC/LVS signed, fabrication
ready, or a substitute for a real Si3N4 + TFLN bonding PDK.

## Layer map

| Layer/datatype | Role |
|---|---|
| 1/0 | SiO2 buffer, die-edge and dicing/seal placeholders |
| 2/0 | Si3N4 buses, legacy CROW, loss-spiral placeholder, fusion coupon |
| 3/0 | Illustrative 16 x 16 um TFLN windows |
| 4/0 | RF/electrode placeholders |
| 10/0 | Text labels |

## Shared parameters

The layout uses `config/baseline_params.yaml` for the 500 x 250 um footprint
and 6-ring 21.3 um-pitch CROW. The ring waveguide outer radius is 10.4 um,
giving a 0.5 um ring-to-ring edge gap and 0.5 um bus-to-ring edge gap.
The electrode pair has a configurable 1.5 um gap to the centered TFLN/ring
waveguide in the current exploratory geometry.

Generate with:

```powershell
python tools/generate_gds_layout.py
python tools/gds_audit.py
```

The audit currently reports zero invalid polygons and zero duplicate polygons,
with ring-ring 0.50 um, bus-ring 0.50 um, and electrode-TFLN waveguide
1.50 um clearances.

## Remaining PDK items

Etch/cladding layers, TFLN ridge and metal-via details, bond alignment,
pad openings, foundry DRC rules, seal-ring rules, density fill, layer-purpose
names, and calibrated edge couplers/grating couplers are all pending a real
Si3N4 + TFLN bonding PDK. The inverse-taper, loss-spiral, label, dicing, seal,
electrode, and fusion-coupon features in this package are placeholders.
