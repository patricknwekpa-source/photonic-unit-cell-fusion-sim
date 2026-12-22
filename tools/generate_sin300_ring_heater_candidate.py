#!/usr/bin/env python3
"""Generate a preliminary eight-ring TiN heater GDS candidate for SiN300.

This creates geometry only. It is not a thermal, optical, foundry DRC, or
fabrication-release sign-off. The optical candidate must be generated first.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import gdstk
import yaml
from shapely.geometry import LineString, Polygon, MultiPolygon

ROOT = Path(__file__).resolve().parents[1]
ARCH_PATH = ROOT / "config" / "open_pdk_architecture.yaml"
PROCESS_PATH = ROOT / "config" / "open_pdk_target.yaml"
OPTICAL_MANIFEST = ROOT / "gds" / "open_pdk_sin300" / "sin300_optical_candidate_manifest.json"
OPTICAL_MASTER = ROOT / "gds" / "open_pdk_sin300" / "Cell0_INSTITUTION_PENDING_CANDIDATE.gds"
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"

MASTER_FILE = OUT_DIR / "Cell0_INSTITUTION_PENDING_RING_HEATER_CANDIDATE.gds"
L39_FILE = OUT_DIR / "layer_39_tin_ring_heaters_candidate.gds"
L41_FILE = OUT_DIR / "layer_41_al_ring_heater_contacts_candidate.gds"
L22_FILE = OUT_DIR / "layer_22_no_cladding_openings_by_design.gds"
MANIFEST_FILE = OUT_DIR / "sin300_ring_heater_candidate_manifest.json"

GRID_UM = 0.001
ARC_SWEEP_DEG = 300.0
LEAD_LENGTH_UM = 40.0


def snap(value: float) -> float:
    return round(value / GRID_UM) * GRID_UM


def polar(center: tuple[float, float], radius: float, angle_deg: float) -> tuple[float, float]:
    angle = math.radians(angle_deg)
    return (
        snap(center[0] + radius * math.cos(angle)),
        snap(center[1] + radius * math.sin(angle)),
    )


def heater_centerline(
    center: tuple[float, float],
    radius_um: float,
    side: str,
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """Return one open 300-degree arc plus two inward radial leads and pad centers."""
    if side == "bottom":
        start_deg, end_deg = 300.0, 600.0
    elif side == "top":
        start_deg, end_deg = 120.0, 420.0
    else:
        raise ValueError(f"Unsupported heater terminal side: {side}")

    pad_radius = radius_um - LEAD_LENGTH_UM
    pad_centers = [
        polar(center, pad_radius, start_deg),
        polar(center, pad_radius, end_deg),
    ]
    arc_points = [
        polar(center, radius_um, start_deg + step)
        for step in range(0, int(ARC_SWEEP_DEG) + 1)
    ]
    points = [pad_centers[0], arc_points[0], *arc_points[1:-1], arc_points[-1], pad_centers[1]]
    # Remove consecutive duplicate points introduced by 1 nm grid snapping.
    clean: list[tuple[float, float]] = []
    for point in points:
        if not clean or point != clean[-1]:
            clean.append(point)
    return clean, pad_centers


def shapely_parts(geometry: Any) -> list[Polygon]:
    if isinstance(geometry, Polygon):
        return [geometry]
    if isinstance(geometry, MultiPolygon):
        return list(geometry.geoms)
    if hasattr(geometry, "geoms"):
        return [part for item in geometry.geoms for part in shapely_parts(item)]
    return []


def add_shapely_geometry(cell: gdstk.Cell, geometry: Any, layer: int) -> list[gdstk.Polygon]:
    output: list[gdstk.Polygon] = []
    for part in shapely_parts(geometry):
        coords = [(snap(float(x)), snap(float(y))) for x, y in list(part.exterior.coords)[:-1]]
        if len(coords) >= 3:
            polygon = gdstk.Polygon(coords, layer=layer, datatype=0)
            cell.add(polygon)
            output.append(polygon)
    return output


def export_layer(
    polygons: list[gdstk.Polygon],
    layer: int,
    cell_name: str,
    output_path: Path,
    allow_empty: bool = False,
) -> int:
    library = gdstk.Library(
        f"CORNERSTONE_SIN300_LAYER_{layer}",
        unit=1e-6,
        precision=1e-9,
    )
    cell = library.new_cell(cell_name)
    selected = [
        polygon.copy()
        for polygon in polygons
        if polygon.layer == layer and polygon.datatype == 0
    ]
    if not selected and not allow_empty:
        raise RuntimeError(f"No polygons found for process layer {layer}/0.")
    if selected:
        cell.add(*selected)
    library.write_gds(output_path)
    return len(selected)


def build() -> dict[str, Any]:
    if not OPTICAL_MANIFEST.is_file() or not OPTICAL_MASTER.is_file():
        raise FileNotFoundError(
            "Generate and audit the SiN300 optical candidate before the ring-heater candidate."
        )

    arch_doc = yaml.safe_load(ARCH_PATH.read_text(encoding="utf-8"))
    process_doc = yaml.safe_load(PROCESS_PATH.read_text(encoding="utf-8"))
    arch = arch_doc["architecture"]
    heater_cfg = arch["heater_design"]
    optical_cfg = arch["optical_geometry"]
    stack = process_doc["stack"]
    manifest_optical = json.loads(OPTICAL_MANIFEST.read_text(encoding="utf-8"))

    width = float(heater_cfg["candidate_filament_width_um"])
    radius = float(heater_cfg["candidate_centerline_radius_um"])
    contact_size = float(heater_cfg["candidate_contact_pad_size_um"])
    ring_count = int(optical_cfg["ring_count"])
    waveguide_radius = float(optical_cfg["ring_centerline_radius_um"])
    waveguide_width = float(optical_cfg["waveguide_width_um"])
    ring_centers = [tuple(map(float, item)) for item in manifest_optical["ring_array"]["centers_um"]]

    if len(ring_centers) != ring_count:
        raise ValueError("Optical manifest ring count does not match the architecture.")
    if not math.isclose(width, float(arch["heater_design"]["recommended_filament_width_um"])):
        raise ValueError("Candidate heater width must use the MPW #14 recommended 2.0 um width.")
    if radius >= waveguide_radius:
        raise ValueError("Candidate heater must remain on the inner side of the optical ring.")

    library = gdstk.read_gds(OPTICAL_MASTER)
    tops = library.top_level()
    if len(tops) != 1 or not tops[0].name.startswith("Cell0_"):
        raise RuntimeError("Optical master must contain one top cell named Cell0_[institution].")
    top = tops[0]

    heater_geometries: list[Polygon] = []
    pad_geometries: list[Polygon] = []
    per_ring: list[dict[str, Any]] = []
    heater_polygons: list[gdstk.Polygon] = []
    contact_polygons: list[gdstk.Polygon] = []

    for index, center in enumerate(ring_centers):
        # Leads terminate inside each ring so they do not cross the SiN ring.
        # Ring 0 terminals face away from the upper input bus; ring 7 away from the lower output bus.
        if index == 0:
            side = "bottom"
        elif index == ring_count - 1:
            side = "top"
        else:
            side = "bottom" if index % 2 == 0 else "top"

        points, pad_centers = heater_centerline(center, radius, side)
        trace = LineString(points)
        heater_geometry = trace.buffer(
            width / 2.0,
            quad_segs=12,
            cap_style=2,
            join_style=1,
        )
        parts = shapely_parts(heater_geometry)
        if len(parts) != 1:
            raise RuntimeError(f"Ring {index}: heater trace did not form one connected polygon.")
        heater_geometries.append(parts[0])
        heater_polygons.extend(add_shapely_geometry(top, heater_geometry, 39))

        ring_pads: list[list[float]] = []
        for pad_center in pad_centers:
            half = contact_size / 2.0
            pad = Polygon([
                (snap(pad_center[0] - half), snap(pad_center[1] - half)),
                (snap(pad_center[0] + half), snap(pad_center[1] - half)),
                (snap(pad_center[0] + half), snap(pad_center[1] + half)),
                (snap(pad_center[0] - half), snap(pad_center[1] + half)),
            ])
            pad_geometries.append(pad)
            contact = gdstk.rectangle(
                (snap(pad_center[0] - half), snap(pad_center[1] - half)),
                (snap(pad_center[0] + half), snap(pad_center[1] + half)),
                layer=41,
                datatype=0,
            )
            top.add(contact)
            contact_polygons.append(contact)
            ring_pads.append([pad_center[0], pad_center[1]])

        # Geometric path length excludes the overlap portions inside the pads;
        # pad contact resistance is not included in the electrical estimate.
        path_length_um = trace.length
        per_ring.append({
            "ring_index": index,
            "center_um": [center[0], center[1]],
            "terminal_side": side,
            "heater_centerline_radius_um": radius,
            "heater_width_um": width,
            "heater_centerline_length_um": path_length_um,
            "contact_pad_centers_um": ring_pads,
            "contact_pad_size_um": contact_size,
        })

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    library.write_gds(MASTER_FILE)

    # The current optical design has 500 nm CROW gaps. MPW #14 warns that dense
    # structures with <600 nm gaps inside layer-22 openings are undercut-prone.
    # No oxide openings are therefore requested in this candidate.
    empty22 = gdstk.Library("CORNERSTONE_SIN300_LAYER22_NO_OPENINGS", unit=1e-6, precision=1e-9)
    empty22.new_cell("L22_NO_CLADDING_OPENINGS_BY_DESIGN")
    empty22.write_gds(L22_FILE)

    all_polygons = top.get_polygons()
    l39_count = export_layer(all_polygons, 39, "L39_TIN_RING_HEATERS_CANDIDATE", L39_FILE)
    l41_count = export_layer(all_polygons, 41, "L41_AL_RING_HEATER_CONTACTS_CANDIDATE", L41_FILE)
    l22_count = export_layer([], 22, "L22_NO_CLADDING_OPENINGS_BY_DESIGN", L22_FILE, allow_empty=True)

    min_39_spacing = min(
        heater_geometries[i].distance(heater_geometries[j])
        for i in range(len(heater_geometries))
        for j in range(i + 1, len(heater_geometries))
    )
    min_41_spacing = min(
        pad_geometries[i].distance(pad_geometries[j])
        for i in range(len(pad_geometries))
        for j in range(i + 1, len(pad_geometries))
    )
    contacts_with_overlap = sum(
        1 for pad in pad_geometries
        if any(pad.intersection(heater).area > 0.0 for heater in heater_geometries)
    )
    max_radial_extent_per_ring: list[float] = []
    for index, center in enumerate(ring_centers):
        shapes = [heater_geometries[index], pad_geometries[2 * index], pad_geometries[2 * index + 1]]
        radial_extent = max(
            math.hypot(float(x) - center[0], float(y) - center[1])
            for shape in shapes
            for x, y in shape.exterior.coords
        )
        max_radial_extent_per_ring.append(radial_extent)
    maximum_heater_or_pad_radius = max(max_radial_extent_per_ring)
    waveguide_inner_edge = waveguide_radius - waveguide_width / 2.0
    projected_heater_to_waveguide_clearance = waveguide_inner_edge - maximum_heater_or_pad_radius
    if projected_heater_to_waveguide_clearance < 1.0:
        raise RuntimeError(
            "Heater/contacts encroach on the waveguide projected footprint: "
            f"clearance={projected_heater_to_waveguide_clearance:.3f} um."
        )

    result = {
        "status": "PRELIMINARY_RING_HEATER_GEOMETRY_CANDIDATE_NOT_THERMALLY_OR_OPTICALLY_QUALIFIED",
        "fabrication_ready": False,
        "foundry": process_doc["process"]["foundry"],
        "platform": process_doc["process"]["platform"],
        "mpw_call": process_doc["mpw14"]["call_name"],
        "pdk_commit": process_doc["process"]["pdk_commit"],
        "master_cell": top.name,
        "master_file": str(MASTER_FILE.relative_to(ROOT)),
        "exports": {
            "layer_39": str(L39_FILE.relative_to(ROOT)),
            "layer_41": str(L41_FILE.relative_to(ROOT)),
            "layer_22": str(L22_FILE.relative_to(ROOT)),
        },
        "grid_nm": 1,
        "geometry": {
            "ring_count": ring_count,
            "heater_arc_sweep_deg": ARC_SWEEP_DEG,
            "heater_centerline_radius_um": radius,
            "heater_width_um": width,
            "heater_radial_offset_inside_waveguide_um": waveguide_radius - radius,
            "waveguide_radius_um": waveguide_radius,
            "waveguide_width_um": waveguide_width,
            "heater_leads_routed_inward": True,
            "maximum_heater_or_pad_radius_um": maximum_heater_or_pad_radius,
            "max_radial_extent_per_ring_um": max_radial_extent_per_ring,
            "minimum_planar_edge_clearance_to_waveguide_um": projected_heater_to_waveguide_clearance,
            "top_cladding_thickness_um": float(stack["top_cladding"]["thickness_um"]),
            "lead_radial_length_um": LEAD_LENGTH_UM,
            "contact_pad_size_um": contact_size,
            "min_layer_39_heater_to_heater_spacing_um": min_39_spacing,
            "min_layer_41_pad_to_pad_spacing_um": min_41_spacing,
            "pad_to_heater_overlap_count": contacts_with_overlap,
            "layer_39_polygon_count": l39_count,
            "layer_41_polygon_count": l41_count,
            "layer_22_opening_polygon_count": l22_count,
        },
        "per_ring": per_ring,
        "cladding_decision": {
            "layer_22_status": "INTENTIONALLY_EMPTY_NO_OXIDE_OPENINGS",
            "reason": (
                "The 0.5 um CROW gaps are below the 0.6 um dense-feature threshold "
                "called out in the MPW #14 cladding-opening undercut warning. "
                "The 2 um SiO2 cladding is retained over the resonators and heaters "
                "pending foundry advice and optical/thermal validation."
            ),
            "foundry_confirmation_required": True,
        },
        "electrical_thermal_status": "SEE_PARAMETERIZED_MODEL; THERMAL_IMPEDANCE_AND_CONTACT_RESISTANCE_NOT_FOUNDRY_VERIFIED",
        "optical_status": "UNVALIDATED_HEATER_ABSORPTION_AND_RING_RING_BUS_COUPLING",
        "not_generated_or_not_validated": [
            "No layer-22 oxide openings; the layer export is intentionally empty.",
            "No electrical contact resistance is assumed.",
            "No thermal resistance matrix or adjacent-ring crosstalk values are available from the foundry PDK.",
            "No thermo-optic mode coefficient or group index is supplied for this exact waveguide geometry.",
            "No FDTD/eigenmode coupling calibration is available for the 0.5 um optical gaps.",
            "No KLayout CORNERSTONE pre-DRC or foundry full DRC/review is represented by this geometry audit.",
        ],
        "sha256": {
            "master": hashlib.sha256(MASTER_FILE.read_bytes()).hexdigest(),
            "layer_39": hashlib.sha256(L39_FILE.read_bytes()).hexdigest(),
            "layer_41": hashlib.sha256(L41_FILE.read_bytes()).hexdigest(),
            "layer_22": hashlib.sha256(L22_FILE.read_bytes()).hexdigest(),
        },
    }
    MANIFEST_FILE.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    report = build()
    print("CORNERSTONE SiN300 ring-heater candidate generated.")
    print(f"Master: {report['master_file']}")
    print(f"39/0 heater polygons: {report['geometry']['layer_39_polygon_count']}")
    print(f"41/0 contact polygons: {report['geometry']['layer_41_polygon_count']}")
    print(f"39/0 minimum heater spacing: {report['geometry']['min_layer_39_heater_to_heater_spacing_um']:.3f} um")
    print("22/0: intentionally empty; no cladding openings are requested.")
    print("Status: geometry candidate only; thermal, optical and foundry sign-off remain open.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
