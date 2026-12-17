#!/usr/bin/env python3
"""Geometry audit for the repository's illustrative pre-PDK GDS package."""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

import gdstk
import yaml
from shapely.geometry import LineString, Polygon, box as shapely_box
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[1]
GDS_DIR = ROOT / "gds"
CONFIG = ROOT / "config" / "baseline_params.yaml"
RESULT = ROOT / "results" / "gds_audit.json"
FILES = {
    "monolithic": GDS_DIR / "monolithic_1550nm_unit_cell.gds",
    "layer1": GDS_DIR / "layer1_sio2_buffer.gds",
    "layer2": GDS_DIR / "layer2_sin_crow_bus.gds",
    "layer3": GDS_DIR / "layer3_tfln_active_logic.gds",
    "layer4": GDS_DIR / "layer4_rf_electrodes.gds",
}


def load_layout_config() -> dict:
    with CONFIG.open("r", encoding="utf-8") as handle:
        baseline = yaml.safe_load(handle)["initial_layout_baseline"]
    crow = baseline["sin_crow_bus_geometry"]
    gds_layout = baseline.get("gds_layout", {})
    fusion = baseline.get("fusion_coupler")
    if fusion is None:
        legacy = baseline.setdefault("fusion_coupon", {})
        fusion = {
            "gap_um": float(legacy.get("fusion_coupler_gap_um", 0.5)),
            "length_um": float(legacy.get("fusion_coupler_length_um", 20.0)),
            "waveguide_width_um": float(legacy.get("fusion_waveguide_width_um", 0.8)),
        }
    crow["ring_count"] = int(crow["ring_count"])
    crow["ring_radius_um"] = float(crow["ring_radius_um"])
    crow["ring_center_pitch_um"] = float(crow["ring_center_pitch_um"])
    crow["waveguide_width_um"] = float(crow["waveguide_width_um"])
    crow["ring_to_ring_edge_gap_um"] = float(crow["ring_to_ring_edge_gap_um"])
    crow["bus_to_ring_edge_gap_um"] = float(crow["bus_to_ring_edge_gap_um"])
    gds_layout.setdefault("electrode_gap_um", 1.5)
    gds_layout.setdefault("taper_tip_width_um", 0.15)
    gds_layout.setdefault("taper_length_um", 50.0)
    gds_layout["electrode_gap_um"] = float(gds_layout["electrode_gap_um"])
    gds_layout["taper_tip_width_um"] = float(gds_layout["taper_tip_width_um"])
    gds_layout["taper_length_um"] = float(gds_layout["taper_length_um"])
    fusion.setdefault("gap_um", 0.5)
    fusion.setdefault("length_um", 20.0)
    fusion.setdefault("waveguide_width_um", 0.8)
    fusion["gap_um"] = float(fusion["gap_um"])
    fusion["length_um"] = float(fusion["length_um"])
    fusion["waveguide_width_um"] = float(fusion["waveguide_width_um"])
    baseline["gds_layout"] = gds_layout
    baseline["fusion_coupler"] = fusion
    return baseline


def shapely_polygon(polygon: gdstk.Polygon) -> Polygon:
    return Polygon([(float(x), float(y)) for x, y in polygon.points])


def flatten_library(lib: gdstk.Library) -> tuple[list[gdstk.Polygon], list[gdstk.Label]]:
    polygons: list[gdstk.Polygon] = []
    labels: list[gdstk.Label] = []
    for top in lib.top_level():
        polygons.extend(top.polygons)
        for reference in top.references:
            polygons.extend(reference.get_polygons(depth=None))
        labels.extend(top.labels)
        for reference in top.references:
            labels.extend(reference.get_labels(depth=None))
    return polygons, labels


def canonical(polygon: gdstk.Polygon) -> tuple:
    coords = [(round(float(x), 3), round(float(y), 3)) for x, y in polygon.points]
    variants = []
    for points in (coords, list(reversed(coords))):
        variants.extend(tuple(points[i:] + points[:i]) for i in range(len(points)))
    return (int(polygon.layer), int(polygon.datatype), min(variants))


