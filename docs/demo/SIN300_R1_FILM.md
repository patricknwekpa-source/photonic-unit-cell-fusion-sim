# R1 physical-architecture film

[Watch the 66-second narrated engineering film](sin300_r1_architecture.mp4) · [Captions / narration](sin300_r1_caption.srt) · [Architecture and engineering evidence](../architecture/SIN300_R1_EXTERNAL_CONTACT.md).

![Audited GDS-derived visual](sin300_r1_poster.jpg)

## Evidence and representation

The in-plane layout illustration is created from the exact serialized R1 GDS
master whose SHA-256 appears in the geometry report. The exporter merges
polygons, checks triangulated area, and preserves holes. The PDK grating
polygons are included without reconstruction. The 203 and 204 masks are
shown separately: 204 is an etch mask, not another film. This film uses
geometry and process data, not photon trajectories, electromagnetic field
maps, measured chip photography, or an as-built cross-section. The CGI
shows an illustrative cutaway, with vertical thickness exaggerated and
oxide omitted in the mask-view to reveal protected geometry. The schematic
stack lists the nominal film thickness and tolerance rather than inferring
unknown interfaces or handle thickness. All layer dimensions in the film
are tied to the pinned process or the candidate geometry report.

The narration was generated as three clean sections, level-matched and
assembled. The closed captions contain the intended script; they are not
a speech-to-text verification.

## Narration
- 0–11s: Revision one of the Photonic Unit Cell introduces a new contact architecture. The optical masks retain the pinned foundry grating couplers.
- 11–22s: Eight silicon nitride resonators have eighty micrometer radii, one point two micrometer waveguides, and half micrometer coupling gaps.
- 22–33s: The process specifies three micrometers of buried oxide, three hundred nanometers of silicon nitride, and two micrometers of top oxide.
- 33–44s: Titanium nitride and aluminum are patterned films, each two hundred twenty nanometers thick. New ninety degree heater arcs sit outside the resonators.
- 44–55s: Sixteen eighty micrometer landing pads connect through five micrometer aluminum routes. The layout audit finds no projected metal crossing the optical paths.
- 55–66s: Independent geometry checks found zero markers in the local screen. Thermal qualification, foundry approval, and the ninety-nine percent quantum gate target remain open.

## Rebuilding the graphics

After running the R1 generator and audit, install the repository's GDS
dependencies, requirements-r1-geometry.txt, Pillow, and Blender 4.x; use
the following commands from the repository root. Use your own approved
narration recording at 66 seconds to reconstruct the final film; generated
voice continuation files are not part of this repository.

```sh
python tools/export_sin300_r1_visual_geometry.py \
  gds/open_pdk_sin300_r1/Cell0_INSTITUTION_PENDING_R1.gds \
  gds/open_pdk_sin300_r1/r1_layer_geometry_report.json /tmp/r1-visual/geometry.json
blender -b -P tools/render_sin300_r1_blender.py -- \
  /tmp/r1-visual/geometry.json /tmp/r1-visual
python tools/render_sin300_r1_video.py \
  /tmp/r1-visual/geometry.json \
  gds/open_pdk_sin300_r1/r1_layer_geometry_report.json \
  /tmp/r1-visual /tmp/r1-scenes
# Optional: add --narration /path/to/66s.wav --mp4 /tmp/r1.mp4
```

The renderer checks the visual export and geometry report have identical
mask digests. The film is supplementary to (not a replacement for) the
GDS, independent rule screen, and foundry engineering review.
