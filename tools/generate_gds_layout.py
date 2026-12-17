#!/usr/bin/env python3
"""Generate a shared, illustrative pre-PDK GDS layout.

This is a planar exploratory coupon, not a foundry-DRC/LVS-qualified mask.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import gdstk
import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BASELINE = PROJECT_ROOT / "config" / "baseline_params.yaml"
GDS_DIR = PROJECT_ROOT / "gds"


def load_config() -> dict:
    with BASELINE.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    baseline = data["initial_layout_baseline"]
    baseline["ring_count"] = 6
    baseline["sin_crow_bus_geometry"]["ring_count"] = 6
    baseline["sin_crow_bus_geometry"]["ring_center_pitch_um"] = 21.3
    baseline["sin_crow_bus_geometry"]["ring_to_ring_edge_gap_um"] = 0.5
    return baseline


def rectangle(lib: gdstk.Library, cell: gdstk.Cell, box: tuple[float, float, float, float],
              layer: int, datatype: int = 0) -> gdstk.Polygon:
    polygon = gdstk.rectangle((box[0], box[1]), (box[2], box[3]), layer=layer, datatype=datatype)
    cell.add(polygon)
    return polygon


def annulus(lib: gdstk.Library, cell: gdstk.Cell, cx: float, cy: float,
            outer_radius: float, inner_radius: float, layer: int = 2) -> list[gdstk.Polygon]:
    outer = gdstk.ellipse((cx, cy), (outer_radius, outer_radius), tolerance=1e-4, layer=layer)
    inner = gdstk.ellipse((cx, cy), (inner_radius, inner_radius), tolerance=1e-4, layer=layer)
    cut = gdstk.boolean([outer], [inner], "not", precision=1e-9)
    cell.add(*cut)
    return cut


def build_layout(output_dir: Path) -> dict:
    cfg = load_config()
    footprint = cfg["buffer_footprint"]
    crow = cfg["sin_crow_bus_geometry"]
    tfln = cfg["tfln_active_logic_geometry"]
    rf = cfg["rf_electrode_geometry"]

    width = float(footprint["width_um"])
    height = float(footprint["height_um"])
    cx = width / 2.0
    cy = height / 2.0
    ring_count = int(crow["ring_count"])
    radius = float(crow["ring_radius_um"])
    pitch = float(crow["ring_center_pitch_um"])
    wg_width = float(crow["waveguide_width_um"])
    ring_gap = float(crow["ring_to_ring_edge_gap_um"])
    bus_gap = float(crow["bus_to_ring_edge_gap_um"])
    outer_radius = radius + wg_width / 2.0
    inner_radius = radius - wg_width / 2.0
    bus_y = [cy + outer_radius + bus_gap + wg_width / 2.0,
             cy - outer_radius - bus_gap - wg_width / 2.0]

    if abs(pitch - (2.0 * outer_radius + ring_gap)) > 1e-6:
        raise ValueError("Ring pitch must satisfy 2*outer_radius + ring_gap.")

    lib = gdstk.Library("PHOTONIC_UNIT_CELL", unit=1e-6, precision=1e-9)
    top = lib.new_cell("MONOLITHIC_1550NM_UNIT_CELL")
    sio2 = lib.new_cell("L1_SIO2_BUFFER")
    optical = lib.new_cell("CROW_LEGACY_FALSIFIED")
    active = lib.new_cell("L3_TFLN_ACTIVE")
    electrodes = lib.new_cell("L4_RF_ELECTRODES")
    fusion = lib.new_cell("TYPE1_FUSION_COUPON")
    labels = lib.new_cell("L10_LABELS")

    # Layer 1: footprint, dicing lanes, and seal-ring outline placeholders.
    rectangle(lib, sio2, (0.0, 0.0, width, height), 1)
    for x in (8.0, width - 8.0):
        rectangle(lib, sio2, (x - 0.5, 0.0, x + 0.5, height), 1)
    for y in (8.0, height - 8.0):
        rectangle(lib, sio2, (0.0, y - 0.5, width, y + 0.5), 1)

    # Legacy CROW: valid annuli from boolean subtraction, no seam closure.
    first_x = cx - (ring_count - 1) * pitch / 2.0
    ring_centers = [(first_x + i * pitch, cy) for i in range(ring_count)]
    for ring_x, ring_y in ring_centers:
        annulus(lib, optical, ring_x, ring_y, outer_radius, inner_radius, 2)

    # Two straight buses with placeholder inverse tapers at both die edges.
    for y in bus_y:
        optical.add(gdstk.rectangle((0.0, y - wg_width / 2.0),
                                    (width, y + wg_width / 2.0), layer=2))
        optical.add(gdstk.Polygon([(-1.0, y - 0.075), (49.0, y - wg_width / 2.0),
                                   (49.0, y + wg_width / 2.0), (-1.0, y + 0.075)],
                                  layer=2))
        optical.add(gdstk.Polygon([(451.0, y - wg_width / 2.0), (501.0, y - 0.075),
                                   (501.0, y + 0.075), (451.0, y + wg_width / 2.0)],
                                  layer=2))

    # Loss spiral placeholder.
    spiral_points = []
    for i in range(361):
        angle = math.radians(i)
        r = 18.0 + i * 0.025
        spiral_points.append((cx + r * math.cos(angle) - 235.0, 38.0 + r * math.sin(angle)))
    optical.add(gdstk.FlexPath(spiral_points, wg_width, layer=2, datatype=0))

    # TFLN windows: 16 x 16 um centered on every ring.
    tfln_width = float(tfln["region_width_um"])
    tfln_height = float(tfln["region_height_um"])
    for ring_x, ring_y in ring_centers:
        rectangle(lib, active, (ring_x - tfln_width / 2.0, ring_y - tfln_height / 2.0,
                                ring_x + tfln_width / 2.0, ring_y + tfln_height / 2.0),
                  int(tfln["gds_layer"]), int(tfln["gds_datatype"]))

    # RF electrodes: a configurable few-micron pair straddling the centered TFLN/ring waveguide.
    electrode_gap = 1.5
    rail_width = 2.0
    rail_y_positions = (cy - electrode_gap - rail_width / 2.0,
                        cy + electrode_gap + rail_width / 2.0)
    for ring_x, ring_y in ring_centers:
        for rail_y in rail_y_positions:
            rectangle(lib, electrodes,
                      (ring_x - 7.5, rail_y - rail_width / 2.0,
                       ring_x + 7.5, rail_y + rail_width / 2.0), 4)

    # A conservative routing/pad placeholder on layer 4, unique.
    for rail_y in rail_y_positions:
        rectangle(lib, electrodes, (20.0, rail_y - rail_width / 2.0,
                                    480.0, rail_y + rail_width / 2.0), 4)
        rectangle(lib, electrodes, (20.0, rail_y - 6.0, 32.0, rail_y + 6.0), 4)
        rectangle(lib, electrodes, (468.0, rail_y - 6.0, 480.0, rail_y + 6.0), 4)

    # Post-pivot 2x2 fusion coupon.
    fx0, fy0 = 355.0, 25.0
    rectangle(lib, fusion, (fx0, fy0, fx0 + 16.0, fy0 + 1.0), 2)
    rectangle(lib, fusion, (fx0, fy0 + 8.0, fx0 + 16.0, fy0 + 9.0), 2)
    rectangle(lib, fusion, (fx0 + 16.0, fy0 + 3.5, fx0 + 22.0, fy0 + 5.5), 2)
    rectangle(lib, fusion, (fx0 + 22.0, fy0 + 3.5, fx0 + 38.0, fy0 + 4.5), 2)
    rectangle(lib, fusion, (fx0 + 22.0, fy0 + 5.5, fx0 + 38.0, fy0 + 6.5), 2)
    rectangle(lib, fusion, (fx0 + 38.0, fy0 + 3.5, fx0 + 54.0, fy0 + 5.5), 2)
    fusion.add(gdstk.Label("TYPE1_FUSION_COUPON", (fx0, fy0 + 14.0), layer=10))
    fusion.add(gdstk.Label("SNSPD_OUT_1", (fx0 + 54.0, fy0 + 3.5), layer=10))
    fusion.add(gdstk.Label("SNSPD_OUT_2", (fx0 + 54.0, fy0 + 6.5), layer=10))

    # Text labels.
    labels.add(gdstk.Label("MONOLITHIC_1550NM_UNIT_CELL", (8.0, 238.0), layer=10))
    labels.add(gdstk.Label("DIE_ID PMF-PRE-PDK-001", (8.0, 232.0), layer=10))
    labels.add(gdstk.Label("CROW_LEGACY_FALSIFIED", (first_x - 20.0, cy + 15.0), layer=10))
    labels.add(gdstk.Label("L1 SiO2 | L2 Si3N4 | L3 TFLN | L4 RF | L10 LABEL", (8.0, 226.0), layer=10))

    top.add(gdstk.Reference(sio2))
    top.add(gdstk.Reference(optical))
    top.add(gdstk.Reference(active))
    top.add(gdstk.Reference(electrodes))
    top.add(gdstk.Reference(fusion))
    top.add(gdstk.Reference(labels))

    output_dir.mkdir(parents=True, exist_ok=True)
    monolithic = output_dir / "monolithic_1550nm_unit_cell.gds"
    lib.write_gds(monolithic)

    # Exact per-layer extracts.
    for layer_name, source, layer in (
        ("layer1_sio2_buffer.gds", sio2, 1),
        ("layer2_sin_crow_bus.gds", optical, 2),
        ("layer3_tfln_active_logic.gds", active, 3),
        ("layer4_rf_electrodes.gds", electrodes, 4),
    ):
        extract = gdstk.Library(f"EXTRACT_L{layer}", unit=1e-6, precision=1e-9)
        extract_cell = extract.new_cell(source.name)
        extract_cell.add(*[p for p in source.polygons if p.layer == layer])
        extract.write_gds(output_dir / layer_name)

    return {
        "ring_count": ring_count,
        "ring_pitch_um": pitch,
        "ring_outer_radius_um": outer_radius,
        "ring_ring_gap_um": pitch - 2.0 * outer_radius,
        "bus_ring_gap_um": bus_gap,
        "electrode_tfln_waveguide_gap_um": electrode_gap,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=GDS_DIR)
    args = parser.parse_args()
    report = build_layout(args.output_dir.resolve())
    print("Pre-PDK exploratory GDS generated")
    for key, value in report.items():
        print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
