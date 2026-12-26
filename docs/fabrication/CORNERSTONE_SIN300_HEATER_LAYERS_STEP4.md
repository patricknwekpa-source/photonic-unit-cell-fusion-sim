# Step 4 — CORNERSTONE SiN300 heater reference, layers 39/0 and 41/0

**Scope:** pin, verify and export the official CORNERSTONE SiN300 standard `Heater` reference component for layers 39/0 (TiN filament) and 41/0 (Al contacts).

**Status:** reference component only. It is not integrated around the eight CROW rings. No electrical/thermal performance or foundry DRC is claimed.

## 1. Pinned upstream reference

- PDK repo: [cornerstone-uos/cornerstone-pdk](https://github.com/cornerstone-uos/cornerstone-pdk)
- Revision: `8ee990c9cfe779afababc51a16a87ba64b7daee1`
- GDS cell: `SiN300/components/Heater.gds`
- GDS Git blob SHA: `354dbeae9cbbf9a6c99065137fc5b3db0259448d`
- Component metadata: `SiN300/components/Heater.yaml`
- YAML Git blob SHA: `76480c5bef340d0ac64f11ab0aa88ff9bf86f6a7`
- Official cell name: `Heater`

Both files are fetched from the pinned upstream commit and checked against their Git blob SHA before packaging.

## 2. What the official component contains

The upstream reference cell has three polygons:

| Layer/datatype | Material / role | Polygon count |
|---|---|---:|
| 39/0 | TiN heater filament | 1 |
| 41/0 | Aluminium electrical contact pads | 2 |

Its observed bounding box is approximately:

- X: −24.55 to 224.55 µm
- Y: −0.45 to 180.45 µm

The YAML describes two electrical DC ports:

| Port | Centre (µm) | Orientation |
|---|---:|---:|
| e1 | (160, 180.45) | 90° |
| e2 | (40, 180.45) | 90° |

The official component metadata calls its cross-section `dc`. This package preserves the source component exactly; it does not redraw or resize the heater.

## 3. Layer rules and interpretation

MPW #14 specifies:

- Layer 39/0: minimum heater filament width 0.6 µm and minimum spacing 5 µm. The guidelines recommend a 2 µm filament width for robustness.
- Layer 41/0: minimum feature width 2 µm and minimum spacing 5 µm.
- The guideline recommends at least 2 µm overlap between heater filament and contacts.

These are not interchangeable. A public rule minimum is not the same as a recommended design target. This reference-cell audit confirms the upstream polygons, exact source version, bounding box, port metadata and grid. It does not substitute for running the MPW #14 DRC rules over a final integrated design.

## 4. Files generated

CI creates:

- `heater_reference_component_CANDIDATE.gds` — byte-for-byte copy of the pinned official standard reference.
- `layer_39_tin_heater_reference.gds` — isolated 39/0 geometry.
- `layer_41_al_contacts_reference.gds` — isolated 41/0 geometry.
- `heater_reference_manifest.json` — source file hashes, ports, bbox and open integration blockers.
- `heater_reference_audit.json` — structural and grid check.

The files are uploaded as the `sin300-layer39-41-heater-reference-candidate` GitHub Actions artifact.

## 5. Why this is not yet the CROW heater layout

The standard Heater cell is a discrete reference element with electrical ports. Its presence in the PDK does not prove that it is the right topology, placement or width for an independent ring heater in this eight-ring CROW.

Before placing eight heaters around the resonators, the design still needs:
- optical-to-heater spacing and cladding design;
- heater resistance and voltage/current/power budget;
- heater-to-ring phase-shift efficiency;
- tuning range and thermal time constant;
- adjacent-ring thermal crosstalk and thermal stability;
- electrical routing, contact overlap, isolation and probe/bond-pad geometry;
- foundry review and MPW #14 DRC.

The standard component is therefore retained as a process reference/test structure only. It is not copied onto the optical master GDS.

## 6. Commands

```sh
python tools/generate_sin300_heater_reference.py
python tools/audit_sin300_heater_reference.py
python -m unittest discover -s tests -p "test_sin300_heater_reference.py" -v
```

