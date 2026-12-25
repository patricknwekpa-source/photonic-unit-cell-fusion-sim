#!/usr/bin/env python3
"""Generate paired-bend SiN300 optical characterization structures.

The paths contain two equal-radius bends of the selected turn angle. The
route-specific arc sequence returns the output tangent to +x so both ends
retain the same grating orientation as the straight cutback coupon. The GDS
is a measurement-coupon candidate only.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import gdstk
import yaml
from shapely.geometry import LineString, Polygon

try:
    from tools.generate_sin300_optical_test_coupon import (
        GC_NAME, GC_PATH, GC_YAML_PATH, UPSTREAM_COMMIT, fetch_verified,
    )
except ModuleNotFoundError:
    from generate_sin300_optical_test_coupon import (
        GC_NAME, GC_PATH, GC_YAML_PATH, UPSTREAM_COMMIT, fetch_verified,
    )

ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "config" / "sin300_optical_characterization.yaml"
PROCESS_PATH = ROOT / "config" / "open_pdk_target.yaml"
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"
GRID_UM = 0.001
ARC_STEP_DEG = 0.25

MASTER_NAME = "Cell0_INSTITUTION_PENDING_SIN300_BEND_LOSS_COUPON"
MASTER_FILE = OUT_DIR / f"{MASTER_NAME}.gds"
L203_FILE = OUT_DIR / "layer_203_sin300_bend_loss_candidate.gds"
L204_FILE = OUT_DIR / "layer_204_sin300_bend_loss_candidate.gds"
MANIFEST_FILE = OUT_DIR / "sin300_bend_loss_coupon_manifest.json"


def snap(value: float) -> float:
    return round(value / GRID_UM) * GRID_UM


def sample_arc(
    center: tuple[float, float],
    radius_um: float,
    start_deg: float,
    end_deg: float,
) -> list[tuple[float, float]]:
    sweep = end_deg - start_deg
    count = max(1, int(math.ceil(abs(sweep) / ARC_STEP_DEG)))
    points = []
    for index in range(count + 1):
        angle = math.radians(start_deg + sweep * index / count)
        points.append((
            snap(center[0] + radius_um * math.cos(angle)),
            snap(center[1] + radius_um * math.sin(angle)),
        ))
    return points


def append_segment(
    destination: list[tuple[float, float]],
    segment: list[tuple[float, float]],
) -> None:
    if not destination:
        destination.extend(segment)
    elif destination[-1] == segment[0]:
        destination.extend(segment[1:])
    else:
        destination.extend(segment)


def build_bend_centerline(
    angle_deg: float,
    radius_um: float,
    origin: tuple[float, float],
    configuration: dict[str, Any],
) -> tuple[list[tuple[float, float]], list[dict[str, Any]]]:
    """Return a two-bend path with +x input/output tangents."""
    x0, y0 = origin
    spacer = float(configuration["straight_between_bends_um"])
    points: list[tuple[float, float]] = []
    arcs: list[dict[str, Any]] = []

    if math.isclose(angle_deg, 90.0):
        first_center = (x0, y0 + radius_um)
        first = sample_arc(first_center, radius_um, -90.0, 0.0)
        append_segment(points, first)
        arcs.append({
            "center_um": [snap(first_center[0]), snap(first_center[1])],
            "radius_um": radius_um,
            "start_angle_deg": -90.0,
            "end_angle_deg": 0.0,
        })

        second_start = (x0 + radius_um, y0 + radius_um + spacer)
        append_segment(points, [second_start])
        second_center = (x0 + 2.0 * radius_um, y0 + radius_um + spacer)
        second = sample_arc(second_center, radius_um, 180.0, 90.0)
        append_segment(points, second)
        arcs.append({
            "center_um": [snap(second_center[0]), snap(second_center[1])],
            "radius_um": radius_um,
            "start_angle_deg": 180.0,
            "end_angle_deg": 90.0,
        })
    elif math.isclose(angle_deg, 180.0):
        first_center = (x0, y0 + radius_um)
        first = sample_arc(first_center, radius_um, -90.0, 90.0)
        append_segment(points, first)
        arcs.append({
            "center_um": [snap(first_center[0]), snap(first_center[1])],
            "radius_um": radius_um,
            "start_angle_deg": -90.0,
            "end_angle_deg": 90.0,
        })

        second_start = (x0 - spacer, y0 + 2.0 * radius_um)
        append_segment(points, [second_start])
        second_center = (x0 - spacer, y0 + radius_um)
        second = sample_arc(second_center, radius_um, 90.0, 270.0)
        append_segment(points, second)
        arcs.append({
            "center_um": [snap(second_center[0]), snap(second_center[1])],
            "radius_um": radius_um,
            "start_angle_deg": 90.0,
            "end_angle_deg": 270.0,
        })
    else:
        raise ValueError(f"Unsupported bend angle: {angle_deg} degrees.")

    clean: list[tuple[float, float]] = []
    for point in points:
        if not clean or point != clean[-1]:
            clean.append(point)
    if len(clean) < 4:
        raise RuntimeError("Bend centerline unexpectedly collapsed.")
    return clean, arcs


def polygon_from_trace(
    trace: LineString,
    width_um: float,
    grating_core_overlap_um: float,
) -> tuple[gdstk.Polygon, tuple[float, float, float, float]]:
    if not trace.is_simple:
        raise RuntimeError("Generated bend centerline self-intersects.")
    if grating_core_overlap_um <= 0.0:
        raise ValueError("A positive grating-core overlap is required for a continuous layer-203 connection.")
    points = list(trace.coords)
    start_dx, start_dy = points[1][0] - points[0][0], points[1][1] - points[0][1]
    end_dx, end_dy = points[-1][0] - points[-2][0], points[-1][1] - points[-2][1]
    start_norm = math.hypot(start_dx, start_dy)
    end_norm = math.hypot(end_dx, end_dy)
    if start_norm <= 0.0 or end_norm <= 0.0:
        raise RuntimeError("Bend centerline has a zero-length terminal segment.")
    start_extended = (
        points[0][0] - grating_core_overlap_um * start_dx / start_norm,
        points[0][1] - grating_core_overlap_um * start_dy / start_norm,
    )
    end_extended = (
        points[-1][0] + grating_core_overlap_um * end_dx / end_norm,
        points[-1][1] + grating_core_overlap_um * end_dy / end_norm,
    )
    overlap_trace = LineString([start_extended, *points[1:-1], end_extended])
    if not overlap_trace.is_simple:
        raise RuntimeError("Grating-overlapped bend polygon self-intersects.")
    shape = overlap_trace.buffer(width_um / 2.0, quad_segs=12, cap_style=2, join_style=1)
    if not isinstance(shape, Polygon) or not shape.is_valid:
        raise RuntimeError("Generated bend waveguide is not one valid polygon.")
    coords = [(snap(float(x)), snap(float(y))) for x, y in list(shape.exterior.coords)[:-1]]
    polygon = gdstk.Polygon(coords, layer=203, datatype=0)
    min_x, min_y, max_x, max_y = shape.bounds
    bounds = (snap(min_x), snap(min_y), snap(max_x), snap(max_y))
    return polygon, bounds


def add_rectangle(cell: gdstk.Cell, bounds: tuple[float, float, float, float], layer: int) -> None:
    cell.add(gdstk.rectangle((bounds[0], bounds[1]), (bounds[2], bounds[3]), layer=layer, datatype=0))


def export_layer(polygons: list[gdstk.Polygon], layer: int, name: str, path: Path) -> int:
    lib = gdstk.Library(f"SIN300_BEND_LOSS_LAYER_{layer}", unit=1e-6, precision=1e-9)
    cell = lib.new_cell(name)
    selected = [polygon.copy() for polygon in polygons if polygon.layer == layer and polygon.datatype == 0]
    if not selected:
        raise RuntimeError(f"No polygons found for layer {layer}/0.")
    cell.add(*selected)
    lib.write_gds(path)
    roundtrip = gdstk.read_gds(path)
    tops = roundtrip.top_level()
    if len(tops) != 1:
        raise RuntimeError(f"{path.name}: expected exactly one exported top cell.")
    actual_layers = {(polygon.layer, polygon.datatype) for polygon in tops[0].polygons}
    if actual_layers != {(layer, 0)}:
        raise RuntimeError(f"{path.name}: unexpected exported layers {sorted(actual_layers)}.")
    return len(tops[0].polygons)


def build() -> dict[str, Any]:
    process_doc = yaml.safe_load(PROCESS_PATH.read_text(encoding="utf-8"))
    plan_doc = yaml.safe_load(PLAN_PATH.read_text(encoding="utf-8"))
    process = process_doc["process"]
    plan = plan_doc["plan"]
    bend_cfg = plan["structures"]["bend_loss"]
    layout = bend_cfg["candidate_layout"]
    cfg = plan["process_reference"]
    optical = plan["official_grating_coupler"]

    if process["pdk_commit"] != UPSTREAM_COMMIT or cfg["pdk_commit"] != UPSTREAM_COMMIT:
        raise RuntimeError("Process profile, measurement plan and official component pin must match.")
    if plan["fabrication_ready"] is not False:
        raise RuntimeError("The bend generator must never promote the plan to fabrication-ready.")
    if layout["package_aligned"] is not False or layout["fibre_array_pitch_assumed"] is not False:
        raise RuntimeError("This candidate is for individual probing; package alignment must remain unset.")
    if layout["external_fibre_stage_angle_deg"] is not None:
        raise RuntimeError("External fibre-stage angle must remain unset pending foundry confirmation.")

    width_um = float(cfg["waveguide_width_um"])
    user_width_um, user_height_um = (float(value) * 1000.0 for value in cfg["user_cell_area_mm"])
    radii = [float(value) for value in bend_cfg["centerline_radii_um"]]
    angles = [float(value) for value in bend_cfg["bend_angles_deg"]]
    repeats = int(bend_cfg["repeats_per_radius_angle"])
    row_pitch = float(layout["device_row_pitch_um"])
    first_y = float(layout["first_device_row_y_um"])
    grating_overlap = float(layout["grating_core_overlap_um"])
    if repeats < 3:
        raise ValueError("At least three repeats are required for each radius/angle combination.")
    if len(radii) != 4 or sorted(angles) != [90.0, 180.0]:
        raise ValueError("The reviewed bend sweep must contain four radii and 90/180 degree paths.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache = OUT_DIR / "upstream_cache"
    gc_bytes, gc_source = fetch_verified(
        GC_PATH, optical["gds_git_blob_sha"], cache / "SiN300_1550nm_TE_strip_GC.gds"
    )
    yaml_bytes, yaml_source = fetch_verified(
        GC_YAML_PATH, optical["yaml_git_blob_sha"], cache / "SiN300_1550nm_TE_strip_GC.yaml"
    )
    metadata = yaml.safe_load(yaml_bytes.decode("utf-8"))
    if metadata.get("name") != GC_NAME or metadata.get("component_type") != "GratingCoupler1D":
        raise RuntimeError("Pinned official grating metadata identity/type mismatch.")
    ports = {str(port.get("name")): port for port in metadata.get("ports", [])}
    if set(ports) != {"vertical_1", "o1"}:
        raise RuntimeError(f"Unexpected official grating ports: {sorted(ports)}.")
    fibre = ports["vertical_1"]
    optical_port = ports["o1"]
    if (
        [float(value) for value in fibre["center"]] != [-200.342, 0.0]
        or float(fibre.get("orientation", -1)) != 180.0
        or float(fibre.get("width", -1)) != 10.0
        or [float(value) for value in optical_port["center"]] != [0.0, 0.0]
        or float(optical_port.get("orientation", -1)) != 0.0
        or optical_port.get("cross_section") != "strip_1550nm"
    ):
        raise RuntimeError("Official grating port geometry differs from the pinned SiN300 component contract.")
    if not any(
        mode.get("fibre_type") == "SMF-28" and int(mode.get("wavelength", -1)) == 1550
        for mode in fibre.get("fibre_modes", [])
    ):
        raise RuntimeError("Official vertical grating port is not pinned to SMF-28 at 1550 nm.")
    if not any(
        mode.get("mode_numbers") == [0, 0]
        and mode.get("polarisation") == "TE"
        and int(mode.get("wavelength", -1)) == 1550
        for mode in optical_port.get("modes", [])
    ):
        raise RuntimeError("Official on-chip grating port is not TE00 at 1550 nm.")

    library = gdstk.read_gds(cache / "SiN300_1550nm_TE_strip_GC.gds")
    if not math.isclose(library.unit, 1e-6, rel_tol=0, abs_tol=1e-15):
        raise RuntimeError(f"Unexpected official grating user unit: {library.unit}.")
    if not math.isclose(library.precision, 1e-9, rel_tol=0, abs_tol=1e-18):
        raise RuntimeError(f"Unexpected official grating precision: {library.precision}.")
    gc_cells = [cell for cell in library.cells if cell.name == GC_NAME]
    if len(gc_cells) != 1:
        raise RuntimeError(f"Expected one official grating cell named {GC_NAME}.")
    gc_cell = gc_cells[0]
    gc_polygon_counts: dict[str, int] = {}
    for polygon in gc_cell.polygons:
        layer = f"{polygon.layer}/{polygon.datatype}"
        gc_polygon_counts[layer] = gc_polygon_counts.get(layer, 0) + 1
    if gc_polygon_counts != {"203/0": 1, "204/0": 30}:
        raise RuntimeError(f"Official grating polygon contract changed: {gc_polygon_counts}.")

    top = library.new_cell(MASTER_NAME)
    devices: list[dict[str, Any]] = []
    traces: list[LineString] = []
    polygons: list[gdstk.Polygon] = []

    for angle in angles:
        angle_key = str(int(angle))
        angle_layout = layout["path_configurations"][angle_key]
        input_x = float(layout["input_grating_port_x_um_by_angle_deg"][angle_key])
        for radius in radii:
            for repeat_index in range(1, repeats + 1):
                row_index = len([item for item in devices if float(item["bend_angle_deg"]) == angle])
                y0 = first_y + row_index * row_pitch
                centerline, arcs = build_bend_centerline(
                    angle, radius, (input_x, y0), angle_layout
                )
                trace = LineString(centerline)
                polygon, bounds = polygon_from_trace(trace, width_um, grating_overlap)
                top.add(polygon)
                traces.append(trace)
                polygons.append(polygon)

                if math.isclose(angle, 90.0):
                    output_x = input_x + 2.0 * radius
                    output_y = y0 + 2.0 * radius + float(angle_layout["straight_between_bends_um"])
                else:
                    output_x = input_x - float(angle_layout["straight_between_bends_um"])
                    output_y = y0
                output_x = snap(output_x)
                output_y = snap(output_y)
                input_origin = (snap(input_x), snap(y0))
                output_origin = (output_x, output_y)
                device_id = f"BEND{int(angle)}_R{int(radius):03d}_REP{repeat_index:02d}"

                top.add(gdstk.Reference(gc_cell, origin=input_origin, rotation=0.0))
                top.add(gdstk.Reference(gc_cell, origin=output_origin, rotation=math.pi))
                top.add(gdstk.Label(
                    device_id, (input_origin[0] + 12.0, input_origin[1] + 12.0),
                    layer=100, texttype=0
                ))

                devices.append({
                    "device_id": device_id,
                    "structure_type": "bend_loss",
                    "bend_radius_um": radius,
                    "bend_angle_deg": angle,
                    "bend_count": int(angle_layout["bend_count"]),
                    "bend_path_configuration": angle_layout["path_configuration"],
                    "repeat_index": repeat_index,
                    "input_grating_port_um": list(input_origin),
                    "output_grating_port_um": [output_x, output_y],
                    "input_grating_rotation_deg": 0.0,
                    "output_grating_rotation_deg": 180.0,
                    "waveguide_width_um": width_um,
                    "grating_core_overlap_um": grating_overlap,
                    # The fit length is o1-to-o1 centreline length. The extra
                    # GDS overlap lies inside the unchanged grating core.
                    "waveguide_centerline_length_um": trace.length,
                    "waveguide_centerline_length_mm": trace.length / 1000.0,
                    "waveguide_bbox_um": list(bounds),
                    "arc_definitions": arcs,
                    "straight_between_bends_um": float(angle_layout["straight_between_bends_um"]),
                })

    # Different test paths must remain isolated; no row-spacing value is a
    # package pitch or fibre-array pitch.
    minimum_path_spacing = min(
        traces[i].distance(traces[j]) - width_um
        for i in range(len(traces))
        for j in range(i + 1, len(traces))
    )
    if minimum_path_spacing < 10.0:
        raise RuntimeError(f"Unrelated bend-test waveguides are too close: {minimum_path_spacing:.3f} um.")
    if any(device["waveguide_centerline_length_mm"] < 0.5 for device in devices):
        raise RuntimeError("Bend paths must not be shorter than the measured cutback reference range.")
    if any(device["waveguide_centerline_length_mm"] > max(float(v) for v in plan["structures"]["waveguide_cutback"]["straight_lengths_mm"]) for device in devices):
        raise RuntimeError("Bend path is longer than the largest cutback reference; analysis would require extrapolation.")

    add_rectangle(top, (0.0, 0.0, user_width_um, user_height_um), 99)
    top.add(gdstk.Label(
        "SIN300 BEND-LOSS COUPON CANDIDATE - INDIVIDUAL TWO-FIBRE PROBING - NOT FOUNDRY APPROVED",
        (100.0, user_height_um - 100.0), layer=100, texttype=0
    ))
    library.write_gds(MASTER_FILE)

    all_polygons = top.get_polygons()
    l203_count = export_layer(all_polygons, 203, "L203_SIN300_BEND_WAVEGUIDES", L203_FILE)
    l204_count = export_layer(all_polygons, 204, "L204_OFFICIAL_SIN300_GRATING_FEATURES", L204_FILE)
    manifest = {
        "status": "SIN300_BEND_LOSS_COUPON_GDS_CANDIDATE_NOT_FOUNDRY_APPROVED",
        "fabrication_ready": False,
        "package_aligned": False,
        "manual_two_fibre_probe_required": True,
        "fibre_array_pitch_assumed": False,
        "external_fibre_stage_angle_deg": None,
        "foundry": process["foundry"],
        "platform": process["platform"],
        "pdk_commit": UPSTREAM_COMMIT,
        "top_cell": MASTER_NAME,
        "master_file": str(MASTER_FILE.relative_to(ROOT)),
        "layer_203_file": str(L203_FILE.relative_to(ROOT)),
        "layer_204_file": str(L204_FILE.relative_to(ROOT)),
        "user_cell_um": [user_width_um, user_height_um],
        "manufacturing_grid_nm": 1,
        "cross_section": "strip_1550nm",
        "wavelength_nm": 1550,
        "polarization": "TE",
        "waveguide_width_um": width_um,
        "grating_core_overlap_um": grating_overlap,
        "device_row_pitch_um": row_pitch,
        "device_row_pitch_is_fibre_array_pitch": False,
        "devices_per_angle": len(radii) * repeats,
        "device_count": len(devices),
        "grating_coupler_instance_count": 2 * len(devices),
        "bend_radii_um": radii,
        "bend_angles_deg": angles,
        "repeats_per_radius_angle": repeats,
        "input_grating_port_x_um_by_angle_deg": layout["input_grating_port_x_um_by_angle_deg"],
        "path_configurations": layout["path_configurations"],
        "official_grating_component": {
            "name": GC_NAME,
            "gds_source": gc_source,
            "yaml_source": yaml_source,
            "source_polygon_counts": gc_polygon_counts,
            "optical_port": "o1",
            "fibre_port": "vertical_1",
            "fibre_port_center_um": [float(value) for value in fibre["center"]],
            "fibre_port_coupling_angle_cladding_deg": float(fibre["coupling_angle_cladding"]),
            "external_fibre_stage_angle_deg": None,
            "geometry_policy": "Pinned official GDS instantiated unchanged.",
        },
        "devices": devices,
        "polygon_counts": {
            "layer_203_0": l203_count,
            "layer_204_0": l204_count,
            "layer_99_0": len([polygon for polygon in all_polygons if polygon.layer == 99 and polygon.datatype == 0]),
        },
        "minimum_unrelated_waveguide_edge_spacing_um": minimum_path_spacing,
        "measurement_reference": {
            "source": "Matched user-supplied cutback regression for the same run/die/wavelength/polarization/temperature/calibration group.",
            "fit_model": "IL_straight(L) = cutback_intercept_dB + propagation_loss_dB_per_cm * L_cm",
            "excess_loss_per_bend": "(measured_bend_IL - fitted_straight_IL_at_actual_bend_path_length) / bend_count",
            "both_gc_orientations_match_cutback": True,
            "grating_core_overlap_um": grating_overlap,
            "reported_path_length_excludes_overlap_inside_grating_core": True,
            "physical_measurements_present": False,
        },
        "sha256": {
            "master": hashlib.sha256(MASTER_FILE.read_bytes()).hexdigest(),
            "layer_203": hashlib.sha256(L203_FILE.read_bytes()).hexdigest(),
            "layer_204": hashlib.sha256(L204_FILE.read_bytes()).hexdigest(),
        },
        "open_release_blockers": [
            "Candidate geometry requires engineering and CORNERSTONE review; it is not foundry-approved.",
            "The official grating component is unchanged, but external fibre-stage angle and package configuration remain unconfirmed.",
            "The coupon is intended for individual two-fibre probing; the device row pitch is not a fibre-array pitch.",
            "Bend excess loss can be calculated only against matched cutback data from the same measurement context.",
            "No physical bend measurements, full foundry DRC or fabrication approval are represented.",
        ],
    }
    MANIFEST_FILE.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    manifest = build()
    print("CORNERSTONE SiN300 paired-bend test coupon generated.")
    print(f"Master: {manifest['master_file']}")
    print(f"Devices: {manifest['device_count']}; official grating instances: {manifest['grating_coupler_instance_count']}")
    print(f"Layer 203 polygons: {manifest['polygon_counts']['layer_203_0']}")
    print(f"Layer 204 polygons: {manifest['polygon_counts']['layer_204_0']}")
    print("Status: candidate only; individual probing and foundry review remain required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
