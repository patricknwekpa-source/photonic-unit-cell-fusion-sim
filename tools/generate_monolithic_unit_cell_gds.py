#!/usr/bin/env python3
"""Generate a planar monolithic 1550 nm photonic-QPU unit-cell GDSII mask.

The script intentionally produces only top-down mask polygons. It does not
generate CAD projections, side elevations, or 3D geometry. It uses KLayout
because gdsfactory is not required by this repository.

Layer conventions:
  1/0 - SiO2 buffer boundary, alignment fiducials, and edge markers
  2/0 - Si3N4 input/output buses and coupled-ring CROW
  3/0 - TFLN active modulation regions
  4/0 - RF GSG electrodes and contact pads
"""

from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import klayout.db as kdb


@dataclass(frozen=True)
class LayoutConfig:
    """Parameter block for the complete planar unit-cell mask."""

    cell_width_um: float = 500.0
    cell_height_um: float = 250.0
    origin_x_um: float = 0.0
    origin_y_um: float = 0.0
    dbu_um: float = 0.001

    ring_count: int = 6
    ring_radius_um: float = 10.0
    ring_pitch_um: float = 22.5
    waveguide_width_um: float = 0.8
    ring_to_bus_gap_um: float = 0.5
    bus_width_um: float = 0.8
    circle_vertices: int = 128

    tfln_region_width_um: float = 16.0
    tfln_region_height_um: float = 10.0
    tfln_vertical_offset_um: float = 18.0

    electrode_signal_width_um: float = 2.5
    electrode_ground_width_um: float = 3.0
    electrode_gap_um: float = 1.5
    electrode_length_um: float = 150.0
    electrode_row_offset_um: float = 80.0
    pad_pitch_um: float = 20.0
    pad_width_um: float = 12.0
    pad_height_um: float = 12.0
    taper_length_um: float = 12.0

    fiducial_arm_um: float = 18.0
    fiducial_width_um: float = 2.0
    fiducial_inset_um: float = 12.0
    dicing_marker_width_um: float = 1.0
    dicing_marker_length_um: float = 8.0


CFG = LayoutConfig()


def dbu_coordinate(value_um: float) -> int:
    scaled = Decimal(str(value_um)) / Decimal(str(CFG.dbu_um))
    return int(scaled.to_integral_value(rounding=ROUND_HALF_UP))


def um_box(left: float, bottom: float, right: float, top: float) -> kdb.Box:
    return kdb.Box(
        dbu_coordinate(left),
        dbu_coordinate(bottom),
        dbu_coordinate(right),
        dbu_coordinate(top),
    )


def um_polygon(points_um: list[tuple[float, float]]) -> kdb.Polygon:
    return kdb.Polygon(
        [
            kdb.Point(dbu_coordinate(x), dbu_coordinate(y))
            for x, y in points_um
        ]
    )


def circle_points(
    center_x_um: float,
    center_y_um: float,
    radius_um: float,
    clockwise: bool = False,
) -> list[kdb.Point]:
    direction = -1.0 if clockwise else 1.0
    return [
        kdb.Point(
            dbu_coordinate(
                center_x_um
                + radius_um
                * math.cos(direction * 2.0 * math.pi * index / CFG.circle_vertices)
            ),
            dbu_coordinate(
                center_y_um
                + radius_um
                * math.sin(direction * 2.0 * math.pi * index / CFG.circle_vertices)
            ),
        )
        for index in range(CFG.circle_vertices)
    ]


