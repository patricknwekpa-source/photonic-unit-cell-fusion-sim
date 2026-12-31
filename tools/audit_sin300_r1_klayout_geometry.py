#!/usr/bin/env python3
"""Independent KLayout Python geometry screen; NOT the official public macro."""

from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
import klayout.db as k

# Public pinned rule thresholds in nm; unconditional 349-nm long-feature
# screens are deliberately stricter than the PDK conditional-length rules.
RULES = {
    203: [
        ("minimum_width", 249),
        ("conservative_long_width", 349),
        ("minimum_space", 249),
    ],
    204: [
        ("minimum_width", 249),
        ("minimum_space", 249),
        ("conservative_long_space", 349),
    ],
    39: [("minimum_width", 600), ("minimum_space", 5000)],
    41: [("minimum_width", 2000), ("minimum_space", 5000)],
    22: [("minimum_width", 20000), ("minimum_space", 20000)],
    100: [("minimum_width", 250), ("minimum_space", 250)],
}


def audit(path, expected_sha=None):
    blob = hashlib.sha256(path.read_bytes()).hexdigest()
    if expected_sha and blob != expected_sha:
        raise ValueError("GDS digest mismatch")
    layout = k.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    if layout.dbu != 0.001 or top is None or top.name != "Cell0_INSTITUTION_PENDING_R1":
        raise ValueError("Unexpected GDS unit or R1 top cell")
    result = {}
    for layer in (203, 204, 39, 41, 22, 99, 100):
        i = layout.find_layer(layer, 0)
        r = k.Region(top.begin_shapes_rec(i)).merged() if i is not None else k.Region()
        checks = {"grid_1nm": r.grid_check(1, 1).size()}
        for rule, nm in RULES.get(layer, []):
            fn = r.width_check if "width" in rule else r.space_check
            checks[f"{rule}_{nm}nm"] = fn(nm, False, k.Region.Euclidian, 1).size()
        result[f"{layer}/0"] = {"connected_regions": r.size(), "markers": checks}
    expected = {
        "203/0": 10,
        "204/0": 60,
        "39/0": 8,
        "41/0": 16,
        "22/0": 0,
        "99/0": 1,
        "100/0": 0,
    }
    if any(result[x]["connected_regions"] != n for x, n in expected.items()):
        raise ValueError(
            "Unexpected disconnected regions, shorted metal, or omitted masks"
        )
    n = sum(sum(v["markers"].values()) for v in result.values())
    return {
        "status": (
            "INDEPENDENT_KLAYOUT_GEOMETRY_SCREEN_ZERO_MARKERS"
            if n == 0
            else "GEOMETRY_SCREEN_MARKERS_PRESENT"
        ),
        "gds_sha256": blob,
        "top_cell": top.name,
        "dbu_um": layout.dbu,
        "layers": result,
        "marker_count": n,
        "official_public_macro_run": False,
        "foundry_full_drc": False,
        "fabrication_ready": False,
        "interpretation": "Independent KLayout Python checks based on pinned thresholds; conservative 349 nm screens replace conditional length checks; NOT an execution of the foundry public macro or foundry DRC. Full macro is a separate CI job.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--gds", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    expected = json.loads(a.report.read_text())["master"]["sha256"]
    r = audit(a.gds, expected)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(r, indent=2) + "\n")
    print(r["status"])
    return int(r["marker_count"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
