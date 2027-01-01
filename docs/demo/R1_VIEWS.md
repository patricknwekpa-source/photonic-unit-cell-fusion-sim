# R1 geometry views

[Architecture and engineering evidence](../architecture/SIN300_R1_EXTERNAL_CONTACT.md)

![Audited GDS-derived visual](sin300_r1_poster.jpg)

The exporter merges polygons, checks triangulated area and preserves holes from the serialized R1 GDS. Mask 204 is an etch mask. Vertical thickness is exaggerated and the mask view omits oxide for visibility. These are nominal drawings.

## Rebuild the static views

After the R1 geometry audit, use the GDS dependencies, requirements-r1-geometry.txt, Pillow and Blender 4.x.

```sh
python tools/export_sin300_r1_visual_geometry.py \
  gds/open_pdk_sin300_r1/Cell0_INSTITUTION_PENDING_R1.gds \
  gds/open_pdk_sin300_r1/r1_layer_geometry_report.json /tmp/r1-visual/geometry.json
blender -b -P tools/render_sin300_r1_blender.py -- \
  /tmp/r1-visual/geometry.json /tmp/r1-visual
python tools/render_sin300_r1_views.py \
  /tmp/r1-visual/geometry.json \
  gds/open_pdk_sin300_r1/r1_layer_geometry_report.json \
  /tmp/r1-visual /tmp/r1-scenes
```

The renderer checks the visual export and geometry report against the mask digest and eight radial clearances. The illustrations do not replace foundry review.
