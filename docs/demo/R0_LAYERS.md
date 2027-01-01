# R0 geometry and material layers

![Cinematic cutaway of the eight-ring device region](crow_cinematic_poster.jpg)

## Scope and why the design fits

The eight-ring passive SiN300 CROW targets the 1550 nm TE reference. SiN
with silicon dioxide cladding supports confined near-infrared modes, and
the close neighboring rings intentionally allow evanescent exchange. The
actual coupling coefficient is not yet calibrated. The large nominal 80 µm
bend radius follows the public standard reference recommendation; it is not
itself a demonstrated bend-loss specification. Per-ring TiN thermal trimming
is slow/quasi-static, not a replacement for external fast electro-optic
modulation.

The geometry illustration omits the grating couplers and shows truncated buses. Use the pinned PDK and generated GDS for mask review.

## Traceable nominal layer contract

The machine-readable [nominal evidence report](crow_layer_evidence.json)
records both source YAML hashes and PDK revision. It distinguishes actual
physical materials from mask identifiers. The six illustrated material
components are silicon handle (thickness not specified), buried oxide (3 µm),
SiN core (300 nm), top oxide (2 µm), TiN (220 nm) and Al (220 nm). These are
nominal process references, not measurements. TiN and Al are patterned,
not full-area films; the vertical contact interfaces are not determined here.
The exploded visualization intentionally separates components and exaggerates
vertical dimensions. The geometry drawing exaggerates line widths; the
local gap diagram uses relative nominal strip/gap widths.

The report checks ring outer radius, pitch, total span, heater radial offset,
minimum nominal planar clearance, heater-neighbor arc gap, operating wavelength,
cladding, metal layer IDs and the absence of monolithic TFLN/RF. It stops
on inconsistent dimensional or release-state inputs. The report is not a
replacement for GDS DRC, electromagnetic simulation or a foundry sign-off.

The layer contract can be rebuilt before each presentation revision:
```bash
python tools/build_crow_layer_evidence.py --output /tmp/crow/assets/layers.json
python -m unittest discover -s tests -p test_crow_layer_evidence.py -v
blender -b -P tools/render_crow_cinematic_stills.py -- /tmp/crow/assets/layers.json /tmp/crow/assets
```

Use Blender 4.x for static views. Check the nominal input values before interpreting the illustrations.

## Qualification boundary

The 94.21% legacy conditional CZ scenario and 99%+ acceptance target refer
to the separate gate-research model. A passive eight-ring CROW is not a
demonstrated quantum gate. Full 3D coupling convergence, metal optical loss,
thermal validation, measured quantum process tomography, and foundry full DRC
remain outstanding. No new measured physical evidence is introduced.