def ribbon_polygon(
    centerline_um: list[tuple[float, float]],
    width_um: float,
) -> kdb.Polygon:
    """Create a smooth ribbon polygon around a sampled centerline."""
    if len(centerline_um) < 2:
        raise ValueError("A ribbon centerline requires at least two points.")

    left: list[tuple[float, float]] = []
    right: list[tuple[float, float]] = []
    half_width = width_um / 2.0

    for index, (x, y) in enumerate(centerline_um):
        if index == 0:
            dx = centerline_um[1][0] - x
            dy = centerline_um[1][1] - y
        elif index == len(centerline_um) - 1:
            dx = x - centerline_um[index - 1][0]
            dy = y - centerline_um[index - 1][1]
        else:
            dx = centerline_um[index + 1][0] - centerline_um[index - 1][0]
            dy = centerline_um[index + 1][1] - centerline_um[index - 1][1]

        length = math.hypot(dx, dy)
        if length <= 1e-9:
            continue
        nx = -dy / length
        ny = dx / length
        left.append((x + nx * half_width, y + ny * half_width))
        right.append((x - nx * half_width, y - ny * half_width))

    if len(left) < 2:
        raise ValueError("Ribbon centerline did not produce enough vertices.")
    return um_polygon(left + list(reversed(right)))


def smooth_s_curve(
    x_start: float,
    x_end: float,
    y_start: float,
    y_end: float,
    points: int = 41,
) -> list[tuple[float, float]]:
    """Generate a monotonic, smooth cubic S-bend centerline."""
    curve: list[tuple[float, float]] = []
    span_x = x_end - x_start
    for index in range(points):
        t = index / (points - 1)
        smooth = 3.0 * t * t - 2.0 * t * t * t
        curve.append((x_start + span_x * t, y_start + (y_end - y_start) * smooth))
    return curve


def add_l_fiducial(
    cell: kdb.Cell,
    layer_index: kdb.LayerInfo,
    origin_x: float,
    origin_y: float,
    horizontal_sign: float,
    vertical_sign: float,
) -> None:
    arm = CFG.fiducial_arm_um
    width = CFG.fiducial_width_um
    horizontal_x_end = origin_x + horizontal_sign * arm
    vertical_y_end = origin_y + vertical_sign * arm

    if horizontal_sign > 0:
        h_left, h_right = origin_x, horizontal_x_end
    else:
        h_left, h_right = horizontal_x_end, origin_x
    if vertical_sign > 0:
        v_bottom, v_top = origin_y, vertical_y_end
    else:
        v_bottom, v_top = vertical_y_end, origin_y

    cell.shapes(layer_index).insert(
        um_box(h_left, origin_y - width / 2.0, h_right, origin_y + width / 2.0)
    )
    cell.shapes(layer_index).insert(
        um_box(origin_x - width / 2.0, v_bottom, origin_x + width / 2.0, v_top)
    )


def chamfered_contact_pad(
    center_x: float,
    center_y: float,
    width: float,
    height: float,
    chamfer: float,
) -> kdb.Polygon:
    left = center_x - width / 2.0
    right = center_x + width / 2.0
    bottom = center_y - height / 2.0
    top = center_y + height / 2.0
    cut = min(chamfer, width / 4.0, height / 4.0)
    return um_polygon(
        [
            (left + cut, bottom),
            (right - cut, bottom),
            (right, bottom + cut),
            (right, top - cut),
            (right - cut, top),
            (left + cut, top),
            (left, top - cut),
            (left, bottom + cut),
        ]
    )


