#!/usr/bin/env python3
"""Audit the CORNERSTONE SiN300 optical test-coupon candidate GDS."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import gdstk

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"
MANIFEST_PATH = OUT_DIR / "sin300_optical_test_coupon_manifest.json"
MASTER_NAME = "Cell0_INSTITUTION_PENDING_OPTICAL_TEST_COUPON"
GRID_UM = 0.001


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def polygons_by_layer(cell: gdstk.Cell) -> dict[tuple[int, int], list[gdstk.Polygon]]:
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
                    raise AssertionError(f"Coordinate {value:.9f} um is off the 1 nm grid.")


def audit() -> dict[str, Any]:
    if not MANIFEST_PATH.is_file():
        raise FileNotFoundError(MANIFEST_PATH)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    master = OUT_DIR / Path(manifest["master_file"]).name
    layer203 = OUT_DIR / Path(manifest["layer_203_file"]).name
    layer204 = OUT_DIR / Path(manifest["layer_204_file"]).name
    for path in (master, layer203, layer204):
        if not path.is_file():
            raise FileNotFoundError(path)

    library = gdstk.read_gds(master)
    if not math.isclose(library.unit, 1e-6, rel_tol=0, abs_tol=1e-15):
        raise AssertionError(f"Unexpected GDS unit: {library.unit}.")
    if not math.isclose(library.precision, 1e-9, rel_tol=0, abs_tol=1e-18):
        raise AssertionError(f"Unexpected GDS precision: {library.precision}.")
    tops = library.top_level()
    if len(tops) != 1 or tops[0].name != MASTER_NAME:
        raise AssertionError(f"Expected one top cell {MASTER_NAME}.")
    top = tops[0]
    specs = polygons_by_layer(top)
    expected_layers = {(203, 0), (204, 0), (99, 0)}
    if set(specs) != expected_layers:
        raise AssertionError(f"Unexpected polygon layers: {sorted(specs)}.")
    all_polygons = [p for group in specs.values() for p in group]
    require_grid(all_polygons)

    width_um, height_um = (float(v) for v in manifest["user_cell_um"])
    floorplan = [p for p in specs[(99, 0)] if p.bounding_box() is not None]
    if len(floorplan) != 1:
        raise AssertionError("Expected exactly one information-only user-cell floorplan polygon.")
    ((xmin, ymin), (xmax, ymax)) = floorplan[0].bounding_box()
    if not (
        math.isclose(xmin, 0.0, abs_tol=1e-9)
        and math.isclose(ymin, 0.0, abs_tol=1e-9)
        and math.isclose(xmax, width_um, abs_tol=1e-9)
        and math.isclose(ymax, height_um, abs_tol=1e-9)
    ):
        raise AssertionError("Layer 99 floorplan does not match the MPW #14 user-cell area.")

    devices = manifest["devices"]
    device_count = int(manifest["device_count"])
    if device_count != len(devices) or device_count != 20:
        raise AssertionError(f"Expected 20 test devices; manifest lists {device_count}.")
    if int(manifest["grating_coupler_instance_count"]) != 2 * device_count:
        raise AssertionError("Every test path must have exactly two official grating couplers.")
    if len(top.references) != 2 * device_count:
        raise AssertionError(f"Expected {2 * device_count} grating references; found {len(top.references)}.")
    rotations = [float(ref.rotation or 0.0) for ref in top.references]
    if sum(math.isclose(v % (2 * math.pi), 0.0, abs_tol=1e-9) for v in rotations) != device_count:
        raise AssertionError("Expected one unrotated input GC for every device.")
    if sum(math.isclose(v % (2 * math.pi), math.pi, abs_tol=1e-9) for v in rotations) != device_count:
        raise AssertionError("Expected one 180-degree output GC for every device.")

    gc_cell = next((c for c in library.cells if c.name == "SiN300_1550nm_TE_strip_GC"), None)
    if gc_cell is None:
        raise AssertionError("Official grating cell is missing from the candidate hierarchy.")
    gc_counts: dict[str, int] = {}
    for p in gc_cell.polygons:
        key = f"{p.layer}/{p.datatype}"
        gc_counts[key] = gc_counts.get(key, 0) + 1
    if gc_counts != {"203/0": 1, "204/0": 30}:
        raise AssertionError(f"Official grating polygon contract changed: {gc_counts}.")

    row_pitch = float(manifest["device_row_pitch_um"])
    if manifest["device_row_pitch_is_fibre_array_pitch"] is not False:
        raise AssertionError("The 250 um device row pitch must not be misrepresented as a fibre-array pitch.")
    rows = [float(v) for v in manifest["device_rows_um"]]
    if len(rows) != device_count or any(
        not math.isclose(rows[i + 1] - rows[i], row_pitch, abs_tol=1e-9)
        for i in range(len(rows) - 1)
    ):
        raise AssertionError("Device row positions do not match the stated row pitch.")
    if row_pitch < 10.0:
        raise AssertionError("Unrelated test-device rows are too close to one another.")

    required_lengths = [0.5, 1.0, 2.0, 4.0, 8.0]
    cutbacks = [d for d in devices if d["structure_type"] == "waveguide_cutback"]
    refs = [d for d in devices if d["structure_type"] == "grating_repeatability_reference"]
    if len(cutbacks) != 15 or len(refs) != 5:
        raise AssertionError("Expected 15 cutback devices and five grating-reference devices.")
    for length in required_lengths:
        group = [d for d in cutbacks if math.isclose(float(d["waveguide_length_mm"]), length, abs_tol=1e-12)]
        if len(group) != 3:
            raise AssertionError(f"Expected three cutback repetitions at {length:g} mm.")
    if any(not math.isclose(float(d["waveguide_length_mm"]), 0.5, abs_tol=1e-12) for d in refs):
        raise AssertionError("All grating-repeatability reference paths must be 0.5 mm.")
    for device in devices:
        length_um = float(device["waveguide_centerline_length_um"])
        if not math.isclose(length_um, float(device["output_grating_port_um"][0]) - float(device["input_grating_port_um"][0]), abs_tol=1e-9):
            raise AssertionError(f"{device['device_id']}: path length differs from port-to-port separation.")
        if not math.isclose(length_um / 1000.0, float(device["waveguide_length_mm"]), abs_tol=1e-12):
            raise AssertionError(f"{device['device_id']}: recorded mm and um lengths disagree.")

    if manifest["fibre_array_pitch_assumed"] is not False or manifest["external_fibre_stage_angle_deg"] is not None:
        raise AssertionError("Unconfirmed packaging parameters must remain explicitly unset.")
    if manifest["manual_two_fibre_probe_required"] is not True or manifest["package_aligned"] is not False:
        raise AssertionError("This candidate must remain explicitly individual-probe, not package-aligned.")
    if manifest["fabrication_ready"] is not False:
        raise AssertionError("Candidate must explicitly remain not fabrication-ready.")
    if manifest["status"] != "OPTICAL_TEST_COUPON_GDS_CANDIDATE_NOT_FOUNDRY_APPROVED":
        raise AssertionError("Candidate status missing or unexpected.")

    expected_counts = {
        "layer_203_0": 2 * device_count + device_count,
        "layer_204_0": 30 * 2 * device_count,
        "layer_99_0": 1,
    }
    if manifest["polygon_counts"] != expected_counts:
        raise AssertionError(f"Unexpected polygon counts: {manifest['polygon_counts']} != {expected_counts}.")
    if len(specs[(203, 0)]) != expected_counts["layer_203_0"] or len(specs[(204, 0)]) != expected_counts["layer_204_0"]:
        raise AssertionError("Serialized master polygon counts do not match the manifest.")

    for path, layer in ((layer203, (203, 0)), (layer204, (204, 0))):
        exported = gdstk.read_gds(path)
        exported_tops = exported.top_level()
        if len(exported_tops) != 1:
            raise AssertionError(f"{path.name}: expected one top cell.")
        found = {(p.layer, p.datatype) for p in exported_tops[0].polygons}
        if found != {layer}:
            raise AssertionError(f"{path.name}: expected only {layer}, got {sorted(found)}.")
        require_grid(exported_tops[0].polygons)

    checksums = {
        "master": sha256(master),
        "layer_203": sha256(layer203),
        "layer_204": sha256(layer204),
    }
    if checksums != manifest["sha256"]:
        raise AssertionError("GDS checksums do not match the manifest.")

    return {
        "status": "OPTICAL_TEST_COUPON_GDS_STRUCTURE_PASS",
        "fabrication_ready": False,
        "package_aligned": False,
        "top_cell": MASTER_NAME,
        "device_count": device_count,
        "grating_coupler_count": 2 * device_count,
        "cutback_lengths_mm": required_lengths,
        "cutback_repeats_per_length": 3,
        "grating_reference_repeats": 5,
        "device_row_pitch_um": row_pitch,
        "device_row_pitch_is_fibre_array_pitch": False,
        "polygon_counts": expected_counts,
        "checksums": checksums,
        "interpretation": (
            "GDS structure/grid contract only. This does not measure optical loss, validate the "
            "external fibre angle, establish package fibre-array compatibility, replace full DRC, "
            "or imply foundry approval."
        ),
    }


def main() -> int:
    report = audit()
    path = OUT_DIR / "sin300_optical_test_coupon_audit.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
