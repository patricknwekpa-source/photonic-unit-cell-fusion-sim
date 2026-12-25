#!/usr/bin/env python3
"""Audit the paired-bend SiN300 optical test-coupon GDS candidate."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import gdstk
from shapely.geometry import LineString, Polygon as ShapelyPolygon
from shapely.ops import unary_union

try:
    from tools.generate_sin300_bend_test_coupon import (
        MASTER_NAME, build_bend_centerline, polygon_from_trace, sample_arc,
    )
except ModuleNotFoundError:
    from generate_sin300_bend_test_coupon import (
        MASTER_NAME, build_bend_centerline, polygon_from_trace, sample_arc,
    )

ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "config" / "sin300_optical_characterization.yaml"
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"
MANIFEST_PATH = OUT_DIR / "sin300_bend_loss_coupon_manifest.json"
GRID_UM = 0.001


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
    import yaml

    plan = yaml.safe_load(PLAN_PATH.read_text(encoding="utf-8"))["plan"]
    bend_cfg = plan["structures"]["bend_loss"]
    layout = bend_cfg["candidate_layout"]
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
        raise AssertionError(f"Expected exactly one top cell named {MASTER_NAME}.")
    top = tops[0]
    expanded = top.get_polygons()
    specs: dict[tuple[int, int], list[gdstk.Polygon]] = {}
    for polygon in expanded:
        specs.setdefault((polygon.layer, polygon.datatype), []).append(polygon)
    if set(specs) != {(203, 0), (204, 0), (99, 0)}:
        raise AssertionError(f"Unexpected polygon layers: {sorted(specs)}.")
    require_grid(expanded)

    width_um, height_um = (float(value) for value in manifest["user_cell_um"])
    floorplan = specs[(99, 0)]
    if len(floorplan) != 1:
        raise AssertionError("Expected exactly one layer-99 information-only floorplan.")
    ((xmin, ymin), (xmax, ymax)) = floorplan[0].bounding_box()
    if not (
        math.isclose(xmin, 0.0, abs_tol=1e-9)
        and math.isclose(ymin, 0.0, abs_tol=1e-9)
        and math.isclose(xmax, width_um, abs_tol=1e-9)
        and math.isclose(ymax, height_um, abs_tol=1e-9)
    ):
        raise AssertionError("Floorplan outline does not match the pinned user-cell area.")

    radii = [float(value) for value in bend_cfg["centerline_radii_um"]]
    angles = [float(value) for value in bend_cfg["bend_angles_deg"]]
    repeats = int(bend_cfg["repeats_per_radius_angle"])
    devices = manifest["devices"]
    if len(devices) != len(radii) * len(angles) * repeats or manifest["device_count"] != len(devices):
        raise AssertionError("Unexpected bend-device count.")
    if manifest["grating_coupler_instance_count"] != 2 * len(devices):
        raise AssertionError("Every bend path must have exactly two official grating couplers.")
    if len(top.references) != 2 * len(devices):
        raise AssertionError("GDS hierarchy does not contain two grating references per path.")
    rotations = [float(reference.rotation or 0.0) % (2 * math.pi) for reference in top.references]
    if sum(math.isclose(value, 0.0, abs_tol=1e-9) for value in rotations) != len(devices):
        raise AssertionError("Expected one 0-degree input grating per device.")
    if sum(math.isclose(value, math.pi, abs_tol=1e-9) for value in rotations) != len(devices):
        raise AssertionError("Expected one 180-degree output grating per device.")

    gc_cell = next((cell for cell in library.cells if cell.name == "SiN300_1550nm_TE_strip_GC"), None)
    if gc_cell is None:
        raise AssertionError("Official grating cell is missing from the GDS hierarchy.")
    gc_counts: dict[str, int] = {}
    for polygon in gc_cell.polygons:
        key = f"{polygon.layer}/{polygon.datatype}"
        gc_counts[key] = gc_counts.get(key, 0) + 1
    if gc_counts != {"203/0": 1, "204/0": 30}:
        raise AssertionError(f"Official grating polygon contract changed: {gc_counts}.")

    # GDSII writers may fracture long, high-vertex waveguide polygons into
    # multiple legal polygons. Reconstruct layer 203 before checking device
    # geometry; polygon count is not equivalent to device count.
    layer203_shapes = []
    for polygon in specs[(203, 0)]:
        shape = ShapelyPolygon(polygon.points)
        if not shape.is_valid:
            shape = shape.buffer(0)
        if shape.is_empty or shape.area <= 0.0:
            raise AssertionError("Layer 203 contains an empty or degenerate polygon.")
        layer203_shapes.append(shape)
    layer203_union = unary_union(layer203_shapes)
    if layer203_union.is_empty or not layer203_union.is_valid:
        raise AssertionError("Could not reconstruct valid layer-203 waveguide geometry.")

    by_key: dict[tuple[float, float], list[dict[str, Any]]] = {}

    for device in devices:
        angle = float(device["bend_angle_deg"])
        radius = float(device["bend_radius_um"])
        key = (angle, radius)
        by_key.setdefault(key, []).append(device)
        angle_key = str(int(angle))
        path_cfg = layout["path_configurations"][angle_key]
        if (
            device["bend_path_configuration"] != path_cfg["path_configuration"]
            or int(device["bend_count"]) != int(path_cfg["bend_count"])
            or not math.isclose(float(device["straight_between_bends_um"]), float(path_cfg["straight_between_bends_um"]), abs_tol=1e-9)
        ):
            raise AssertionError(f"{device['device_id']}: path configuration does not match the reviewed plan.")
        centerline, arcs = build_bend_centerline(
            angle,
            radius,
            tuple(float(value) for value in device["input_grating_port_um"]),
            path_cfg,
        )
        trace = LineString(centerline)
        if not trace.is_simple:
            raise AssertionError(f"{device['device_id']}: centerline is not simple.")
        if len(arcs) != 2 or any(not math.isclose(float(arc["radius_um"]), radius, abs_tol=1e-12) for arc in arcs):
            raise AssertionError(f"{device['device_id']}: expected two equal-radius bends.")
        for arc in arcs:
            center = tuple(float(value) for value in arc["center_um"])
            arc_points = sample_arc(
                center, radius, float(arc["start_angle_deg"]), float(arc["end_angle_deg"])
            )
            radial_errors = [
                abs(math.hypot(point[0] - center[0], point[1] - center[1]) - radius)
                for point in arc_points
            ]
            if max(radial_errors, default=0.0) > 0.002:
                raise AssertionError(f"{device['device_id']}: centerline radius is not on the 1 nm grid within tolerance.")

        width = float(device["waveguide_width_um"])
        grating_overlap = float(layout["grating_core_overlap_um"])
        if not math.isclose(float(device["grating_core_overlap_um"]), grating_overlap, abs_tol=1e-9):
            raise AssertionError(f"{device['device_id']}: grating overlap differs from the reviewed layout.")
        expected_polygon, expected_bounds = polygon_from_trace(trace, width, grating_overlap)
        if not math.isclose(trace.length, float(device["waveguide_centerline_length_um"]), rel_tol=0, abs_tol=1e-6):
            raise AssertionError(f"{device['device_id']}: recorded centerline length differs from regenerated route.")
        if not math.isclose(float(device["waveguide_centerline_length_mm"]), trace.length / 1000.0, rel_tol=0, abs_tol=1e-9):
            raise AssertionError(f"{device['device_id']}: mm and µm path lengths differ.")
        if len(expected_polygon.points) < 4:
            raise AssertionError(f"{device['device_id']}: waveguide polygon is degenerate.")
        if any(not math.isclose(float(a), float(b), rel_tol=0, abs_tol=GRID_UM) for a, b in zip(expected_bounds, device["waveguide_bbox_um"])):
            raise AssertionError(f"{device['device_id']}: waveguide polygon bounds differ from its centerline.")
        expected_shape = ShapelyPolygon(expected_polygon.points)
        reconstructed = layer203_union.buffer(GRID_UM * 2.0)
        missing_area = expected_shape.difference(reconstructed).area
        if not reconstructed.covers(expected_shape) or missing_area > 1e-6:
            raise AssertionError(
                f"{device['device_id']}: fractured layer-203 polygons do not reconstruct "
                f"the expected waveguide (uncovered area={missing_area:.6g} um^2)."
            )
        if float(device["waveguide_centerline_length_mm"]) < 0.5:
            raise AssertionError(f"{device['device_id']}: bend path is shorter than the cutback reference interval.")

    for angle in angles:
        for radius in radii:
            group = by_key.get((angle, radius), [])
            if len(group) != repeats or sorted(int(d["repeat_index"]) for d in group) != list(range(1, repeats + 1)):
                raise AssertionError(f"Expected {repeats} repeats for {angle:g} degree / {radius:g} µm.")

    minimum_layer203_polygons = 3 * len(devices)  # one guide plus two GC core polygons per device
    expected_counts = {
        "layer_203_0": int(manifest["polygon_counts"]["layer_203_0"]),
        "layer_204_0": 30 * 2 * len(devices),
        "layer_99_0": 1,
    }
    if expected_counts["layer_203_0"] < minimum_layer203_polygons:
        raise AssertionError(
            f"Layer 203 has fewer than the {minimum_layer203_polygons} required guide/GC polygons."
        )
    if manifest["polygon_counts"] != expected_counts:
        raise AssertionError(f"Unexpected polygon counts: {manifest['polygon_counts']}.")
    if len(specs[(203, 0)]) != expected_counts["layer_203_0"] or len(specs[(204, 0)]) != expected_counts["layer_204_0"]:
        raise AssertionError("Serialized waveguide/grating polygon counts do not match the manifest.")

    row_pitch = float(manifest["device_row_pitch_um"])
    if manifest["device_row_pitch_is_fibre_array_pitch"] is not False or row_pitch < 10.0:
        raise AssertionError("Device row spacing must not be called fibre-array pitch.")
    if manifest["fibre_array_pitch_assumed"] is not False or manifest["external_fibre_stage_angle_deg"] is not None:
        raise AssertionError("Unconfirmed packaging parameters must remain unset.")
    if manifest["manual_two_fibre_probe_required"] is not True or manifest["package_aligned"] is not False:
        raise AssertionError("Candidate must remain an individual-probe layout.")
    if manifest["fabrication_ready"] is not False:
        raise AssertionError("Bend test candidate must explicitly remain not fabrication-ready.")
    if manifest["status"] != "SIN300_BEND_LOSS_COUPON_GDS_CANDIDATE_NOT_FOUNDRY_APPROVED":
        raise AssertionError("Candidate status is missing or incorrect.")

    for path, layer in ((layer203, (203, 0)), (layer204, (204, 0))):
        exported = gdstk.read_gds(path)
        tops = exported.top_level()
        if len(tops) != 1:
            raise AssertionError(f"{path.name}: expected one exported top cell.")
        if {(polygon.layer, polygon.datatype) for polygon in tops[0].polygons} != {layer}:
            raise AssertionError(f"{path.name}: exported layer content is incorrect.")
        if layer == (203, 0) and len(tops[0].polygons) != expected_counts["layer_203_0"]:
            raise AssertionError(f"{path.name}: fractured polygon count differs from the manifest.")
        if layer == (204, 0) and len(tops[0].polygons) != expected_counts["layer_204_0"]:
            raise AssertionError(f"{path.name}: grating feature count differs from the manifest.")
        require_grid(tops[0].polygons)

    checksums = {
        "master": sha256(master),
        "layer_203": sha256(layer203),
        "layer_204": sha256(layer204),
    }
    if checksums != manifest["sha256"]:
        raise AssertionError("GDS checksums do not match the manifest.")

    return {
        "status": "SIN300_BEND_LOSS_COUPON_STRUCTURE_PASS",
        "fabrication_ready": False,
        "package_aligned": False,
        "top_cell": MASTER_NAME,
        "device_count": len(devices),
        "grating_coupler_count": 2 * len(devices),
        "bend_radii_um": radii,
        "bend_angles_deg": angles,
        "repeats_per_radius_angle": repeats,
        "bend_count_per_path": 2,
        "grating_core_overlap_um": float(layout["grating_core_overlap_um"]),
        "polygon_counts": expected_counts,
        "minimum_layer_203_polygon_count": minimum_layer203_polygons,
        "device_row_pitch_um": row_pitch,
        "device_row_pitch_is_fibre_array_pitch": False,
        "checksums": checksums,
        "interpretation": (
            "Candidate GDS geometry/grid audit only. It does not measure bend loss, "
            "validate the external fibre angle, replace full foundry DRC, or imply fabrication approval."
        ),
    }


def main() -> int:
    report = audit()
    path = OUT_DIR / "sin300_bend_loss_coupon_audit.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