def assert_layout_geometry() -> None:
    if CFG.cell_width_um <= 0 or CFG.cell_height_um <= 0:
        raise AssertionError("Unit-cell dimensions must be positive.")
    if CFG.ring_count < 1:
        raise AssertionError("At least one CROW ring is required.")
    if CFG.ring_radius_um <= CFG.waveguide_width_um:
        raise AssertionError("Ring radius must exceed the waveguide half-width.")
    if CFG.dbu_um <= 0:
        raise AssertionError("Database unit must be positive.")

    ring_outer_radius = CFG.ring_radius_um + CFG.waveguide_width_um / 2.0
    ring_ring_gap = CFG.ring_pitch_um - 2.0 * ring_outer_radius
    if ring_ring_gap < 0.2:
        raise AssertionError(
            f"Ring-ring gap {ring_ring_gap:.3f} um is below the 0.200 um minimum."
        )

    center_x = CFG.origin_x_um + CFG.cell_width_um / 2.0
    center_y = CFG.origin_y_um + CFG.cell_height_um / 2.0
    first_ring_x = center_x - (CFG.ring_count - 1) * CFG.ring_pitch_um / 2.0
    last_ring_x = center_x + (CFG.ring_count - 1) * CFG.ring_pitch_um / 2.0
    if first_ring_x - ring_outer_radius < 10.0:
        raise AssertionError("First ring overlaps the left keepout zone.")
    if last_ring_x + ring_outer_radius > CFG.cell_width_um - 10.0:
        raise AssertionError("Last ring overlaps the right keepout zone.")

    bus_offset = ring_outer_radius + CFG.ring_to_bus_gap_um + CFG.bus_width_um / 2.0
    upper_bus_y = center_y + bus_offset
    lower_bus_y = center_y - bus_offset
    if lower_bus_y - CFG.bus_width_um / 2.0 < 20.0:
        raise AssertionError("Lower bus enters a reserved keepout band.")
    if upper_bus_y + CFG.bus_width_um / 2.0 > CFG.cell_height_um - 20.0:
        raise AssertionError("Upper bus enters a reserved keepout band.")

    upper_tfln_y = center_y + CFG.tfln_vertical_offset_um
    lower_tfln_y = center_y - CFG.tfln_vertical_offset_um
    ring_top = center_y + ring_outer_radius
    ring_bottom = center_y - ring_outer_radius
    if lower_tfln_y + CFG.tfln_region_height_um / 2.0 >= ring_bottom:
        raise AssertionError("Lower TFLN region collides with the ring CROW.")
    if upper_tfln_y - CFG.tfln_region_height_um / 2.0 <= ring_top:
        raise AssertionError("Upper TFLN region collides with the ring CROW.")

    electrode_spacing = CFG.electrode_gap_um
    if electrode_spacing < 1.0:
        raise AssertionError("GSG electrode gap is below the 1.0 um sanity minimum.")


