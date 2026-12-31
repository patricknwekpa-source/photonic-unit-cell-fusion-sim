"""Read radial sections through each heater apex using integer-nm KLayout polygons."""

import hashlib, json, sys
from pathlib import Path
import klayout.db as db


def check(folder):
    report = json.loads((folder / "r1_layer_geometry_report.json").read_text())
    master = folder / report["master"]["file"]
    digest = hashlib.sha256(master.read_bytes()).hexdigest()
    if digest != report["master"]["sha256"]:
        raise ValueError("Mixed GDS and report")
    layout = db.Layout()
    layout.read(str(master))
    if layout.dbu != 0.001:
        raise ValueError("Expected 1 nm grid")
    top = layout.top_cell()

    def region(layer):
        return db.Region(top.begin_shapes_rec(layout.layer(layer, 0))).merged()

    core, tin, al = map(region, (203, 39, 41))
    rows = []
    for i, item in enumerate(report["measured_gds_optical_geometry"]["per_ring"]):
        x, y = [round(v * 1000) for v in item["center_um"]]
        sign = 1 if i % 2 else -1
        box = db.Region(db.Box(x - 1, y, x + 1, y + sign * 100000))

        def cut(mask):
            parts = list((mask & box).merged().each())
            if len(parts) != 1:
                raise ValueError("Expected one radial crossing")
            b = parts[0].bbox()
            return sorted([sign * (b.bottom - y), sign * (b.top - y)])

        si = cut(core)
        ti = cut(tin)
        if not (box & al).is_empty():
            raise ValueError("Al at heater apex")
        if any(abs(a - b) > 2 for a, b in zip(si + ti, [79400, 80600, 82000, 84000])):
            raise ValueError("Unexpected radial edges")
        rows.append(
            dict(
                ring=i + 1,
                side="top" if sign == 1 else "bottom",
                core_nm=si,
                heater_nm=ti,
                clearance_nm=ti[0] - si[1],
            )
        )
    return dict(
        gds_sha256=digest,
        method="2 nm wide radial cut from each ring center outward. Distances in nm. No Al intersects these cuts.",
        sections=rows,
    )


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    result = check(folder)
    (folder / "r1_radial_sections.json").write_text(json.dumps(result, indent=2) + "\n")
    print([r["clearance_nm"] for r in result["sections"]])
