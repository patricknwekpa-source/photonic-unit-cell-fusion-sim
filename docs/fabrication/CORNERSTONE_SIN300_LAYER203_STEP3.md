# Step 3 — CORNERSTONE SiN300 optical candidate GDS (layers 203/0 and 204/0)

**Scope:** generate an eight-ring passive SiN CROW candidate and use the official MPW #14 1550 nm grating-coupler GDS cell for optical I/O. The original five legacy GDS outputs are not overwritten.

**Status:** candidate geometry and structural audit only. Coupler gaps are not optically calibrated. This is not KLayout DRC, CORNERSTONE pre-DRC, full foundry DRC, or fabrication sign-off.

## 1. Files generated

The CI generator creates:

- `Cell0_INSTITUTION_PENDING_CANDIDATE.gds` — integrated optical candidate master, with layers 203/0, 204/0, 99/0 and a layer-100 candidate label.
- `layer_203_sin_waveguides_candidate.gds` — layer 203/0 optical core shapes.
- `layer_204_grating_features_candidate.gds` — layer 204/0 grating etch features.
- `sin300_optical_candidate_manifest.json` — source PDK pin, GDS hashes, geometry, polygon counts, and unresolved release blockers.
- `sin300_optical_candidate_audit.json` — structural audit result.

The GDS is generated in GitHub Actions and uploaded as the artifact **sin300-layer203-204-optical-candidate**.

## 2. Use of official standard grating coupler

The generator fetches the standard component from the pinned upstream PDK revision:

- Repository: [CORNERSTONE SiN300 PDK](https://github.com/cornerstone-uos/cornerstone-pdk)
- Commit: `8ee990c9cfe779afababc51a16a87ba64b7daee1`
- Component: `SiN300/components/SiN300_1550nm_TE_strip_GC.gds`
- Expected Git blob SHA: `0be67914a4907d61f5765d9fce91ec383782cd35`

The generator verifies this Git blob SHA before importing the cell. It also verifies that the cell contains one 203/0 polygon and thirty 204/0 grating-feature polygons. A changed upstream component causes generation to fail rather than silently substitute geometry.

Two instances are placed: one input and one rotated output. They are connected to the end-ring bus waveguides at the official optical port origin.

## 3. Candidate CROW geometry

- Eight ring references, matching the current eight-ring SAX baseline.
- 80 µm ring centreline radius (standard bend-component guidance; not a ring-specific DRC rule).
- 1.2 µm SiN strip width from the 1550 nm PDK cross-section.
- 80.6 µm ring outer radius.
- 161.7 µm ring centre pitch and 0.5 µm ring-ring edge gap.
- 0.5 µm bus-to-end-ring edge gap.
- End buses terminate after their respective end resonators rather than running alongside all rings.

The 0.5 µm gaps are deliberate close-coupling regions. The MPW guide's 10 µm spacing recommendation applies to unrelated waveguides; these intentionally coupled gaps require dedicated optical simulation and foundry review. The geometry alone does not establish the coupling coefficient, extinction, loss, bandwidth or CROW group delay.

## 4. Grid and floorplan

The master uses the published MPW #14 user design area of 11.47 × 15.45 mm and a 1 nm database/manufacturing grid. The top-cell name contains `INSTITUTION_PENDING` deliberately; an authorised institutional name must replace it before foundry submission. CORNERSTONE provides its own alignment marks outside the user area.

## 5. What this step does not generate

- Layer 39/0 TiN heaters: not yet routed or thermally modelled.
- Layer 41/0 aluminium heater contacts: no pad/contact topology yet.
- Layer 22/0 cladding openings: no component-specific opening plan yet.

These layers are separate engineering steps. The heater design requires resistance, power, tuning-range, and thermal-crosstalk analysis. The 20 µm cladding-opening rule and undercut warnings must be considered before adding any openings.

## 6. Reproducible commands

```sh
python tools/generate_sin300_layer203_candidate.py
python tools/audit_sin300_layer203_candidate.py
python -m unittest discover -s tests -p "test_sin300_optical_candidate.py" -v
```

The GitHub Actions workflow runs these steps and uploads the generated files as a candidate artifact.

## 7. Release gates

- [ ] Calibrate ring-ring and bus-ring coupling for the pinned 300 nm SiN cross-section.
- [ ] Verify CROW transmission, group delay, loss, and process-corner sensitivity.
- [ ] Review intentional sub-10 µm CROW couplers with CORNERSTONE.
- [ ] Finish and validate eight independent TiN heater structures and Al contacts.
- [ ] Model thermal crosstalk, resistance, power, and safe operating conditions.
- [ ] Design cladding openings only where required.
- [ ] Replace placeholder top-cell name with the participating institution's actual name.
- [ ] Run KLayout pre-DRC and obtain CORNERSTONE pre-submission review/full DRC.
- [ ] Record foundry approval before any fabrication-ready claim.

