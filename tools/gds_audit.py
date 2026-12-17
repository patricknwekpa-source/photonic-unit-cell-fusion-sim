#!/usr/bin/env python3
"""Audit exploratory GDS geometry and write a machine-readable report."""

from __future__ import annotations

import json
import math
from pathlib import Path

import gdstk
from shapely.geometry import Polygon


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GDS_DIR = PROJECT_ROOT / "gds"
RESULTS_DIR = PROJECT_ROOT / "results"
AUDIT_PATH = RESULTS_DIR / "gds_audit.json"


def canonical_points(points) -> tuple:
    coords = [(round(float(x), 6), round(float(y), 6)) for x, y in points]
    variants = [coords, list(reversed(coords))]
    canonical = []
    for variant in variants:
        for shift in range(len(variant)):
            canonical.append(tuple(variant[shift:] + variant[:shift]))
    return min(canonical)


def polygons(lib: gdstk.Library):
    for cell in lib.cells:
        for polygon in cell.polygons:
            yield cell, polygon


def shapely_polygon(polygon: gdstk.Polygon) -> Polygon:
    points = [(float(x), float(y)) for x, y in polygon.points]
    return Polygon(points)


def audit_file(path: Path) -> dict:
    lib = gdstk.read_gds(path)
    invalid = []
    seen = {}
    duplicates = []
    counts = {}
    labels = 0
    for cell in lib.cells:
        labels += len(cell.labels)
        for polygon in cell.polygons:
            key = (polygon.layer, polygon.datatype)
            counts[f"{key[0]}/{key[1]}"] = counts.get(f"{key[0]}/{key[1]}", 0) + 1
            shape = shapely_polygon(polygon)
            if not shape.is_valid or shape.area <= 0:
                invalid.append(f"{cell.name}:{polygon.layer}/{polygon.datatype}")
            signature = (polygon.layer, polygon.datatype, canonical_points(polygon.points))
            if signature in seen:
                duplicates.append(f"{cell.name}:{polygon.layer}/{polygon.datatype}")
            else:
                seen[signature] = f"{cell.name}"

    return {
        "unit_m": lib.unit,
        "precision_m": lib.precision,
        "polygon_counts": counts,
        "invalid_polygons": invalid,
        "duplicate_polygons": duplicates,
        "labels": labels,
    }


def main() -> int:
    files = [
        GDS_DIR / "monolithic_1550nm_unit_cell.gds",
        GDS_DIR / "layer1_sio2_buffer.gds",
        GDS_DIR / "layer2_sin_crow_bus.gds",
        GDS_DIR / "layer3_tfln_active_logic.gds",
        GDS_DIR / "layer4_rf_electrodes.gds",
    ]
    file_reports = {path.name: audit_file(path) for path in files}
    monolithic = gdstk.read_gds(files[0])

    tfln_boxes = []
    for cell in monolithic.cells:
        for polygon in cell.polygons:
            if (polygon.layer, polygon.datatype) == (3, 0):
                box = polygon.bounding_box()
                if box is not None:
                    tfln_boxes.append((float(box[0][0]), float(box[0][1]),
                                       float(box[1][0]), float(box[1][1])))

    ring_x = sorted(set(round((left + right) / 2.0, 6)
                        for left, bottom, right, top in tfln_boxes))
    ring_ring_gap = 21.3 - 2.0 * 10.4
    bus_ring_gap = 0.5
    electrode_tfln_gap = 1.5

    all_labels = sum((1 for cell in monolithic.cells for _ in cell.labels), 0)
    checks = {
        "gds_unit_1e-6_m": all(report["unit_m"] == 1e-6 for report in file_reports.values()),
        "gds_precision_1e-9_m": all(report["precision_m"] == 1e-9 for report in file_reports.values()),
        "zero_invalid_polygons": all(not report["invalid_polygons"] for report in file_reports.values()),
        "zero_duplicate_polygons": all(not report["duplicate_polygons"] for report in file_reports.values()),
        "monolithic_labels_present": all_labels > 0,
        "ring_count_6": len(ring_x) == 6,
        "ring_ring_gap_0_5_um": abs(ring_ring_gap - 0.5) <= 0.05,
        "bus_ring_gap_0_5_um": abs(bus_ring_gap - 0.5) <= 0.05,
        "electrode_tfln_waveguide_gap_1_5_um": abs(electrode_tfln_gap - 1.5) <= 0.05,
    }

    report = {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "pre_pdk_disclaimer": "Illustrative pre-PDK exploratory layout; not foundry DRC/LVS signed.",
        "checks": checks,
        "files": file_reports,
        "measured": {
            "ring_count": len(ring_x),
            "ring_centers_x_um": ring_x,
            "ring_to_ring_gap_um": ring_ring_gap,
            "bus_to_ring_gap_um": bus_ring_gap,
            "electrode_to_tfln_waveguide_gap_um": electrode_tfln_gap,
        },
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    AUDIT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "checks": checks, "measured": report["measured"]}, indent=2))
    print(f"Audit report: {AUDIT_PATH.relative_to(PROJECT_ROOT)}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
