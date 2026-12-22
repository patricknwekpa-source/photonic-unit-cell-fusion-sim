#!/usr/bin/env python3
"""Audit the CORNERSTONE SiN300 standard-heater reference coupon candidate.

Checks the pinned upstream source, layer exports, 1 nm grid, contact overlap,
heater/contact clearances, eight-coupon placement, and the combined master.
It is not a KLayout DRC or foundry sign-off.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import gdstk
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"
MANIFEST_PATH = OUT_DIR / "sin300_heater_test_coupon_manifest.json"
MASTER_NAME = "Cell0_INSTITUTION_PENDING_HEATER_TEST_CANDIDATE"
ARRAY_NAME = "CORNERSTONE_SIN300_HEATER_REFERENCE_ARRAY"
HEATER_NAME = "CORNERSTONE_SIN300_HEATER_REFERENCE"
GRID_UM = 0.001
MIN_HEATER_GAP_UM = 5.0


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def layer_polygons(cell: gdstk.Cell) -> dict[tuple[int, int], list[gdstk.Polygon]]:
    result: dict[tuple[int, int], list[gdstk.Polygon]] = {}
    for polygon in cell.get_polygons():
        result.setdefault((polygon.layer, polygon.datatype), []).append(polygon)
    return result


def require_grid(polygons: list[gdstk.Polygon]) -> None:
    for polygon in polygons:
        for x, y in polygon.points:
            for value in (float(x), float(y)):
                scaled = value / GRID_UM
                if abs(scaled - round(scaled)) > 1e-6:
                    raise AssertionError(
                        f"Coordinate {value:.9f} um is off the {GRID_UM * 1000:.1f} nm grid."
                    )


def audit() -> dict[str, Any]:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    master_path = OUT_DIR / Path(manifest["master_file"]).name
    l39_path = OUT_DIR / Path(manifest["layer_39_export"]).name
    l41_path = OUT_DIR / Path(manifest["layer_41_export"]).name
    for path in (master_path, l39_path, l41_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    library = gdstk.read_gds(master_path)
    tops = library.top_level()
    if len(tops) != 1 or tops[0].name != MASTER_NAME:
        raise AssertionError(f"Expected one top cell named {MASTER_NAME}; got {[c.name for c in tops]}.")
    top = tops[0]
    specs = layer_polygons(top)

    expected = {(203, 0), (204, 0), (99, 0), (39, 0), (41, 0)}
    unexpected = set(specs) - expected
    if unexpected:
        raise AssertionError(f"Unexpected process layers: {sorted(unexpected)}")
    for layer in expected:
        if layer not in specs or not specs[layer]:
            raise AssertionError(f"Required candidate layer {layer[0]}/{layer[1]} is empty.")

    if len(specs[(99, 0)]) != 1:
        raise AssertionError("Combined master must preserve exactly one MPW user-cell frame.")
    all_polys = [poly for values in specs.values() for poly in values]
    require_grid(all_polys)

    heater_cell = next((cell for cell in library.cells if cell.name == HEATER_NAME), None)
    if heater_cell is None:
        raise AssertionError("Imported official CORNERSTONE Heater reference cell is missing.")
    source_counts: dict[str, int] = {}
    for poly in heater_cell.polygons:
        key = f"{poly.layer}/{poly.datatype}"
        source_counts[key] = source_counts.get(key, 0) + 1
    if source_counts != {"39/0": 1, "41/0": 2}:
        raise AssertionError(f"Unexpected imported heater cell layers: {source_counts}.")
    if heater_cell.paths or heater_cell.references:
        raise AssertionError("Imported reference Heater cell is not a polygon-only GDS cell.")

    array_cell = next((cell for cell in library.cells if cell.name == ARRAY_NAME), None)
    if array_cell is None or len(array_cell.references) != 8:
        actual = -1 if array_cell is None else len(array_cell.references)
        raise AssertionError(f"Expected eight heater-reference instances; got {actual}.")

    if len(specs[(39, 0)]) != 8 or len(specs[(41, 0)]) != 16:
        raise AssertionError(
            "Expected 8 TiN heater polygons and 16 Al contact polygons after hierarchy expansion; "
            f"got {len(specs[(39, 0)])} and {len(specs[(41, 0)])}."
        )

    # The two 41/0 contacts in each standard reference cell must overlap a
    # 39/0 filament polygon. This is a geometric connectivity check only.
    filaments = [Polygon(poly.points) for poly in specs[(39, 0)]]
    pads = [Polygon(poly.points) for poly in specs[(41, 0)]]
    contact_intersections = 0
    for pad in pads:
        overlaps = [pad.intersection(filament).area for filament in filaments]
        if max(overlaps, default=0.0) <= 0.0:
            raise AssertionError("A 41/0 contact pad does not overlap any 39/0 heater filament.")
        contact_intersections += 1

    # Same-layer spacing between separate heater and contact shapes must
    # exceed the 5 um spacing rule. This also checks adjacent coupon instances.
    def minimum_pairwise_gap(polygons: list[gdstk.Polygon]) -> float:
        shapes = [Polygon(poly.points) for poly in polygons]
        distances = [
            shapes[i].distance(shapes[j])
            for i in range(len(shapes))
            for j in range(i + 1, len(shapes))
        ]
        return min(distances) if distances else float("inf")

    min_l39_gap = minimum_pairwise_gap(specs[(39, 0)])
    min_l41_gap = minimum_pairwise_gap(specs[(41, 0)])
    if min_l39_gap < MIN_HEATER_GAP_UM - 1e-6:
        raise AssertionError(f"39/0 heater-to-heater gap below 5 um: {min_l39_gap:.3f} um.")
    if min_l41_gap < MIN_HEATER_GAP_UM - 1e-6:
        raise AssertionError(f"41/0 contact-to-contact gap below 5 um: {min_l41_gap:.3f} um.")

    label_text = [label.text for label in array_cell.labels]
    expected_labels = {f"HTR_REF_{i:02d}" for i in range(1, 9)}
    if not expected_labels.issubset(set(label_text)):
        raise AssertionError(f"Heater reference labels missing: {expected_labels - set(label_text)}.")

    export_counts: dict[str, int] = {}
    for path, layer in ((l39_path, (39, 0)), (l41_path, (41, 0))):
        export_lib = gdstk.read_gds(path)
        export_tops = export_lib.top_level()
        if len(export_tops) != 1:
            raise AssertionError(f"{path.name}: expected exactly one top cell.")
        export_specs = layer_polygons(export_tops[0])
        if set(export_specs) != {layer}:
            raise AssertionError(f"{path.name}: expected only {layer}, got {sorted(export_specs)}.")
        require_grid([poly for values in export_specs.values() for poly in values])
        export_counts[f"{layer[0]}/{layer[1]}"] = len(export_specs[layer])

    checksums = {
        "master": sha256(master_path),
        "layer_39": sha256(l39_path),
        "layer_41": sha256(l41_path),
    }
    if checksums != manifest["sha256"]:
        raise AssertionError("Heater coupon manifest SHA256 checksums do not match the generated GDS.")
    if manifest.get("fabrication_ready") is not False:
        raise AssertionError("Heater reference coupon must explicitly remain not fabrication-ready.")
    if manifest.get("status") != "HEATER_REFERENCE_COUPON_ONLY_NOT_RING_HEATER_OR_FABRICATION_APPROVED":
        raise AssertionError("Heater reference coupon candidate status is missing or inconsistent.")

    return {
        "status": "HEATER_REFERENCE_COUPON_STRUCTURE_PASS",
        "fabrication_ready": False,
        "top_cell": MASTER_NAME,
        "heater_reference_instances": len(array_cell.references),
        "layers": {
            "39/0": len(specs[(39, 0)]),
            "41/0": len(specs[(41, 0)]),
        },
        "contact_pad_overlap_count": contact_intersections,
        "minimum_39_layer_spacing_um": min_l39_gap,
        "minimum_41_layer_spacing_um": min_l41_gap,
        "grid_nm": 1,
        "sha256": checksums,
        "interpretation": (
            "Official heater reference geometry was imported, repeated, and structurally audited. "
            "This does not validate per-ring heater placement, resistance, electrical power, "
            "thermal tuning, thermal crosstalk, KLayout pre-DRC, foundry DRC, or fabrication approval."
        ),
    }


def main() -> int:
    report = audit()
    output = OUT_DIR / "sin300_heater_test_coupon_audit.json"
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