def build_layout(output_path: Path) -> tuple[kdb.Layout, kdb.Cell]:
    layout = kdb.Layout()
    layout.dbu = CFG.dbu_um
    top = layout.create_cell("MONOLITHIC_1550NM_UNIT_CELL")

    layer1 = layout.layer(1, 0)
    layer2 = layout.layer(2, 0)
    layer3 = layout.layer(3, 0)
    layer4 = layout.layer(4, 0)

    substrate = layout.create_cell("L1_SIO2_BUFFER_FIDUCIALS")
    optical = layout.create_cell("L2_SI3N4_BUS_CROW")
    active = layout.create_cell("L3_TFLN_ACTIVE")
    rf = layout.create_cell("L4_RF_GSG_ELECTRODES")

    origin_x = CFG.origin_x_um
    origin_y = CFG.origin_y_um
    right = origin_x + CFG.cell_width_um
    top_y = origin_y + CFG.cell_height_um
    center_x = origin_x + CFG.cell_width_um / 2.0
    center_y = origin_y + CFG.cell_height_um / 2.0

    # Layer 1: exact SiO2 buffer boundary and crisp corner fiducials.
    substrate.shapes(layer1).insert(um_box(origin_x, origin_y, right, top_y))
    inset = CFG.fiducial_inset_um
    add_l_fiducial(substrate, layer1, origin_x + inset, origin_y + inset, 1.0, 1.0)
    add_l_fiducial(substrate, layer1, right - inset, origin_y + inset, -1.0, 1.0)
    add_l_fiducial(substrate, layer1, right - inset, top_y - inset, -1.0, -1.0)
    add_l_fiducial(substrate, layer1, origin_x + inset, top_y - inset, 1.0, -1.0)

    # Four die-edge/dicing marker pairs, kept within the SiO2 layer.
    marker = CFG.dicing_marker_width_um
    marker_length = CFG.dicing_marker_length_um
    for x in (center_x - 12.0, center_x + 12.0):
        substrate.shapes(layer1).insert(
            um_box(x - marker / 2.0, origin_y, x + marker / 2.0, origin_y + marker_length)
        )
        substrate.shapes(layer1).insert(
            um_box(x - marker / 2.0, top_y - marker_length, x + marker / 2.0, top_y)
        )

    # Layer 2: six annular Si3N4 rings and upper/lower smooth coupling buses.
    ring_outer_radius = CFG.ring_radius_um + CFG.waveguide_width_um / 2.0
    ring_inner_radius = CFG.ring_radius_um - CFG.waveguide_width_um / 2.0
    first_ring_x = center_x - (CFG.ring_count - 1) * CFG.ring_pitch_um / 2.0

    ring_centers: list[tuple[float, float]] = []
    for index in range(CFG.ring_count):
        ring_x = first_ring_x + index * CFG.ring_pitch_um
        ring_centers.append((ring_x, center_y))
        ring = kdb.Polygon(
            circle_points(ring_x, center_y, ring_outer_radius, clockwise=False)
        )
        ring.insert_hole(
            circle_points(ring_x, center_y, ring_inner_radius, clockwise=True)
        )
        optical.shapes(layer2).insert(ring)

    bus_offset = ring_outer_radius + CFG.ring_to_bus_gap_um + CFG.bus_width_um / 2.0
    upper_bus_y = center_y + bus_offset
    lower_bus_y = center_y - bus_offset

    upper_centerline = (
        [(origin_x, center_y)]
        + smooth_s_curve(10.0, 70.0, center_y, upper_bus_y, 31)
        + [(ring_centers[-1][0] + 55.0, upper_bus_y)]
        + smooth_s_curve(
            ring_centers[-1][0] + 55.0,
            CFG.cell_width_um - 10.0,
            upper_bus_y,
            center_y,
            31,
        )
        + [(right, center_y)]
    )
    lower_centerline = (
        [(origin_x, center_y)]
        + smooth_s_curve(10.0, 70.0, center_y, lower_bus_y, 31)
        + [(ring_centers[-1][0] + 55.0, lower_bus_y)]
        + smooth_s_curve(
            ring_centers[-1][0] + 55.0,
            CFG.cell_width_um - 10.0,
            lower_bus_y,
            center_y,
            31,
        )
        + [(right, center_y)]
    )
    optical.shapes(layer2).insert(
        ribbon_polygon(upper_centerline, CFG.bus_width_um)
    )
    optical.shapes(layer2).insert(
        ribbon_polygon(lower_centerline, CFG.bus_width_um)
    )

    # Layer 3: six upper/lower TFLN windows aligned to ring centers.
    for ring_x, ring_y in ring_centers:
        del ring_y
        for active_y in (
            center_y - CFG.tfln_vertical_offset_um,
            center_y + CFG.tfln_vertical_offset_um,
        ):
            active.shapes(layer3).insert(
                um_box(
                    ring_x - CFG.tfln_region_width_um / 2.0,
                    active_y - CFG.tfln_region_height_um / 2.0,
                    ring_x + CFG.tfln_region_width_um / 2.0,
                    active_y + CFG.tfln_region_height_um / 2.0,
                )
            )

    # Layer 4: two GSG travelling-wave rail groups and chamfered pad arrays.
    rail_left = center_x - CFG.electrode_length_um / 2.0
    rail_right = center_x + CFG.electrode_length_um / 2.0

    gsg_row_centers = (
        center_y - CFG.electrode_row_offset_um,
        center_y + CFG.electrode_row_offset_um,
    )
    for row_y in gsg_row_centers:
        ground_outer_offset = (
            CFG.electrode_signal_width_um / 2.0
            + CFG.electrode_gap_um
            + CFG.electrode_ground_width_um / 2.0
        )
        rail_y_positions = (
            row_y - ground_outer_offset,
            row_y,
            row_y + ground_outer_offset,
        )
        for rail_index, rail_y in enumerate(rail_y_positions):
            rail_width = (
                CFG.electrode_signal_width_um
                if rail_index == 1
                else CFG.electrode_ground_width_um
            )
            rail_bottom = rail_y - rail_width / 2.0
            rail_top = rail_y + rail_width / 2.0
            rf.shapes(layer4).insert(
                um_box(rail_left, rail_bottom, rail_right, rail_top)
            )

            for pad_x in (
                rail_left - CFG.taper_length_um - CFG.pad_width_um / 2.0,
                rail_right + CFG.taper_length_um + CFG.pad_width_um / 2.0,
            ):
                rf.shapes(layer4).insert(
                    chamfered_contact_pad(
                        pad_x,
                        rail_y,
                        CFG.pad_width_um,
                        CFG.pad_height_um,
                        2.0,
                    )
                )

            taper_bottom = rail_y - rail_width / 2.0
            taper_top = rail_y + rail_width / 2.0
            left_taper = um_polygon(
                [
                    (rail_left - CFG.taper_length_um, row_y - CFG.pad_height_um / 2.0),
                    (rail_left, taper_bottom),
                    (rail_left, taper_top),
                    (rail_left - CFG.taper_length_um, row_y + CFG.pad_height_um / 2.0),
                ]
            )
            right_taper = um_polygon(
                [
                    (rail_right, taper_bottom),
                    (rail_right + CFG.taper_length_um, row_y - CFG.pad_height_um / 2.0),
                    (rail_right + CFG.taper_length_um, row_y + CFG.pad_height_um / 2.0),
                    (rail_right, taper_top),
                ]
            )
            rf.shapes(layer4).insert(left_taper)
            rf.shapes(layer4).insert(right_taper)

    top.insert(kdb.CellInstArray(substrate.cell_index(), kdb.Trans()))
    top.insert(kdb.CellInstArray(optical.cell_index(), kdb.Trans()))
    top.insert(kdb.CellInstArray(active.cell_index(), kdb.Trans()))
    top.insert(kdb.CellInstArray(rf.cell_index(), kdb.Trans()))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    layout.write(str(output_path))
    return layout, top


