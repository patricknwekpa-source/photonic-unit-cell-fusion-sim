"""Write an illustrative four-ring Si3N4 CROW and bus on GDS layer 2/0 only."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import math
from pathlib import Path
import sys

import klayout.db as kdb
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config.project_status import print_status, status_report


def _dbu_coordinate(value_um: float, dbu_um: float) -> int:
    """Convert microns to the nearest integer GDS database unit."""
    scaled = Decimal(str(value_um)) / Decimal(str(dbu_um))
    return int(scaled.to_integral_value(rounding=ROUND_HALF_UP))


def _circle_points(
    center_x_um: float,
    center_y_um: float,
    radius_um: float,
    vertex_count: int,
    dbu_um: float,
    *,
    clockwise: bool,
) -> list[kdb.Point]:
    direction = -1.0 if clockwise else 1.0
    return [
        kdb.Point(
            _dbu_coordinate(
                center_x_um
                + radius_um * math.cos(direction * 2.0 * math.pi * index / vertex_count),
                dbu_um,
            ),
            _dbu_coordinate(
                center_y_um
                + radius_um * math.sin(direction * 2.0 * math.pi * index / vertex_count),
                dbu_um,
            ),
        )
        for index in range(vertex_count)
    ]


def generate_gds() -> Path:
    config_path = PROJECT_ROOT / "config" / "baseline_params.yaml"
    with config_path.open("r", encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)

    baseline = config["initial_layout_baseline"]
    footprint = baseline["buffer_footprint"]
    geometry = baseline["sin_crow_bus_geometry"]
    ring_count = int(geometry["ring_count"])
    if ring_count != int(baseline["ring_count"]):
        raise ValueError("Layer 2 ring count does not match the initial layout baseline.")

    x_origin_um, y_origin_um = (float(value) for value in baseline["origin_um"])
    footprint_width_um = float(footprint["width_um"])
    footprint_height_um = float(footprint["height_um"])
    radius_um = float(geometry["ring_radius_um"])
    pitch_um = float(geometry["ring_center_pitch_um"])
    waveguide_width_um = float(geometry["waveguide_width_um"])
    ring_gap_um = float(geometry["ring_to_ring_edge_gap_um"])
    bus_gap_um = float(geometry["bus_to_ring_edge_gap_um"])
    bus_length_um = float(geometry["bus_length_um"])
    vertex_count = int(geometry["circle_vertices"])
    dbu_um = float(baseline["gds_database_unit_um"])

    if min(
        footprint_width_um,
        footprint_height_um,
        radius_um,
        pitch_um,
        waveguide_width_um,
        bus_length_um,
        dbu_um,
    ) <= 0.0:
        raise ValueError("Footprint and layer geometry values must be positive.")
    if ring_gap_um < 0.0 or bus_gap_um < 0.0:
        raise ValueError("Ring and bus clearance values must be non-negative.")
    if vertex_count < 32:
        raise ValueError("Use at least 32 vertices per ring for this visual layout.")
    if pitch_um < 2.0 * radius_um + waveguide_width_um + ring_gap_um:
        raise ValueError("Adjacent ring waveguide outlines would overlap.")
    if bus_length_um > footprint_width_um:
        raise ValueError("Bus length exceeds the configured buffer footprint.")

    center_x_um = x_origin_um + footprint_width_um / 2.0
    center_y_um = y_origin_um + footprint_height_um / 2.0
    first_ring_x_um = center_x_um - (ring_count - 1) * pitch_um / 2.0
    ring_outer_radius_um = radius_um + waveguide_width_um / 2.0
    bus_center_offset_um = (
        radius_um + waveguide_width_um + bus_gap_um
    )
    bus_min_x_um = center_x_um - bus_length_um / 2.0
    bus_max_x_um = center_x_um + bus_length_um / 2.0
    bus_min_y_um = center_y_um - bus_center_offset_um - waveguide_width_um / 2.0
    bus_max_y_um = center_y_um + bus_center_offset_um + waveguide_width_um / 2.0
    layout_min_x_um = first_ring_x_um - ring_outer_radius_um
    layout_max_x_um = first_ring_x_um + (ring_count - 1) * pitch_um + ring_outer_radius_um
    layout_min_y_um = min(center_y_um - ring_outer_radius_um, bus_min_y_um)
    layout_max_y_um = max(center_y_um + ring_outer_radius_um, bus_max_y_um)
    if (
        layout_min_x_um < x_origin_um
        or layout_max_x_um > x_origin_um + footprint_width_um
        or layout_min_y_um < y_origin_um
        or layout_max_y_um > y_origin_um + footprint_height_um
    ):
        raise ValueError("Configured Si3N4 geometry falls outside the buffer footprint.")

    layout = kdb.Layout()
    layout.dbu = dbu_um
    cell = layout.create_cell("LAYER2_SIN_CROW_BUS")
    layer_index = layout.layer(
        int(geometry["gds_layer"]),
        int(geometry["gds_datatype"]),
    )

    inner_radius_um = radius_um - waveguide_width_um / 2.0
    if inner_radius_um <= 0.0:
        raise ValueError("Waveguide width must be less than the ring diameter.")
    for ring_index in range(ring_count):
        ring_x_um = first_ring_x_um + ring_index * pitch_um
        ring = kdb.Polygon(
            _circle_points(
                ring_x_um,
                center_y_um,
                ring_outer_radius_um,
                vertex_count,
                dbu_um,
                clockwise=False,
            )
        )
        ring.insert_hole(
            _circle_points(
                ring_x_um,
                center_y_um,
                inner_radius_um,
                vertex_count,
                dbu_um,
                clockwise=True,
            )
        )
        cell.shapes(layer_index).insert(ring)

    bus_half_width_um = waveguide_width_um / 2.0
    for bus_center_y_um in (
        center_y_um - bus_center_offset_um,
        center_y_um + bus_center_offset_um,
    ):
        cell.shapes(layer_index).insert(
            kdb.Box(
                _dbu_coordinate(bus_min_x_um, dbu_um),
                _dbu_coordinate(bus_center_y_um - bus_half_width_um, dbu_um),
                _dbu_coordinate(bus_max_x_um, dbu_um),
                _dbu_coordinate(bus_center_y_um + bus_half_width_um, dbu_um),
            )
        )

    output_path = PROJECT_ROOT / baseline["layer2_gds_output"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    layout.write(str(output_path))

    saved_layout = kdb.Layout()
    saved_layout.read(str(output_path))
    layer_indexes = list(saved_layout.layer_indexes())
    if len(layer_indexes) != 1:
        raise RuntimeError(f"Expected exactly one GDS layer; found {len(layer_indexes)}.")
    saved_layer_index = layer_indexes[0]
    saved_layer_info = saved_layout.get_info(saved_layer_index)
    expected_layer = (
        int(geometry["gds_layer"]),
        int(geometry["gds_datatype"]),
    )
    if (saved_layer_info.layer, saved_layer_info.datatype) != expected_layer:
        raise RuntimeError(
            "GDS layer mismatch: expected 2/0, found "
            f"{saved_layer_info.layer}/{saved_layer_info.datatype}."
        )

    top_cells = list(saved_layout.top_cells())
    if len(top_cells) != 1:
        raise RuntimeError(f"Expected one top cell; found {len(top_cells)}.")
    saved_cell = top_cells[0]
    saved_shapes = list(saved_cell.shapes(saved_layer_index).each())
    if len(saved_shapes) != ring_count + 2:
        raise RuntimeError(
            f"Expected {ring_count} rings and 2 bus shapes; found {len(saved_shapes)} shapes."
        )
    saved_polygons = [shape.polygon for shape in saved_shapes if shape.is_polygon()]
    saved_boxes = [shape.box for shape in saved_shapes if shape.is_box()]
    if len(saved_polygons) != ring_count or len(saved_boxes) != 2:
        raise RuntimeError("Read-back geometry is not four ring polygons plus two bus boxes.")
    expected_ring_area_um2 = (
        vertex_count
        * math.sin(2.0 * math.pi / vertex_count)
        * radius_um
        * waveguide_width_um
    )
    area_tolerance_um2 = max(
        0.01 * expected_ring_area_um2,
        8.0 * dbu_um * (2.0 * math.pi * ring_outer_radius_um),
    )
    if any(
        abs(polygon.area() * dbu_um**2 - expected_ring_area_um2)
        > area_tolerance_um2
        for polygon in saved_polygons
    ):
        raise RuntimeError(
            "Read-back ring polygon area differs from the configured annular guide area."
        )

    print_status(
        status_report(
            [
                f"Wrote and read back {output_path.relative_to(PROJECT_ROOT)}.",
                f"Verified only GDS layer {saved_layer_info.layer}/{saved_layer_info.datatype}, "
                f"with {len(saved_polygons)} annular ring polygons and {len(saved_boxes)} bus shapes.",
                f"All generated geometry is within the illustrative "
                f"{footprint_width_um:g} x {footprint_height_um:g} um footprint.",
            ],
            [
                "No foundry DRC, optical coupling, cross-layer clearance, or fabrication "
                "acceptance target was evaluated.",
            ],
            [
                baseline["status"],
                "Ring radius, pitch, waveguide width, bus length, and clearances are "
                "illustrative geometry assumptions, not verified device dimensions.",
                "This file contains Si3N4 geometry only on 2/0; it does not contain "
                "the SiO2 buffer or any TFLN/electrode layers.",
                "The existing 8-ring SAX simulation and all simulation results are unchanged.",
            ],
        )
    )
    return output_path


if __name__ == "__main__":
    generate_gds()
