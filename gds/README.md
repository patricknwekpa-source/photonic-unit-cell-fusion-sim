# GDS Layout Notes

This directory contains a **clean, self-consistent pre-PDK exploratory layout**
for architectural review. It is **not** foundry DRC/LVS signed, fabrication
ready, or a substitute for a real photonic process design kit.

## Current process-selection work

The project is evaluating the no-NDA open-photonics path based on the
[CORNERSTONE SiN300 PDK](../docs/fabrication/CORNERSTONE_SIN300_OPEN_PDK_STEP1.md).
The upstream PDK is pinned to a specific public commit. Its layer map is not
the same as the legacy logical layers currently present in these GDS files.

The initial compatibility screen is:

```sh
python tools/open_pdk_compatibility_audit.py
```

It is expected to report BLOCKED until the layout is redesigned. It is not a
foundry DRC and does not modify any GDS.

## Legacy logical layer map

| Layer/datatype | Legacy repository role |
|---|---|
| 1/0 | SiO2 buffer, die-edge and dicing/seal placeholders |
| 2/0 | Si3N4 buses, legacy CROW, loss-spiral placeholder, fusion coupon |
| 3/0 | Continuous bonded-TFLN-film placeholder over the CROW |
| 4/0 | Local per-ring RF/electrode placeholders and probe pads |
| 10/0 | Text labels |

These are not CORNERSTONE SiN300 process layer numbers. In particular, layer
3/0 TFLN and layer 4/0 RF electrodes have no equivalents in the standard
CORNERSTONE SiN300 offering. The new layer map is documented separately.