def verify_saved_layout(layout: kdb.Layout, top: kdb.Cell, output_path: Path) -> dict:
    layer_summaries: dict[str, int] = {}
    expected = {(1, 0), (2, 0), (3, 0), (4, 0)}
    found: set[tuple[int, int]] = set()

    for layer_index in layout.layer_indexes():
        info = layout.get_info(layer_index)
        pair = (info.layer, info.datatype)
        found.add(pair)

        count = 0
        for cell in layout.each_cell():
            count += len(cell.shapes(layer_index))
        layer_summaries[f"{pair[0]}/{pair[1]}"] = count

    if found != expected:
        raise RuntimeError(f"Expected layers {sorted(expected)}, found {sorted(found)}.")

    bbox = top.bbox()
    expected_bbox = um_box(
        CFG.origin_x_um,
        CFG.origin_y_um,
        CFG.origin_x_um + CFG.cell_width_um,
        CFG.origin_y_um + CFG.cell_height_um,
    )
    if bbox != expected_bbox:
        raise RuntimeError(
            f"Top-cell bounding box mismatch: {bbox} != {expected_bbox}"
        )

    # Check ring-ring spacing from the configured pitch and ring outlines.
    ring_outer_radius = CFG.ring_radius_um + CFG.waveguide_width_um / 2.0
    ring_ring_gap = CFG.ring_pitch_um - 2.0 * ring_outer_radius
    bus_offset = ring_outer_radius + CFG.ring_to_bus_gap_um + CFG.bus_width_um / 2.0

    center_x = CFG.origin_x_um + CFG.cell_width_um / 2.0
    center_y = CFG.origin_y_um + CFG.cell_height_um / 2.0
    first_ring_x = center_x - (CFG.ring_count - 1) * CFG.ring_pitch_um / 2.0
    ring_centers = [
        (first_ring_x + index * CFG.ring_pitch_um, center_y)
        for index in range(CFG.ring_count)
    ]

    upper_tfln_y = center_y + CFG.tfln_vertical_offset_um
    lower_tfln_y = center_y - CFG.tfln_vertical_offset_um
    ring_top = center_y + ring_outer_radius
    ring_bottom = center_y - ring_outer_radius
    tfln_ring_vertical_gap = min(
        upper_tfln_y - CFG.tfln_region_height_um / 2.0 - ring_top,
        ring_bottom - (
            lower_tfln_y + CFG.tfln_region_height_um / 2.0
        ),
    )

    # Confirm layer-2 and layer-3 shape boxes do not overlap.
    layer2_index = layout.layer(2, 0)
    layer3_index = layout.layer(3, 0)
    layer2_boxes = [
        shape.bbox()
        for cell in layout.each_cell()
        for shape in cell.shapes(layer2_index).each()
    ]
    layer3_boxes = [
        shape.bbox()
        for cell in layout.each_cell()
        for shape in cell.shapes(layer3_index).each()
    ]
    tfln_ring_collisions = sum(
        1
        for ring_box in layer2_boxes
        for active_box in layer3_boxes
        if ring_box.overlaps(active_box)
    )
    if tfln_ring_collisions:
        raise RuntimeError(
            f"Found {tfln_ring_collisions} TFLN/ring shape-box intersections."
        )

    return {
        "output": str(output_path),
        "dbu_um": CFG.dbu_um,
        "footprint_um": [
            CFG.cell_width_um,
            CFG.cell_height_um,
        ],
        "top_bbox_um": [
            bbox.left * layout.dbu,
            bbox.bottom * layout.dbu,
            bbox.right * layout.dbu,
            bbox.top * layout.dbu,
        ],
        "polygon_counts": layer_summaries,
        "ring_count": CFG.ring_count,
        "ring_pitch_um": CFG.ring_pitch_um,
        "ring_ring_gap_um": ring_ring_gap,
        "ring_outer_radius_um": ring_outer_radius,
        "ring_bus_offset_um": bus_offset,
        "tfln_ring_vertical_gap_um": tfln_ring_vertical_gap,
        "ring_center_x_um": [
            center_x for center_x, _ in ring_centers
        ],
        "gsg_row_y_um": [
            center_y - CFG.electrode_row_offset_um,
            center_y + CFG.electrode_row_offset_um,
        ],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a planar 500 x 250 um photonic-QPU GDSII unit cell."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("gds/monolithic_1550nm_unit_cell.gds"),
        help="Output GDSII path (default: gds/monolithic_1550nm_unit_cell.gds)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = args.output
    if not output_path.is_absolute():
        output_path = (Path.cwd() / output_path).resolve()

    assert_layout_geometry()
    layout, top = build_layout(output_path)
    report = verify_saved_layout(layout, top, output_path)

    print("Monolithic 1550 nm planar GDSII unit cell generated")
    print(f"Output: {report['output']}")
    print(
        "Footprint: "
        f"{report['footprint_um'][0]:.3f} x "
        f"{report['footprint_um'][1]:.3f} um"
    )
    print(
        "Top bounding box (um): "
        f"({report['top_bbox_um'][0]:.3f}, "
        f"{report['top_bbox_um'][1]:.3f}) to "
        f"({report['top_bbox_um'][2]:.3f}, "
        f"{report['top_bbox_um'][3]:.3f})"
    )
    print(f"Database unit: {report['dbu_um']:.3f} um")
    print(f"Layer shape counts: {report['polygon_counts']}")
    print(
        f"Ring count: {report['ring_count']}; "
        f"pitch: {report['ring_pitch_um']:.3f} um; "
        f"ring-ring gap: {report['ring_ring_gap_um']:.3f} um"
    )
    print(
        f"TFLN/ring vertical clearance: "
        f"{report['tfln_ring_vertical_gap_um']:.3f} um"
    )
    print("Programmatic overlap sanity: PASS")
    print("Foundry DRC and fabrication-rule verification: NOT AVAILABLE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
