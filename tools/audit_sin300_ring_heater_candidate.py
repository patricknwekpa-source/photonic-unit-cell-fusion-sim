#!/usr/bin/env python3
"""Structural and geometric pre-audit for the SiN300 ring-heater GDS candidate."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import gdstk
import yaml
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"
MANIFEST = OUT_DIR / "sin300_ring_heater_candidate_manifest.json"
ARCHITECTURE = ROOT / "config" / "open_pdk_architecture.yaml"


def as_shapes(polygons: list[gdstk.Polygon]) -> list[Polygon]:
    return [Polygon([(float(x), float(y)) for x, y in polygon.points]) for polygon in polygons]


def connected_shapes(polygons: list[gdstk.Polygon]) -> list[Polygon]:
    """Reassemble GDS-fractured boundary pieces into connected physical shapes."""
    merged = unary_union(as_shapes(polygons))
    if isinstance(merged, Polygon):
        return [merged]
    if isinstance(merged, MultiPolygon):
        return list(merged.geoms)
    if isinstance(merged, GeometryCollection):
        return [
            item for item in merged.geoms
            if isinstance(item, Polygon) and not item.is_empty
        ]
    return []


def minimum_pairwise_gap(shapes: list[Polygon]) -> float:
    if len(shapes) < 2:
        return float("inf")
    return min(
        shapes[i].distance(shapes[j])
        for i in range(len(shapes))
        for j in range(i + 1, len(shapes))
    )


def require_grid(polygons: list[gdstk.Polygon], grid_um: float = 0.001) -> None:
    for polygon in polygons:
        for x, y in polygon.points:
            for value in (float(x), float(y)):
                if abs(value / grid_um - round(value / grid_um)) > 1e-6:
                    raise AssertionError(f"Coordinate {value} um is off the 1 nm grid.")


def audit() -> dict[str, Any]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    master_path = OUT_DIR / Path(manifest["master_file"]).name
    l39_path = OUT_DIR / Path(manifest["exports"]["layer_39"]).name
    l41_path = OUT_DIR / Path(manifest["exports"]["layer_41"]).name
    l22_path = OUT_DIR / Path(manifest["exports"]["layer_22"]).name
    for path in (master_path, l39_path, l41_path, l22_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    library = gdstk.read_gds(master_path)
    tops = library.top_level()
    if len(tops) != 1 or not tops[0].name.startswith("Cell0_"):
        raise AssertionError(f"Expected exactly one Cell0_ top cell, got {[c.name for c in tops]}.")
    top = tops[0]
    by_spec: dict[tuple[int, int], list[gdstk.Polygon]] = {}
    for polygon in top.get_polygons():
        by_spec.setdefault((polygon.layer, polygon.datatype), []).append(polygon)
    layer39 = by_spec.get((39, 0), [])
    layer41 = by_spec.get((41, 0), [])
    heater_shapes = connected_shapes(layer39)
    if len(heater_shapes) != 8:
        raise AssertionError(
            f"Expected 8 connected layer-39 heaters after GDS fracture reassembly, got {len(heater_shapes)} "
            f"from {len(layer39)} boundary polygons."
        )
    if len(layer41) != 16:
        raise AssertionError(f"Expected 16 layer-41 contact pads, got {len(layer41)}.")
    if (22, 0) in by_spec and by_spec[(22, 0)]:
        raise AssertionError("Layer 22 must remain empty for this candidate.")
    require_grid([p for shapes in by_spec.values() for p in shapes])

    pad_shapes = as_shapes(layer41)
    min_heater_gap = minimum_pairwise_gap(heater_shapes)
    min_pad_gap = minimum_pairwise_gap(pad_shapes)
    if min_heater_gap < 5.0 - 0.01:
        raise AssertionError(f"Layer 39 heater spacing {min_heater_gap:.3f} um is below 5 um.")
    if min_pad_gap < 5.0 - 0.01:
        raise AssertionError(f"Layer 41 pad spacing {min_pad_gap:.3f} um is below 5 um.")

    # Associate every 41/0 pad with exactly one electrically intended 39/0
    # heater shape, and require exactly two terminals per independent heater.
    # This is polygon-level topology validation only; the public process data
    # does not define a via/contact stack suitable for a true electrical LVS.
    arch_doc = yaml.safe_load(ARCHITECTURE.read_text(encoding="utf-8"))
    heater_rules = arch_doc["architecture"]["heater_design"]
    required_overlap_um = float(heater_rules["recommended_contact_overlap_um"])
    expected_pad_size_um = float(manifest["geometry"]["contact_pad_size_um"])
    heater_width_um = float(manifest["geometry"]["heater_width_um"])
    contacts_per_heater = [0] * len(heater_shapes)
    pad_to_heater_indices: list[int] = []
    effective_overlap_lengths_um: list[float] = []
    pad_size_checks: list[dict[str, float]] = []

    for pad_index, pad in enumerate(pad_shapes):
        overlap_areas = [pad.intersection(heater).area for heater in heater_shapes]
        owners = [index for index, area in enumerate(overlap_areas) if area > 1e-9]
        if len(owners) != 1:
            raise AssertionError(
                f"Layer-41 pad {pad_index} must overlap exactly one layer-39 heater; "
                f"found {len(owners)} candidate heater associations."
            )
        owner = owners[0]
        contacts_per_heater[owner] += 1
        pad_to_heater_indices.append(owner)

        # For a constant-width TiN trace, intersection area / trace width is
        # an area-normalized overlap-length check. It is not a contact-resistance
        # estimate and does not prove the process stack makes an ohmic contact.
        effective_overlap_um = overlap_areas[owner] / heater_width_um
        effective_overlap_lengths_um.append(effective_overlap_um)
        if effective_overlap_um < required_overlap_um - 1e-6:
            raise AssertionError(
                f"Layer-41 pad {pad_index} has only {effective_overlap_um:.3f} um "
                f"effective overlap; {required_overlap_um:.3f} um is recommended."
            )

        xmin, ymin, xmax, ymax = pad.bounds
        pad_width_um = float(xmax - xmin)
        pad_height_um = float(ymax - ymin)
        pad_size_checks.append({"width_um": pad_width_um, "height_um": pad_height_um})
        if (
            abs(pad_width_um - expected_pad_size_um) > 0.002
            or abs(pad_height_um - expected_pad_size_um) > 0.002
        ):
            raise AssertionError(
                f"Layer-41 pad {pad_index} is {pad_width_um:.3f} x {pad_height_um:.3f} um; "
                f"expected {expected_pad_size_um:.3f} um square."
            )

    if any(count != 2 for count in contacts_per_heater):
        raise AssertionError(
            "Every independent layer-39 heater must have exactly two layer-41 terminals; "
            f"observed contact counts {contacts_per_heater}."
        )
    overlap_count = len(pad_to_heater_indices)
    if overlap_count != 16:
        raise AssertionError(f"Expected 16 pad/filament associations, found {overlap_count}.")

    # The 20 um square contact pads overlap the narrow filament at its endpoint;
    # at least 2 um of overlap is required. The trace is extended to pad center.
    geometry = manifest["geometry"]
    optical_inner_edge = float(geometry["waveguide_radius_um"]) - float(geometry["waveguide_width_um"]) / 2.0
    projected_clearance = optical_inner_edge - float(geometry["maximum_heater_or_pad_radius_um"])
    if projected_clearance < 1.0:
        raise AssertionError(
            f"Projected heater/contact-to-waveguide clearance {projected_clearance:.3f} um is below the 1 um engineering guard."
        )
    if not geometry["heater_leads_routed_inward"]:
        raise AssertionError("Heater leads must route inward to avoid crossing the SiN ring.")
    if geometry["minimum_planar_edge_clearance_to_waveguide_um"] < 1.0:
        raise AssertionError("Manifest projected optical clearance is below the engineering guard.")
    if geometry["heater_width_um"] < 2.0:
        raise AssertionError("Candidate heater width is below the MPW #14 recommended 2 um.")
    if geometry["contact_pad_size_um"] < 2.0:
        raise AssertionError("Contact pad is below the MPW #14 minimum 2 um.")
    if geometry["pad_to_heater_overlap_count"] != 16:
        raise AssertionError("Manifest does not record all 16 contact overlaps.")
    if geometry["layer_22_opening_polygon_count"] != 0:
        raise AssertionError("Cladding-opening candidate must contain zero layer-22 polygons.")

    for path, expected_layer in ((l39_path, (39, 0)), (l41_path, (41, 0))):
        exp = gdstk.read_gds(path)
        exp_tops = exp.top_level()
        if len(exp_tops) != 1:
            raise AssertionError(f"{path.name} should contain one top cell.")
        exp_spec: dict[tuple[int, int], list[gdstk.Polygon]] = {}
        for polygon in exp_tops[0].get_polygons():
            exp_spec.setdefault((polygon.layer, polygon.datatype), []).append(polygon)
        if set(exp_spec) != {expected_layer}:
            raise AssertionError(f"{path.name} contains unexpected layers: {set(exp_spec)}.")
        require_grid(exp_spec[expected_layer])

    l22 = gdstk.read_gds(l22_path)
    l22_tops = l22.top_level()
    if len(l22_tops) != 1 or l22_tops[0].get_polygons():
        raise AssertionError("Layer 22 export must be a single empty top cell.")

    checksums = {
        "master": hashlib.sha256(master_path.read_bytes()).hexdigest(),
        "layer_39": hashlib.sha256(l39_path.read_bytes()).hexdigest(),
        "layer_41": hashlib.sha256(l41_path.read_bytes()).hexdigest(),
        "layer_22": hashlib.sha256(l22_path.read_bytes()).hexdigest(),
    }
    if checksums != manifest["sha256"]:
        raise AssertionError("Manifest GDS checksums do not match generated files.")

    return {
        "status": "RING_HEATER_GEOMETRY_STRUCTURE_PASS_NOT_THERMAL_OR_OPTICAL_VALIDATION",
        "fabrication_ready": False,
        "top_cell": top.name,
        "ring_heater_count": len(heater_shapes),
        "layer_39_boundary_polygon_count": len(layer39),
        "contact_pad_count": len(layer41),
        "pad_to_heater_overlap_count": overlap_count,
        "contacts_per_heater": contacts_per_heater,
        "pad_to_heater_indices": pad_to_heater_indices,
        "minimum_contact_overlap_um": min(effective_overlap_lengths_um),
        "recommended_contact_overlap_um": required_overlap_um,
        "contact_overlap_measure": "intersection_area_divided_by_TiN_trace_width; geometric only",
        "contact_pad_size_um": expected_pad_size_um,
        "minimum_layer_39_spacing_um": min_heater_gap,
        "minimum_layer_41_spacing_um": min_pad_gap,
        "layer_22_opening_count": 0,
        "projected_heater_to_waveguide_clearance_um": projected_clearance,
        "heater_leads_route_inward": True,
        "grid_nm": 1,
        "sha256": checksums,
        "interpretation": (
            "Geometry, grid, layer and spacing checks only. Not KLayout DRC, "
            "foundry DRC, electrical LVS, thermal FEM, optical mode solving, or approval."
        ),
    }


def main() -> int:
    report = audit()
    path = OUT_DIR / "sin300_ring_heater_candidate_audit.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
