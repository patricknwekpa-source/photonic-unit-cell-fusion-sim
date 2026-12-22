#!/usr/bin/env python3
"""Audit the generated CORNERSTONE SiN300 layer-203/204 candidate GDS.

This checks file structure, layer whitelist, 1 nm grid, user-cell boundary,
official grating-coupler presence, and candidate manifest consistency. It is
not a KLayout DRC or any foundry sign-off.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import gdstk

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"
MANIFEST_PATH = OUT_DIR / "sin300_optical_candidate_manifest.json"
MASTER_NAME = "Cell0_INSTITUTION_PENDING_CANDIDATE"
EXPECTED_LAYERS = {(203, 0), (204, 0), (99, 0)}
GRID_UM = 0.001


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def layer_polygons(cell: gdstk.Cell) -> dict[tuple[int, int], list[gdstk.Polygon]]:
    result: dict[tuple[int, int], list[gdstk.Polygon]] = {}
    for polygon in cell.get_polygons():
        result.setdefault((polygon.layer, polygon.datatype), []).append(polygon)
    return result


def require_grid(polygons: list[gdstk.Polygon], grid_um: float) -> None:
    for polygon in polygons:
        for x, y in polygon.points:
            for value in (float(x), float(y)):
                scaled = value / grid_um
                if abs(scaled - round(scaled)) > 1e-6:
                    raise AssertionError(
                        f"Coordinate {value:.9f} um is off the {grid_um * 1000:.1f} nm grid."
                    )


def audit() -> dict[str, Any]:
    if not MANIFEST_PATH.is_file():
        raise FileNotFoundError(f"Candidate manifest missing: {MANIFEST_PATH}")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    master_path = OUT_DIR / Path(manifest["master_file"]).name
    layer203_path = OUT_DIR / Path(manifest["layer_203_export"]).name
    layer204_path = OUT_DIR / Path(manifest["layer_204_export"]).name
    for path in (master_path, layer203_path, layer204_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    master_lib = gdstk.read_gds(master_path)
    tops = master_lib.top_level()
    if len(tops) != 1 or tops[0].name != MASTER_NAME:
        raise AssertionError(
            f"Expected one top cell named {MASTER_NAME}; got {[cell.name for cell in tops]}."
        )
    top = tops[0]

    specs = layer_polygons(top)
    unexpected = set(specs) - EXPECTED_LAYERS
    if unexpected:
        raise AssertionError(f"Unexpected process layers in master GDS: {sorted(unexpected)}")
    for layer in ((203, 0), (204, 0), (99, 0)):
        if layer not in specs or not specs[layer]:
            raise AssertionError(f"Required layer {layer[0]}/{layer[1]} is empty.")

    user_width, user_height = manifest["user_cell_um"]
    frame = specs[(99, 0)]
    if len(frame) != 1:
        raise AssertionError(f"Expected one layer-99 user-cell frame, got {len(frame)}.")
    bbox = frame[0].bounding_box()
    expected_bbox = ((0.0, 0.0), (float(user_width), float(user_height)))
    for actual_xy, expected_xy in zip(bbox, expected_bbox, strict=True):
        for actual, expected in zip(actual_xy, expected_xy, strict=True):
            if abs(float(actual) - float(expected)) > 1e-6:
                raise AssertionError(f"User-cell frame mismatch: {bbox} != {expected_bbox}")

    all_polygons = [polygon for values in specs.values() for polygon in values]
    require_grid(all_polygons, GRID_UM)

    reported_counts = manifest["polygon_counts"]
    actual_counts = {
        "layer_203_0": len(specs[(203, 0)]),
        "layer_204_0": len(specs[(204, 0)]),
    }
    if reported_counts != actual_counts:
        raise AssertionError(
            f"Manifest polygon counts differ from master GDS: {reported_counts} != {actual_counts}"
        )
    if not any(label.layer == 100 and label.texttype == 0 for label in top.labels):
        raise AssertionError("Candidate label is missing from information layer 100/0.")

    ring_cell = next((cell for cell in master_lib.cells if cell.name == "CROW_EIGHT_RING_ARRAY_CANDIDATE"), None)
    if ring_cell is None or len(ring_cell.references) != 8:
        count = -1 if ring_cell is None else len(ring_cell.references)
        raise AssertionError(f"Expected exactly 8 ring references, got {count}.")

    gc_cell = next((cell for cell in master_lib.cells if cell.name == "SiN300_1550nm_TE_strip_GC"), None)
    if gc_cell is None:
        raise AssertionError("Pinned CORNERSTONE grating-coupler reference cell missing.")
    if len(gc_cell.polygons) != 31:
        raise AssertionError(
            f"Expected 31 official grating polygons, found {len(gc_cell.polygons)}."
        )
    gc_ref_count = sum(
        1
        for reference in top.references
        if reference.cell.name == "SiN300_1550nm_TE_strip_GC"
    )
    if gc_ref_count != 2:
        raise AssertionError(f"Expected 2 official grating-coupler references, got {gc_ref_count}.")

    for path, expected_spec in (
        (layer203_path, (203, 0)),
        (layer204_path, (204, 0)),
    ):
        export_lib = gdstk.read_gds(path)
        export_tops = export_lib.top_level()
        if len(export_tops) != 1:
            raise AssertionError(f"{path.name}: expected exactly one top cell.")
        export_specs = layer_polygons(export_tops[0])
        if set(export_specs) != {expected_spec}:
            raise AssertionError(
                f"{path.name}: expected only {expected_spec}, got {sorted(export_specs)}."
            )
        require_grid(
            [polygon for values in export_specs.values() for polygon in values],
            GRID_UM,
        )

    checksums = {
        "master": sha256(master_path),
        "layer_203": sha256(layer203_path),
        "layer_204": sha256(layer204_path),
    }
    if checksums != manifest["sha256"]:
        raise AssertionError(
            f"Manifest checksums do not match GDS bytes: {checksums} != {manifest['sha256']}"
        )
    component_metadata = manifest.get("source_component_metadata", {})
    if component_metadata.get("expected_git_blob_sha") != "1670da633f32c875691099163861a6dc0067bc3a":
        raise AssertionError("Pinned official grating-coupler YAML SHA is missing or incorrect.")
    if component_metadata.get("actual_git_blob_sha") != component_metadata.get("expected_git_blob_sha"):
        raise AssertionError("Official grating-coupler YAML metadata hash is not verified.")
    if component_metadata.get("name") != "SiN300_1550nm_TE_strip_GC":
        raise AssertionError("Official grating-coupler metadata cell name is unexpected.")
    if component_metadata.get("component_type") != "GratingCoupler1D":
        raise AssertionError("Official grating-coupler metadata component type is unexpected.")
    ports = component_metadata.get("ports", {})
    vertical = ports.get("vertical_1", {})
    optical_port = ports.get("o1", {})
    if (
        vertical.get("fibre_type") != "SMF-28"
        or vertical.get("wavelength_nm") != 1550
        or vertical.get("width_um") != 10.0
        or vertical.get("coupling_angle_cladding_deg") != 13.7
    ):
        raise AssertionError("Official grating-coupler fibre port metadata does not match the pinned reference.")
    if (
        optical_port.get("cross_section") != "strip_1550nm"
        or optical_port.get("mode") != "TE00"
        or optical_port.get("wavelength_nm") != 1550
    ):
        raise AssertionError("Official grating-coupler optical port metadata does not match the pinned reference.")

    if manifest.get("fabrication_ready") is not False:
        raise AssertionError("Candidate manifest must explicitly state fabrication_ready=false.")
    if manifest.get("status") != "CANDIDATE_ONLY_NOT_DRC_OR_FABRICATION_APPROVED":
        raise AssertionError("Candidate release status is missing or inconsistent.")

    return {
        "status": "CANDIDATE_GDS_STRUCTURE_PASS",
        "fabrication_ready": False,
        "top_cell": MASTER_NAME,
        "layers": {
            "203/0": len(specs[(203, 0)]),
            "204/0": len(specs[(204, 0)]),
            "99/0": len(specs[(99, 0)]),
        },
        "ring_count": len(ring_cell.references),
        "official_grating_couplers": gc_ref_count,
        "grid_nm": 1,
        "sha256": checksums,
        "interpretation": (
            "Structural and grid check only. This does not validate optical coupling, "
            "heater performance, KLayout pre-DRC, CORNERSTONE pre-DRC, full foundry DRC, "
            "or fabrication approval."
        ),
    }


def main() -> int:
    report = audit()
    report_path = OUT_DIR / "sin300_optical_candidate_audit.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
