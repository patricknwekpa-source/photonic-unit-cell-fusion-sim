# R1 — physical architecture and candidate mask audit

**Stage: research redesign candidate / NOT FABRICATION READY.** R0 remains the active baseline. This revision is not a claim that the final device, package, optical loss, thermal tuning or quantum gate works experimentally. The change is deliberately isolated from the R0 calibration inputs.

[66-second engineering film](../demo/sin300_r1_architecture.mp4) · [Configuration](../../config/sin300_r1_external_contact.yaml) · [Round-trip dimensions](r1_layer_geometry_report.json) · [Independent geometry screen](r1_klayout_geometry_screen.json).

## Why change the geometry?

The R0 concept places 300° TiN arcs and 20 × 20 µm Al contacts inside
the optical rings. The local public-PDK minimum-feature screen does not
establish an assembly or probe landing interface for those small internal
contacts. R1 preserves the entire optical mask geometry, including the
pinned standard input/output gratings, while relocating the heater arcs
and landing pads outside the rings. The 80 µm landing width matches the
DC cross-section in the pinned PDK; the square height and landing
positions are **candidate design choices**, not a foundry-approved
wirebond or probe interface.

Shortening the heater to a 90° arc and moving it outside the core projection
avoids metal crossings and gives two accessible pads per resonator. It also
changes the heating efficiency, temperature distribution, electrical resistance,
and optical metal-loss risks. No R0 electrothermal result may certify R1.
A shorter heater is not necessarily a better tuner.

## Physical materials, thickness and purpose

