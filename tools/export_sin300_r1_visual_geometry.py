#!/usr/bin/env python3
"""Export exact merged GDS mask polygons for the R1 engineering visualization.
No new layout data is invented. 204 remains a mask overlay, not a physical film.
"""

import argparse, hashlib, json
from pathlib import Path
import gdstk
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("gds", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    report = json.loads(a.report.read_text())
    sha = hashlib.sha256(a.gds.read_bytes()).hexdigest()
    if sha != report["master"]["sha256"]:
        raise ValueError("Visual GDS does not match audited mask")
    (top,) = gdstk.read_gds(a.gds).top_level()
    bounds = report["geometry"]["device_pattern_bbox_um"]
    origin = [(bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2]

    def xy(q):
        return [round(q[0] - origin[0], 6), round(q[1] - origin[1], 6)]

    out = {}
    for layer in (203, 204, 39, 41):
        shapes = []
        for v in top.get_polygons(layer=layer, datatype=0):
            s = Polygon(v.points)
            shapes.append(s if s.is_valid else s.buffer(0))
        merged = unary_union(shapes)
        parts = list(merged.geoms) if merged.geom_type == "MultiPolygon" else [merged]
        model = []
        for shape in parts:
            shape = orient(shape, sign=1)
            tris = list(constrained_delaunay_triangles(shape).geoms)
            if abs(sum(t.area for t in tris) - shape.area) > 1e-5:
                raise ValueError("Triangulation lost mask area")
            model.append(
                {
                    "boundaries": [
                        [xy(q) for q in b.coords[:-1]]
                        for b in [shape.exterior, *shape.interiors]
                    ],
                    "triangles": [
                        [xy(q) for q in t.exterior.coords[:-1]] for t in tris
                    ],
                    "area_um2": shape.area,
                }
            )
        out[str(layer)] = model
    result = {
        "mask_sha256": sha,
        "origin_um": origin,
        "extent_um": report["geometry"]["device_pattern_extent_um"],
        "masks": out,
    }
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