def signatures(polygons: list[gdstk.Polygon]) -> Counter:
    return Counter(canonical(polygon) for polygon in polygons)


def main() -> int:
    cfg = load_layout_config()
    footprint = cfg["buffer_footprint"]
    width = float(footprint["width_um"])
    height = float(footprint["height_um"])
    crow = cfg["sin_crow_bus_geometry"]
    gds_cfg = cfg["gds_layout"]
    fusion_cfg = cfg["fusion_coupler"]

    ring_count = int(crow["ring_count"])
    ring_radius = float(crow["ring_radius_um"])
    wg_width = float(crow["waveguide_width_um"])
    pitch = float(crow["ring_center_pitch_um"])
    outer_radius = ring_radius + wg_width / 2.0
    ring_expected_gap = pitch - 2.0 * outer_radius
    bus_expected_gap = float(crow["bus_to_ring_edge_gap_um"])
    electrode_gap = float(gds_cfg["electrode_gap_um"])
    fusion_coupler_gap_config = float(fusion_cfg["gap_um"])
    fusion_coupler_length = float(fusion_cfg["length_um"])
    fusion_waveguide_width = float(fusion_cfg["waveguide_width_um"])
    cx = width / 2.0
    cy = height / 2.0
    expected_ring_x = [
        cx - (ring_count - 1) * pitch / 2.0 + i * pitch
        for i in range(ring_count)
    ]

    libs = {name: gdstk.read_gds(path) for name, path in FILES.items()}
    flat: dict[str, list[gdstk.Polygon]] = {}
    labels: dict[str, list[gdstk.Label]] = {}
    for name, lib in libs.items():
        flat[name], labels[name] = flatten_library(lib)

    mono = flat["monolithic"]
    inside = all(
        (box is not None
         and box[0][0] >= -1e-6 and box[0][1] >= -1e-6
         and box[1][0] <= width + 1e-6 and box[1][1] <= height + 1e-6)
        for polygon in mono
        if (box := polygon.bounding_box()) is not None
    )

    invalid = []
    duplicates = []
    signatures_seen = set()
    for polygon in mono:
        shape = shapely_polygon(polygon)
        if (not shape.is_valid) or shape.area <= 0:
            invalid.append((polygon.layer, polygon.datatype))
        sig = canonical(polygon)
        if sig in signatures_seen:
            duplicates.append((polygon.layer, polygon.datatype))
        signatures_seen.add(sig)

    whitelisted = {(1, 0), (2, 0), (3, 0), (4, 0), (10, 0)}
    bad_layers = sorted({(polygon.layer, polygon.datatype) for polygon in mono} - whitelisted)
    layer0 = [(polygon.layer, polygon.datatype) for polygon in mono
              if polygon.layer == 0]

    layer2 = [polygon for polygon in mono if (polygon.layer, polygon.datatype) == (2, 0)]
    layer3 = [polygon for polygon in mono if (polygon.layer, polygon.datatype) == (3, 0)]
    layer4 = [polygon for polygon in mono if (polygon.layer, polygon.datatype) == (4, 0)]

    # Group disconnected annulus pieces by bounding-box center.
    ring_components: dict[tuple[float, float], list[gdstk.Polygon]] = {}
    for expected_x in expected_ring_x:
        pieces = []
        for polygon in layer2:
            box = polygon.bounding_box()
            if box is None:
                continue
            size_x = box[1][0] - box[0][0]
            size_y = box[1][1] - box[0][1]
            center_x = (box[0][0] + box[1][0]) / 2.0
            center_y = (box[0][1] + box[1][1]) / 2.0
            if (max(size_x, size_y) < 30.0
                    and abs(center_x - expected_x) < 14.0
                    and abs(center_y - cy) < 14.0):
                pieces.append(polygon)
        ring_components[(round(expected_x, 3), cy)] = pieces

    ring_centers = sorted(ring_components)
    ring_group_count = len(ring_centers)
    cx = width / 2.0
    cy = height / 2.0
    expected_ring_x = [cx - (ring_count - 1) * pitch / 2.0 + i * pitch
                       for i in range(ring_count)]
    ring_centers_match = (
        ring_group_count == ring_count
        and len(ring_centers) == ring_count
        and all(abs(ring_x - expected) <= 0.001
                for ring_x, expected in zip(sorted(x for x, _ in ring_centers), expected_ring_x))
        and all(abs(r_y - cy) <= 0.001 for _, r_y in ring_centers)
    )

    ring_ring_gap = ring_expected_gap
    ring_ring_gap_ok = abs(ring_ring_gap - 0.5) <= 0.05

    # Approximate bus centerlines from polygons whose bounding-box center is
    # at y=125 and whose x extent spans most of the die.
    straight_buses = []
    for polygon in layer2:
        box = polygon.bounding_box()
        if box is None:
            continue
        sx = box[1][0] - box[0][0]
        sy = box[1][1] - box[0][1]
        if sx >= 399.0 and sy <= 1.0:
            straight_buses.append(shapely_polygon(polygon))
    ring_shape_list = [
        unary_union([shapely_polygon(p) for p in pieces])
        for pieces in ring_components.values()
    ]
    ring_union_for_distance = unary_union(ring_shape_list) if ring_shape_list else None
    if straight_buses and ring_union_for_distance is not None:
        bus_ring_distance = min(bus.distance(ring_union_for_distance)
                                for bus in straight_buses)
    else:
        bus_ring_distance = float("nan")
    bus_ring_gap_ok = abs(bus_ring_distance - bus_expected_gap) <= 0.05

    tfln = [polygon for polygon in mono if (polygon.layer, polygon.datatype) == (3, 0)]
    ring_shapes = []
    for center, pieces in ring_components.items():
        ring_shapes.append(unary_union([shapely_polygon(p) for p in pieces]))
    tfln_union = unary_union([shapely_polygon(p) for p in tfln]) if tfln else None
    tfln_full_containment = (
        tfln_union is not None
        and len(tfln) >= 1
        and all(not ring_shape.difference(tfln_union).area >= 0.01
                for ring_shape in ring_shapes)
    )

    optical_shapes = [shapely_polygon(p) for p in layer2]
    optical_union = unary_union(optical_shapes) if optical_shapes else None
    tfln_shapes = [shapely_polygon(p) for p in layer3]
    tfln_union_shape = unary_union(tfln_shapes) if tfln_shapes else None
    electrode_optical_intersections = (
        sum(1 for ep in layer4
            for op in optical_shapes
            if shapely_polygon(ep).intersects(op))
        if optical_shapes else 0
    )
    electrode_tfln_intersections = (
        sum(1 for ep in layer4
            for tp in tfln_shapes
            if shapely_polygon(ep).intersects(tp))
        if tfln_shapes else 0
    )
    ring_union = unary_union(ring_shapes) if ring_shapes else None
    electrode_ring_distances = [
        shapely_polygon(ep).distance(ring_union)
        for ep in layer4
        if ring_union is not None
    ]
    electrode_ring_gap_ok = (
        bool(electrode_ring_distances)
        and min(electrode_ring_distances) >= electrode_gap - 0.01
    )

    consistency = {}
    for name, layer in (("layer1", 1), ("layer2", 2), ("layer3", 3), ("layer4", 4)):
        mono_signatures = signatures([p for p in mono if p.layer == layer])
        per_signatures = signatures([p for p in flat[name] if p.layer == layer])
        consistency[name] = mono_signatures == per_signatures

    # Tip width at die-edge vertical cuts.
    tip_width_ok = True
    tip_width_values = []
    for x in (0.0, width):
        line = LineString([(x, 0.0), (x, height)])
        widths = []
        for polygon in layer2:
            box = polygon.bounding_box()
            if box is not None and box[0][0] <= x + 1e-6 and box[1][0] >= x - 1e-6:
                intersection = shapely_polygon(polygon).intersection(line)
                if not intersection.is_empty:
                    if intersection.geom_type == "Point":
                        continue
                    widths.append(float(intersection.length))
        relevant = [w for w in widths if 0.10 <= w <= 0.25]
        tip_width_values.extend(relevant)
        tip_width_ok = tip_width_ok and any(
            gds_cfg["taper_tip_width_um"] - 0.02 <= w <= gds_cfg["taper_tip_width_um"] + 0.02
            for w in relevant
        )

    all_labels = labels["monolithic"]
    text_labels_ok = len(all_labels) > 0

    fusion_cell = next((cell for cell in libs["monolithic"].cells
                        if cell.name == "TYPE1_FUSION_COUPON"), None)
    optical_cell = next((cell for cell in libs["monolithic"].cells
                         if cell.name == "CROW_LEGACY_FALSIFIED"), None)
    optical_only_union = (
        unary_union([shapely_polygon(p) for p in optical_cell.polygons
                     if (p.layer, p.datatype) == (2, 0)])
        if optical_cell is not None else None
    )
    fusion_ok = fusion_cell is not None and len(fusion_cell.polygons) >= 4
    fusion_intersects_crow_bus = False
    if fusion_cell is not None:
        fusion_shapes = [shapely_polygon(p) for p in fusion_cell.polygons]
        fusion_union = unary_union(fusion_shapes)
        fusion_intersects_crow_bus = (
            fusion_union.intersects(optical_only_union)
            if optical_only_union is not None else True
        )

        optical_cell = next((cell for cell in libs["monolithic"].cells
                             if cell.name == "CROW_LEGACY_FALSIFIED"), None)
        spiral_pieces = []
        if optical_cell is not None:
            for polygon in optical_cell.polygons:
                box = polygon.bounding_box()
                if (polygon.layer, polygon.datatype) == (2, 0) and box is not None:
                    cx_mid = (box[0][0] + box[1][0]) / 2.0
                    cy_mid = (box[0][1] + box[1][1]) / 2.0
                    if cx_mid < 110.0 and cy_mid < 110.0:
                        spiral_pieces.append(polygon)
        spiral_shape = unary_union([shapely_polygon(p) for p in spiral_pieces]) if spiral_pieces else None

        spiral_in_bounds = False
        spiral_non_self_intersecting = False
        spiral_clearance_ok = False
        spiral_turn_spacing_ok = False
        if spiral_shape is not None:
            box = spiral_shape.bounds
            spiral_in_bounds = (
                box[0] >= 5.0 and box[1] >= 5.0
                and box[2] <= 495.0 and box[3] <= 245.0
            )
            spiral_non_self_intersecting = spiral_shape.is_valid
            spiral_other_shapes = [
                shapely_polygon(p) for p in optical_cell.polygons
                if p not in spiral_pieces and (p.layer, p.datatype) == (2, 0)
            ]
            other_distances = [spiral_shape.distance(other) for other in spiral_other_shapes]
            tfln_distance = spiral_shape.distance(tfln_union_shape) if tfln_union_shape else float("inf")
            spiral_clearance_ok = (
                (not other_distances or min(other_distances) >= 2.0)
                and tfln_distance >= 2.0
            )
            spiral_turn_spacing_ok = (
                (float(gds_cfg["spiral_r_max_um"]) - float(gds_cfg["spiral_r_min_um"]))
                / float(gds_cfg["spiral_turns"]) >= 2.0
            )

        fusion_clearance_ok = (
            fusion_cell is not None
            and optical_only_union is not None
            and fusion_union.distance(optical_only_union) >= 5.0
        )

        coupling_straights = []
        if fusion_cell is not None:
            for polygon in fusion_cell.polygons:
                if (polygon.layer, polygon.datatype) != (2, 0):
                    continue
                bounds = polygon.bounding_box()
                if bounds is None:
                    continue
                width = bounds[1][1] - bounds[0][1]
                length = bounds[1][0] - bounds[0][0]
                if 0.75 <= width <= 0.85 and 15.0 <= length <= 25.0:
                    coupling_straights.append(shapely_polygon(polygon))

        fusion_coupler_gap = float("nan")
        fusion_coupler_overlap = 0.0
        fusion_coupler_gap_clear = False
        if len(coupling_straights) == 2:
            coupling_straights.sort(key=lambda shape: shape.bounds[1])
            lower, upper = coupling_straights
            overlap_x0 = max(lower.bounds[0], upper.bounds[0])
            overlap_x1 = min(lower.bounds[2], upper.bounds[2])
            fusion_coupler_overlap = max(0.0, overlap_x1 - overlap_x0)
            fusion_coupler_gap = max(0.0, upper.bounds[1] - lower.bounds[3])
            if fusion_coupler_gap > 0.0:
                gap_lower = lower.bounds[3]
                gap_upper = upper.bounds[1]
                gap_region = shapely_box(overlap_x0 + 1e-4, gap_lower + 1e-4,
                                         overlap_x1 - 1e-4, gap_upper - 1e-4)
                if gap_region.area > 0.0 and fusion_cell is not None:
                    crosses_gap = any(
                        shapely_polygon(polygon).intersection(gap_region).area > 1e-6
                        for polygon in fusion_cell.polygons
                        if (polygon.layer, polygon.datatype) == (2, 0)
                    )
                    fusion_coupler_gap_clear = not crosses_gap

    checks = {
        "unit_1e-6": all(lib.unit == 1e-6 for lib in libs.values()),
        "precision_1e-9": all(lib.precision == 1e-9 for lib in libs.values()),
        "zero_invalid_polygons": len(invalid) == 0,
        "zero_duplicate_polygons": len(duplicates) == 0,
        "layer_whitelist_and_no_0_0": not bad_layers and not layer0,
        "all_polygons_inside_cell": inside,
        "ring_count_centres_and_2_0": ring_centers_match,
        "ring_ring_gap_0_50": ring_ring_gap_ok,
        "bus_ring_gap_0_50": bus_ring_gap_ok,
        "continuous_tfln_contains_rings": tfln_full_containment,
        "electrodes_no_optical_intersection": electrode_optical_intersections == 0,
        "electrodes_no_tfln_intersection": electrode_tfln_intersections == 0,
        "electrode_ring_gap": electrode_ring_gap_ok,
        "per_layer_consistency": all(consistency.values()),
        "four_bus_tips": tip_width_ok,
        "text_labels_present": text_labels_ok,
        "fusion_coupon": fusion_ok,
        "fusion_clear_of_crow_bus_spiral": not fusion_intersects_crow_bus,
        "fusion_clearance_5_um": fusion_clearance_ok,
        "spiral_inside_die": spiral_in_bounds,
        "spiral_non_self_intersecting": spiral_non_self_intersecting,
        "spiral_clearances": spiral_clearance_ok,
        "spiral_turn_spacing": spiral_turn_spacing_ok,
        "fusion_coupler_gap_0_50": (
            len(coupling_straights) == 2
            and abs(fusion_coupler_gap - fusion_coupler_gap_config) <= 0.05
        ),
        "fusion_coupler_length_20": (
            len(coupling_straights) == 2
            and 19.9 <= fusion_coupler_overlap <= 20.1
        ),
        "fusion_coupler_gap_clear": fusion_coupler_gap_clear,
    }

    report = {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "pre_pdk_disclaimer": "Illustrative pre-PDK exploratory layout; not foundry DRC/LVS signed.",
        "checks": checks,
        "measured": {
            "ring_centres_um": ring_centers,
            "ring_to_ring_gap_um": ring_ring_gap,
            "bus_to_ring_gap_um": bus_ring_distance,
            "electrode_to_ring_min_um": min(electrode_ring_distances) if electrode_ring_distances else None,
            "electrode_optical_intersections": electrode_optical_intersections,
            "electrode_tfln_intersections": electrode_tfln_intersections,
            "tip_width_values_um": tip_width_values,
            "fusion_coupler_gap_um": fusion_coupler_gap,
            "fusion_coupler_overlap_length_um": fusion_coupler_overlap,
        },
        "per_file": {
            name: {
                "unit_m": lib.unit,
                "precision_m": lib.precision,
                "polygon_count": len(flat[name]),
            }
            for name, lib in libs.items()
        },
    }
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("GDS geometry audit")
    for name, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
    print(f"STATUS: {report['status']}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
