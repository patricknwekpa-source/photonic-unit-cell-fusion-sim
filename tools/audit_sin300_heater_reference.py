#!/usr/bin/env python3
"""Audit the pinned CORNERSTONE SiN300 Heater reference package."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import gdstk

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "gds" / "open_pdk_sin300" / "heater_reference"
MANIFEST = OUT_DIR / "heater_reference_manifest.json"
GRID_UM = 0.001
EXPECTED_BBOX = [-24.55, -0.45, 224.55, 180.45]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def layer_counts(cell: gdstk.Cell) -> dict[str, int]:
    counts: dict[str, int] = {}
    for polygon in cell.polygons:
        key = f"{polygon.layer}/{polygon.datatype}"
        counts[key] = counts.get(key, 0) + 1
    return counts


def bbox_of(polygons: list[gdstk.Polygon]) -> list[float]:
    points = [point for polygon in polygons for point in polygon.points]
    xs = [float(point[0]) for point in points]
    ys = [float(point[1]) for point in points]
    return [min(xs), min(ys), max(xs), max(ys)]


def check_grid(polygons: list[gdstk.Polygon]) -> None:
    for polygon in polygons:
        for x, y in polygon.points:
            for value in (float(x), float(y)):
                if abs(value / GRID_UM - round(value / GRID_UM)) > 1e-6:
                    raise AssertionError(f"Off-grid heater coordinate: {value} um.")


def audit() -> dict[str, Any]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    component = OUT_DIR / Path(manifest["outputs"]["component_reference"]).name
    layer39 = OUT_DIR / Path(manifest["outputs"]["layer_39_reference"]).name
    layer41 = OUT_DIR / Path(manifest["outputs"]["layer_41_reference"]).name
    for path in (component, layer39, layer41):
        if not path.is_file():
            raise FileNotFoundError(path)

    library = gdstk.read_gds(component)
    tops = library.top_level()
    if len(tops) != 1 or tops[0].name != "Heater":
        raise AssertionError(
            f"Unexpected Heater component top cells: {[cell.name for cell in tops]}."
        )
    cell = tops[0]
    counts = layer_counts(cell)
    if counts != {"41/0": 2, "39/0": 1}:
        raise AssertionError(f"Unexpected heater component layer content: {counts}.")
    bbox = bbox_of(cell.polygons)
    if any(abs(actual - expected) > 1e-6 for actual, expected in zip(bbox, EXPECTED_BBOX, strict=True)):
        raise AssertionError(f"Heater component bbox mismatch: {bbox} != {EXPECTED_BBOX}.")
    check_grid(cell.polygons)

    for path, expected_spec, expected_count in (
        (layer39, (39, 0), 1),
        (layer41, (41, 0), 2),
    ):
        exported = gdstk.read_gds(path)
        export_tops = exported.top_level()
        if len(export_tops) != 1:
            raise AssertionError(f"{path.name}: expected one top cell.")
        export_cell = export_tops[0]
        actual = layer_counts(export_cell)
        expected = {f"{expected_spec[0]}/{expected_spec[1]}": expected_count}
        if actual != expected:
            raise AssertionError(f"{path.name}: unexpected layers/counts {actual}.")
        check_grid(export_cell.polygons)

    actual_hashes = {
        "component_reference": sha256(component),
        "layer_39": sha256(layer39),
        "layer_41": sha256(layer41),
    }
    if actual_hashes != manifest["sha256"]:
        raise AssertionError("Heater reference manifest SHA-256 does not match GDS outputs.")
    if manifest.get("fabrication_ready") is not False:
        raise AssertionError("Reference package must remain fabrication_ready=false.")
    if manifest.get("integration_status") != "NOT_INTEGRATED_WITH_THE_EIGHT_CROW_RINGS":
        raise AssertionError("Heater reference was incorrectly marked as integrated.")

    return {
        "status": "HEATER_REFERENCE_STRUCTURE_PASS",
        "fabrication_ready": False,
        "component": "Heater",
        "layers": counts,
        "component_bbox_um": bbox,
        "ports": manifest["ports"],
        "grid_nm": 1,
        "sha256": actual_hashes,
        "interpretation": (
            "This verifies only the official reference geometry and its exports. "
            "It does not validate a CROW heater placement, thermal performance, electrical "
            "design, KLayout DRC, or foundry approval."
        ),
    }


def main() -> int:
    report = audit()
    (OUT_DIR / "heater_reference_audit.json").write_text(
        json.dumps(report, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