Pinned source: [CORNERSTONE SiN300 PDK, revision 8ee990c](https://github.com/cornerstone-uos/cornerstone-pdk/tree/8ee990c9cfe779afababc51a16a87ba64b7daee1/SiN300).
The generator byte-checks the pinned public process overview, cross-sections,
layer properties, pre-DRC macro, grating metadata and grating GDS before use.
These are source-controlled process reference values, **not measured sample
thicknesses**. The independent MPW #14 submission PDF was not available to
verify here; the release needs a foundry-approved current submission pack.

| Physical component | Nominal thickness | Purpose and constraint |
| --- | ---: | --- |
| Silicon handle | Not specified | Mechanical support; thickness and any process-specific backside treatment require confirmation. |
| Buried oxide (SiO₂) | 3.0 µm | Optical isolation from the handle. Tolerance not stated in pinned stack. |
| Patterned SiN | 300 ± 15 nm | 1550 nm TE optical waveguides, resonators and grating mask structure. The pinned strip recommendation is 1.2 µm width, 80 µm minimum nominal bend radius. |
| Top oxide (SiO₂) | 2.0 ± 0.2 µm | Cladding and nominal separation from patterned heaters. No R1 opening requested. Final interface stack requires foundry confirmation. |
| Patterned TiN | 220 ± 10 nm | Resistive quasi-static trimming; proposed arcs, no qualified safe drive. |
| Patterned Al | 220 ± 10 nm | DC routes and external contact lands. Al/TiN contact cross-section and packaging compatibility remain unqualified. |

No TFLN film, RF electrode layer, active photodetector, or fast modulator is
introduced into this process. The 204/0 pattern is an etch-mask polarity,
not an extra physical film.

## Physical mask files and mask meanings

All files below are regenerated for R1 and uploaded in the Verify workflow
artifact; the separate layer files are traceability extracts, not independently
approved fabrication masks. Do not submit them as a foundry mask pack.

| GDS layer | R1 file | Scope |
| --- | --- | --- |
| 203/0 | layer_203_r1.gds | Preserved protected SiN optical mask; 8 annuli and 2 bus/grating regions. |
| 204/0 | layer_204_r1.gds | Preserved standard dark-field grating masks; 60 boundary shapes. No invented grating period. |
| 39/0 | layer_39_r1.gds | Eight 90° exterior TiN heater arcs with terminals. |
| 41/0 | layer_41_r1.gds | Sixteen Al routes and landing pads. |
| 22/0 | layer_22_r1.gds | Intentionally empty; no top-oxide etch windows. |
| 99/0 | layer_99_r1.gds | Preserved informational cell-outline polygon, 11.47 × 15.45 mm. |
| 100/0 | layer_100_r1.gds | Intentionally empty pending etched-label convention review; not an informational label. |
| Composite | Cell0_INSTITUTION_PENDING_R1.gds | Research candidate; no mask-release authorization. |

PD information-only layers 140/1, 147/1, 150/1 are intentionally absent.

## Verified GDS layout values

The snapshot is from the actual optical master in [Verify run 52272867063](https://github.com/patricknwekpa-source/photonic-unit-cell-fusion-sim/actions/runs/52272867063)
(artifact 18041331290). R1 is generated from those actual serialized
polygons, not just a fresh illustration. GDS database unit is 1 nm.
The report records exact input and output SHA-256 hashes. Measurement here
means **numerical polygon inspection**, not metrology. Build timestamps
may change byte hashes; polygon invariants must pass every build.

| Property | Value |
| --- | ---: |
| Resonators | 8 × 80 µm centerline radius |
| Ring outer diameter | 161.2 µm |
| Ring and bus widths | 1.2 µm nominal (ring axis cuts 1.200–1.201 µm) |
| Adjacent ring / end-bus gap | 0.500 / 0.500 µm |
| Pitch / ring span | 161.7 / 1,293.1 µm |
| TiN centerline radius / arc | 83 µm / 90° |
| TiN apex width / terminal length | 2 / 12 µm nominal |
| TiN centerline length | 154.376 µm nominal |
| Al landings / dimensions | 16 / 80 × 80 µm |
| Al route / projected terminal overlap | 5 / 5 µm |
| Same-layer minimum TiN / Al spacing | 123.470 / 37.380 µm |
| Minimum TiN / Al to optical-mask projected clearance | 1.399 / 5.844 µm |
| Unintended TiN–Al overlap / metal–optical projection overlap | 0 / 0 |
| Active pattern extent (not die size) | 2,118.81 × 420 µm |

The serializer reopens the composite and each separate export. It checks
unchanged optical and floorplan polygon sets, exact mask membership,
electrical topology (8 TiN regions / 16 Al regions), conservative
projected clearance, assigned terminal overlap, pad square coverage,
Al route sections, and TiN apex width. The standard grating cell geometry
and its two instances are checked against the exact pinned source GDS.
An independent KLayout Python screen checks grid, width, spacing, and
connected-region counts, yielding zero markers for the local snapshot.
The actual public-PDK Ruby macro is a separate CI job for R1; a successful
run is required before treating it as public pre-DRC clean. Neither rule
screen certifies mask sign-off or optical/electrical function.

## Electrical and optical evidence boundaries

At 154.376 µm length, 2 µm width and 220 nm nominal thickness, R1 has
77.188 nominal squares. Ideal rectangular TiN-only resistance scenarios
from existing literature inputs are 280.7, 771.9 and 1,403.4 Ω.
These omit contact and routing losses, as-built film resistivity and TCR.
No selected operating voltage, current, heater temperature, tuning power
or thermal crosstalk is asserted. No optical insertion loss or coupling
rate is inferred from clearance or gap alone.

## Qualification gates for promotion

1. Run the pinned public pre-DRC macro on the actual R1 mask in CI; review
   every marker, then obtain the current MPW submission rules and foundry
   full DRC, mask conventions and review.
2. Produce metal-inclusive full-vector optical and converged finite 3-D
   coupler results, including both polarizations, process perturbations,
   losses and required mesh study. Use measured cutback / bend / grating
   reference data rather than inventing attenuation.
3. Solve the R1 three-dimensional electrothermal problem with the new
   heater and pad shape. Verify material constants and contact data,
   temperature and drive limits, per-ring tuning and off-diagonal crosstalk;
   use witness devices and compare the full thermal matrix against data.
4. Qualify probe or package geometry, pad openings/interface, bonding and
   electrical isolation with the foundry and packaging partner. Review
   contact cross-section and substrate thickness. Do not infer package
   compatibility from the DC cross-section width.
5. Require an independent quantum process definition, traceable model
   inputs, leakage, loss and uncertainty, and a validated process-level
   average gate-fidelity lower bound at or above the separate 99% target.
   The passive CROW is not a demonstrated CZ gate. An attractive film or
   zero DRC markers cannot justify a physical gate-fidelity figure.

All promotion/release flags remain closed, irrespective of geometry
results.

## Reproduction

From the repository root:

```sh
python -m pip install -r requirements-gds.txt -r requirements-r1-geometry.txt
bash tools/fetch_and_audit_sin300_pdk.sh
python tools/generate_sin300_layer203_candidate.py
python tools/audit_sin300_layer203_candidate.py
python tools/build_sin300_r1_external_contact.py
python tools/check_sin300_r1_sections.py gds/open_pdk_sin300_r1
python tools/audit_sin300_r1_klayout_geometry.py \
  --gds gds/open_pdk_sin300_r1/Cell0_INSTITUTION_PENDING_R1.gds \
  --report gds/open_pdk_sin300_r1/r1_layer_geometry_report.json \
  --output gds/open_pdk_sin300_r1/r1_klayout_geometry_screen.json
python -m unittest discover -s tests -p "test_sin300_r1_external_contact.py" -v
```

### Cross-section check for the film

[Eight independent radial cuts](r1_radial_sections.json) through the heater
apices each show 1.400 µm of lateral clearance and no intersecting Al. The
minimum over the complete TiN polygon is slightly smaller at 1.399 µm.
The two values use different sampling regions. The renderer checks the
eight cuts and the GDS hash before drawing the section.
