#!/usr/bin/env python3
"""Generate the shared illustrative pre-PDK GDS layout."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import gdstk
import yaml


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "baseline_params.yaml"
GDS_DIR = ROOT / "gds"


def load_config() -> dict:
    with CONFIG.open("r", encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)["initial_layout_baseline"]
    gds_cfg = cfg.setdefault("gds_layout", {})
    gds_cfg.setdefault("electrode_gap_um", 1.5)
    gds_cfg.setdefault("taper_tip_width_um", 0.15)
    gds_cfg.setdefault("taper_length_um", 50.0)
    fusion = cfg.get("fusion_coupler")
    if fusion is None:
        legacy = cfg.setdefault("fusion_coupon", {})
        fusion = {
            "gap_um": float(legacy.get("fusion_coupler_gap_um", 0.5)),
            "length_um": float(legacy.get("fusion_coupler_length_um", 20.0)),
            "waveguide_width_um": float(legacy.get("fusion_waveguide_width_um", 0.8)),
        }
    return cfg


def add_rectangle(cell: gdstk.Cell, box: tuple[float, float, float, float],
                  layer: int, datatype: int = 0) -> gdstk.Polygon:
    polygon = gdstk.rectangle((box[0], box[1]), (box[2], box[3]),
                              layer=layer, datatype=datatype)
    cell.add(polygon)
    return polygon


def add_annulus(cell: gdstk.Cell, cx: float, cy: float,
                outer_radius: float, inner_radius: float) -> list[gdstk.Polygon]:
    outer = gdstk.ellipse((cx, cy), (outer_radius, outer_radius), tolerance=1e-3)
    inner = gdstk.ellipse((cx, cy), (inner_radius, inner_radius), tolerance=1e-3)
    pieces = gdstk.boolean([outer], [inner], "not", precision=1e-9)
    for piece in pieces:
        piece.layer = 2
        piece.datatype = 0
    cell.add(*pieces)
    return pieces


def ribbon_polygon(centerline: list[tuple[float, float]], width: float,
                   layer: int = 2) -> gdstk.Polygon:
    left = []
    right = []
    half = width / 2.0
    for i, (x, y) in enumerate(centerline):
        if i == 0:
            dx = centerline[1][0] - x
            dy = centerline[1][1] - y
        elif i == len(centerline) - 1:
            dx = x - centerline[i - 1][0]
            dy = y - centerline[i - 1][1]
        else:
            dx = centerline[i + 1][0] - centerline[i - 1][0]
            dy = centerline[i + 1][1] - centerline[i - 1][1]
        length = math.hypot(dx, dy)
        nx, ny = -dy / length, dx / length
        left.append((x + nx * half, y + ny * half))
        right.append((x - nx * half, y - ny * half))
    return gdstk.Polygon(left + list(reversed(right)), layer=layer, datatype=0)


def build(output_dir: Path) -> dict:
    cfg = load_config()
    footprint = cfg["buffer_footprint"]
    crow = cfg["sin_crow_bus_geometry"]
    gds_cfg = cfg["gds_layout"]
    fusion_cfg = cfg.get("fusion_coupler")
    if fusion_cfg is None:
        legacy = cfg["fusion_coupon"]
        fusion_cfg = {
            "gap_um": legacy["fusion_coupler_gap_um"],
            "length_um": legacy["fusion_coupler_length_um"],
            "waveguide_width_um": legacy["fusion_waveguide_width_um"],
        }

    width = float(footprint["width_um"])
    height = float(footprint["height_um"])
    cx, cy = width / 2.0, height / 2.0
    ring_count = int(crow["ring_count"])
    ring_radius = float(crow["ring_radius_um"])
    pitch = float(crow["ring_center_pitch_um"])
    wg_width = float(crow["waveguide_width_um"])
    ring_gap = float(crow["ring_to_ring_edge_gap_um"])
    bus_gap = float(crow["bus_to_ring_edge_gap_um"])
    outer_radius = ring_radius + wg_width / 2.0
    inner_radius = ring_radius - wg_width / 2.0
    electrode_gap = float(gds_cfg["electrode_gap_um"])
    tip_width = float(gds_cfg["taper_tip_width_um"])
    taper_length = float(gds_cfg["taper_length_um"])
    fusion_gap = float(fusion_cfg["gap_um"])
    fusion_length = float(fusion_cfg["length_um"])
    fusion_width = float(fusion_cfg["waveguide_width_um"])

    if abs(pitch - (2.0 * outer_radius + ring_gap)) > 1e-6:
        raise ValueError("Ring pitch, outer radius, and ring gap are inconsistent.")

    lib = gdstk.Library("PHOTONIC_UNIT_CELL", unit=1e-6, precision=1e-9)
    top = lib.new_cell("MONOLITHIC_1550NM_UNIT_CELL")
    sio2 = lib.new_cell("L1_SIO2_BUFFER")
    optical = lib.new_cell("CROW_LEGACY_FALSIFIED")
    tfln = lib.new_cell("L3_TFLN_ACTIVE")
    electrodes = lib.new_cell("L4_RF_ELECTRODES")
    fusion = lib.new_cell("TYPE1_FUSION_COUPON")
    labels = lib.new_cell("L10_LABELS")

    add_rectangle(sio2, (0.0, 0.0, width, height), 1)
    for x in (8.0, width - 8.0):
        add_rectangle(sio2, (x - 0.5, 0.0, x + 0.5, height), 1)
    for y in (8.0, height - 8.0):
        add_rectangle(sio2, (0.0, y - 0.5, width, y + 0.5), 1)

    first_x = cx - (ring_count - 1) * pitch / 2.0
    ring_centers = [(first_x + i * pitch, cy) for i in range(ring_count)]
    for ring_x, ring_y in ring_centers:
        add_annulus(optical, ring_x, ring_y, outer_radius, inner_radius)

    bus_offset = outer_radius + bus_gap + wg_width / 2.0
    bus_y = (cy + bus_offset, cy - bus_offset)
    for y in bus_y:
        # Left inverse taper: tip width at x=0 to waveguide width at x=taper_length.
        optical.add(gdstk.Polygon([(0.0, y - tip_width / 2.0),
                                   (taper_length, y - wg_width / 2.0),
                                   (taper_length, y + wg_width / 2.0),
                                   (0.0, y + tip_width / 2.0)], layer=2, datatype=0))
        optical.add(gdstk.rectangle((taper_length, y - wg_width / 2.0),
                                    (width - taper_length, y + wg_width / 2.0),
                                    layer=2, datatype=0))
        optical.add(gdstk.Polygon([(width - taper_length, y - wg_width / 2.0),
                                   (width, y - tip_width / 2.0),
                                   (width, y + tip_width / 2.0),
                                   (width - taper_length, y + wg_width / 2.0)],
                                  layer=2, datatype=0))

    # Compact loss spiral: 2.5 turns, centered in clear lower-left die area.
    spiral_center = tuple(float(v) for v in gds_cfg["spiral_center_um"])
    spiral_turns = float(gds_cfg["spiral_turns"])
    r_min = float(gds_cfg["spiral_r_min_um"])
    r_max = float(gds_cfg["spiral_r_max_um"])
    spiral_points = []
    samples = 721
    for i in range(samples):
        t = i / (samples - 1)
        angle = 2.0 * math.pi * spiral_turns * t
        radius = r_min + (r_max - r_min) * t
        spiral_points.append((spiral_center[0] + radius * math.cos(angle),
                              spiral_center[1] + radius * math.sin(angle)))
    optical.add(ribbon_polygon(spiral_points, wg_width, 2))

    # Continuous bonded TFLN film placeholder over the complete CROW.
    tfln_margin = 2.0
    tfln_box = (ring_centers[0][0] - outer_radius - tfln_margin,
                cy - outer_radius - tfln_margin,
                ring_centers[-1][0] + outer_radius + tfln_margin,
                cy + outer_radius + tfln_margin)
    add_rectangle(tfln, tfln_box, 3)

    # Local per-ring electrode pairs.  Rails sit outside the TFLN film and
    # optical buses; pads remain local so no lead can cross the optics.
    rail_width = 2.0
    rail_y = (cy - (outer_radius + tfln_margin + rail_width),
              cy + (outer_radius + tfln_margin + rail_width))
    rail_y = (rail_y[0] - rail_width / 2.0, rail_y[1] + rail_width / 2.0)
    rail_y = (109.5, 140.5)
    for ring_x, ring_y in ring_centers:
        for y in rail_y:
            add_rectangle(electrodes,
                          (ring_x - 7.5, y - rail_width / 2.0,
                           ring_x + 7.5, y + rail_width / 2.0), 4)
            add_rectangle(electrodes,
                          (ring_x - 4.0, y - 3.0,
                           ring_x + 4.0, y + 3.0), 4)

    # 4-port, all-optical type-I fusion coupon.
    # The 20 um coupling length is a placeholder; the real coupling length
    # for a 50:50 split must come from a supermode FDTD or SAX calculation
    # once the foundry stack is known.
    coupler_x0 = 355.0
    coupler_x1 = coupler_x0 + fusion_length
    output_x = 455.0
    y_lo = 36.75
    y_hi = y_lo + fusion_width + fusion_gap

    fusion.add(gdstk.Polygon([(300.0, 30.0), (coupler_x0, y_lo),
                              (coupler_x0, y_lo + fusion_width),
                              (300.0, 30.8)], layer=2, datatype=0))
    fusion.add(gdstk.Polygon([(300.0, 42.0), (coupler_x0, y_hi),
                              (coupler_x0, y_hi + fusion_width),
                              (300.0, 42.8)], layer=2, datatype=0))
    fusion.add(gdstk.rectangle((coupler_x0, y_lo),
                               (coupler_x1, y_lo + fusion_width), layer=2, datatype=0))
    fusion.add(gdstk.rectangle((coupler_x0, y_hi),
                               (coupler_x1, y_hi + fusion_width), layer=2, datatype=0))
    fusion.add(gdstk.Polygon([(coupler_x1, y_lo), (output_x, 28.0),
                              (output_x, 28.8), (coupler_x1, y_lo + fusion_width)],
                             layer=2, datatype=0))
    fusion.add(gdstk.Polygon([(coupler_x1, y_hi), (output_x, 47.0),
                              (output_x, 47.8),
                              (coupler_x1, y_hi + fusion_width)],
                             layer=2, datatype=0))
    fusion.add(gdstk.Label("TYPE1_FUSION_COUPON", (300.0, 52.0), layer=10, texttype=0))
    fusion.add(gdstk.Label("SNSPD_OUT_1", (455.0, 28.0), layer=10, texttype=0))
    fusion.add(gdstk.Label("SNSPD_OUT_2", (455.0, 47.0), layer=10, texttype=0))

    labels.add(gdstk.Label("MONOLITHIC_1550NM_UNIT_CELL", (8.0, 238.0), layer=10, texttype=0))
    labels.add(gdstk.Label("DIE_ID PMF-PRE-PDK-001", (8.0, 232.0), layer=10, texttype=0))
    labels.add(gdstk.Label("CROW_LEGACY_FALSIFIED", (first_x - 20.0, cy + 15.0), layer=10, texttype=0))
    labels.add(gdstk.Label("L1 SiO2 | L2 Si3N4 | L3 TFLN | L4 RF | L10 LABEL",
                           (8.0, 226.0), layer=10, texttype=0))

    top.add(gdstk.Reference(sio2))
    top.add(gdstk.Reference(optical))
    top.add(gdstk.Reference(tfln))
    top.add(gdstk.Reference(electrodes))
    top.add(gdstk.Reference(fusion))
    top.add(gdstk.Reference(labels))

    output_dir.mkdir(parents=True, exist_ok=True)
    lib.write_gds(output_dir / "monolithic_1550nm_unit_cell.gds")

    # Per-layer GDS files are exact extracts of every polygon on that layer
    # in the monolithic library.
    for layer_name, filename in (
        (1, "layer1_sio2_buffer.gds"),
        (2, "layer2_sin_crow_bus.gds"),
        (3, "layer3_tfln_active_logic.gds"),
        (4, "layer4_rf_electrodes.gds"),
    ):
        extract = gdstk.Library(f"LAYER_{layer_name}", unit=1e-6, precision=1e-9)
        cell = extract.new_cell(f"L{layer_name}")
        for source in lib.cells:
            cell.add(*[polygon.copy() for polygon in source.polygons
                       if polygon.layer == layer_name and polygon.datatype == 0])
        extract.write_gds(output_dir / filename)

    return {
        "ring_count": ring_count,
        "ring_pitch_um": pitch,
        "ring_outer_radius_um": outer_radius,
        "ring_ring_gap_um": pitch - 2.0 * outer_radius,
        "bus_ring_gap_um": bus_gap,
        "electrode_gap_um": electrode_gap,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=GDS_DIR)
    args = parser.parse_args()
    report = build(args.output_dir.resolve())
    print("Pre-PDK exploratory GDS generated")
    for key, value in report.items():
        print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
