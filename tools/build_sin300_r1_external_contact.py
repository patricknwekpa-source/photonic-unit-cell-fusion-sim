#!/usr/bin/env python3
"""R1 research candidate: actual GDS geometry with alternate external heater contact layout.

Consumes the pinned PDK source files and the generated R0 optical master, preserves
the optical masks exactly, and never changes release or calibration inputs.
"""

from __future__ import annotations
import argparse, hashlib, json, math
from collections import Counter
from pathlib import Path

import gdstk
import numpy as np
import yaml
from shapely.geometry import Polygon, LineString, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
GRID = 0.001
PDK = "8ee990c9cfe779afababc51a16a87ba64b7daee1"
PINS = {
    "process_overview.yaml": "e5a95b1866f8b5afda6c9e56c626ca4c002514da",
    "cross_sections.yaml": "35318d6154ae8825d63475e20e5006c2a0e3c440",
    "layers.lyp": "367345f660a0e30b125f79303a3ae4065d4a151c",
}
PINS["drc_rules.lydrc"] = "76b2fece16f4ade23b0bf9a6acd532e4bd514b38"
GC_PIN = "0be67914a4907d61f5765d9fce91ec383782cd35"
GC_META_PIN = "1670da633f32c875691099163861a6dc0067bc3a"
LAYERS = ((203, 0), (204, 0), (39, 0), (41, 0), (22, 0), (99, 0), (100, 0))
NAMES = {
    203: "SiN light-field waveguides",
    204: "SiN dark-field standard grating features",
    39: "TiN heater",
    41: "Al route and pad",
    22: "Cladding openings (empty)",
    99: "Floorplan (informational)",
    100: "Etched labels (empty)",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def blob_sha(path):
    b = path.read_bytes()
    return hashlib.sha1(f"blob {len(b)}\0".encode() + b).hexdigest()


def checked_blob(path, expected):
    actual = blob_sha(path)
    require(actual == expected, f"PDK Git blob mismatch: {path.name}")
    return actual


def yload(path):
    return yaml.safe_load(path.read_text())


def snap(v):
    return round(v / GRID) * GRID


def snapxy(x, y):
    return (snap(x), snap(y))


def spoly(p):
    # GDS polygons may be fractured or self-touch at bridges around holes.
    s = Polygon(p.points)
    return s if s.is_valid else s.buffer(0)


def grouped(cell):
    out = {k: [] for k in LAYERS}
    for p in cell.get_polygons():
        k = (p.layer, p.datatype)
        require(k in out, f"Unexpected mask {k}")
        out[k].append(p)
    return out


def geo(polys):
    return unary_union([spoly(p) for p in polys])


def equal_region(a, b):
    # Compare physical polygon sets on 1 nm grid, independent of fracture/order.
    return a.symmetric_difference(b).area < 1e-7


def geometry_digest(polys):
    parts = []
    for p in polys:
        coords = [tuple(v) for v in np.rint(p.points / GRID).astype(np.int64).tolist()]
        if coords[0] == coords[-1]:
            coords.pop()

        def canon(seq):
            k = min(range(len(seq)), key=lambda i: seq[i])
            return tuple(seq[k:] + seq[:k])

        parts.append(min(canon(coords), canon(coords[::-1])))
    return hashlib.sha256(
        json.dumps(sorted(parts), separators=(",", ":")).encode()
    ).hexdigest()


def write_region(cell, shape, layer):
    require(
        shape.geom_type == "Polygon" and shape.is_valid and not shape.interiors,
        "Expected one valid simple polygon",
    )
    coords = [snapxy(x, y) for x, y in list(shape.exterior.coords)[:-1]]
    clean = []
    for p in coords:
        if not clean or p != clean[-1]:
            clean.append(p)
    if clean[0] == clean[-1]:
        clean.pop()
    p = gdstk.Polygon(clean, layer=layer, datatype=0)
    cell.add(p)
    return spoly(p)


def build_masks(centers, cfg):
    h, c = cfg["heater"], cfg["external_contacts"]
    out = []
    r, w = h["centerline_radius_um"], h["width_um"]
    sweep = h["arc_sweep_deg"]
    require(0 < sweep <= 90, "Outer arc sweep must be in (0,90] degrees")
    require(
        len(centers) == len(h["orientations"]) == 8, "Eight ring orientations required"
    )
    require(
        h["orientations"] == ["bottom", "top"] * 4,
        "Alternate arcs; first away from upper input bus and last away from lower output bus",
    )
    require(w >= 2.0, "Use proposed 2 µm or wider TiN heater")
    require(
        c["route_width_um"] >= 2
        and c["pad_width_um"] >= c["route_width_um"]
        and c["pad_height_um"] > 0,
        "Invalid contact width",
    )
    require(
        2 <= c["overlap_length_um"] < h["terminal_length_um"], "Invalid TiN/Al overlap"
    )
    for index, (cx, cy) in enumerate(centers):
        sign = 1 if h["orientations"][index] == "top" else -1
        angles = np.linspace(90 - sweep / 2, 90 + sweep / 2, 361)
        arc = [
            snapxy(
                cx + r * math.cos(math.radians(a)),
                cy + sign * r * math.sin(math.radians(a)),
            )
            for a in angles
        ]
        ends = [arc[0], arc[-1]]
        lead_ends = [snapxy(x, y + sign * h["terminal_length_um"]) for x, y in ends]
        line = LineString([lead_ends[0], *arc, lead_ends[1]])
        tin = line.buffer(w / 2, cap_style=2, join_style=1, quad_segs=12)
        metals = []
        ports = []
        pad_y = snap(cy + sign * c["pad_center_offset_y_um"])
        for j, ((x, y), (ex, ey)) in enumerate(zip(ends, lead_ends)):
            start = snap(ey - sign * c["overlap_length_um"])
            end = pad_y - sign * (
                c["pad_height_um"] / 2 - c["pad_inner_route_overlap_um"]
            )
            require(sign * (end - start) > 0, "Al route must progress away from ring")
            half = c["route_width_um"] / 2
            route = box(x - half, min(start, end), x + half, max(start, end))
            pad = box(
                x - c["pad_width_um"] / 2,
                pad_y - c["pad_height_um"] / 2,
                x + c["pad_width_um"] / 2,
                pad_y + c["pad_height_um"] / 2,
            )
            metal = route.union(pad)
            require(metal.geom_type == "Polygon", "Disconnected Al route/pad")
            metals.append(metal)
            ports.append(
                {
                    "id": f"H{index+1}_{'R' if j==0 else 'L'}",
                    "center_um": [x, pad_y],
                    "pad_um": [c["pad_width_um"], c["pad_height_um"]],
                    "orientation": h["orientations"][index],
                }
            )
        out.append(
            {
                "ring": index + 1,
                "tin": tin,
                "al": metals,
                "ports": ports,
                "centerline_length_um": line.length,
            }
        )
    return out


def verify_metal(sets, optical, clad, config, area_boundary):
    h = config["heater"]
    g = config["geometry_gates"]
    tins = [s["tin"] for s in sets]
    als = [a for s in sets for a in s["al"]]

    def spacing(items):
        return min(
            items[i].distance(items[j])
            for i in range(len(items))
            for j in range(i + 1, len(items))
        )

    tin_gap = spacing(tins)
    al_gap = spacing(als)
    tin_opt = min(x.distance(optical) for x in tins)
    al_opt = min(x.distance(optical) for x in als)
    require(
        tin_gap >= g["minimum_same_layer_metal_spacing_um"],
        f"TiN spacing {tin_gap:.5g} below candidate gate",
    )
    require(
        al_gap >= g["minimum_same_layer_metal_spacing_um"],
        f"Al spacing {al_gap:.5g} below candidate gate",
    )
    require(
        tin_opt >= g["minimum_tin_optical_projected_clearance_um"],
        f"TiN optical projection clearance {tin_opt:.5g}",
    )
    require(
        al_opt >= g["minimum_al_optical_projected_clearance_um"],
        f"Al optical projection clearance {al_opt:.5g}",
    )
    overlaps = []
    for i, s in enumerate(sets):
        require(len(s["al"]) == 2, "Exactly two contacts per heater")
        for a in s["al"]:
            require(
                all(
                    a.intersection(tins[j]).area < 1e-8
                    for j in range(len(tins))
                    if j != i
                ),
                "Al overlaps nonassigned heater",
            )
            overlap = a.intersection(tins[i]).area / h["width_um"]
            require(
                overlap >= g["minimum_tin_al_geometric_overlap_um"],
                "Insufficient overlap",
            )
            overlaps.append(overlap)
    require(
        all(area_boundary.covers(x) for x in tins + als),
        "Metal outside user-cell boundary",
    )
    require(clad.is_empty, "R1 must contain no oxide openings")
    return {
        "tin_min_spacing_um": tin_gap,
        "al_min_spacing_um": al_gap,
        "tin_to_optical_mask_min_projected_clearance_um": tin_opt,
        "al_to_optical_mask_min_projected_clearance_um": al_opt,
        "min_own_contact_overlap_area_over_width_um": min(overlaps),
        "contact_count": len(als),
        "heater_count": len(tins),
        "unassigned_tin_al_overlaps": 0,
        "metal_optical_projected_overlaps": 0,
        "cladding_window_count": 0,
    }


def measure_optics(core, g, centers, bus):
    """Measure the serialized light-field polygons; do not trust only YAML."""
    parts = list(core.geoms) if core.geom_type == "MultiPolygon" else [core]
    rings = sorted(
        [v for v in parts if len(v.interiors) == 1], key=lambda v: v.centroid.x
    )
    buses = [v for v in parts if len(v.interiors) == 0]
    require(
        len(rings) == 8 and len(buses) == 2,
        "Expected eight annuli and two end-bus/grating components",
    )
    measurements = []
    for ring, (cx, cy) in zip(rings, centers):
        x0, y0, x1, y1 = ring.bounds
        ix0, iy0, ix1, iy1 = ring.interiors[0].bounds
        widths = [ix0 - x0, x1 - ix1, iy0 - y0, y1 - iy1]
        require(
            all(abs(v - g["waveguide_width_um"]) <= 0.002 for v in widths),
            "Measured waveguide width drift",
        )
        require(
            abs((x1 - x0) / 2 - g["ring_outer_radius_um"]) <= 0.002
            and abs((y1 - y0) / 2 - g["ring_outer_radius_um"]) <= 0.002,
            "Measured ring outer radius drift",
        )
        require(
            abs((x1 + x0) / 2 - cx) <= 0.002 and abs((y1 + y0) / 2 - cy) <= 0.002,
            "Measured center drift",
        )
        measurements.append(
            {
                "center_um": [(x1 + x0) / 2, (y1 + y0) / 2],
                "outer_diameter_x_um": x1 - x0,
                "outer_diameter_y_um": y1 - y0,
                "axis_widths_um": widths,
            }
        )
    gaps = [rings[i].distance(rings[i + 1]) for i in range(7)]
    require(
        all(abs(v - g["ring_to_ring_edge_gap_um"]) <= 0.002 for v in gaps),
        "Measured adjacent ring edge gap drift",
    )
    buses = sorted(buses, key=lambda v: v.centroid.x)
    bus_gaps = [buses[0].distance(rings[0]), buses[-1].distance(rings[-1])]
    require(
        all(abs(v - g["bus_to_end_ring_edge_gap_um"]) <= 0.002 for v in bus_gaps),
        "Measured end-bus gap drift",
    )
    # Measure strip-width at a cross-section inside the straight bus and away from the grating.
    widths = []
    for geom, y, x in (
        (buses[0], bus["input_centerline_y_um"], bus["input_bus_end_x_um"] - 20),
        (buses[1], bus["output_centerline_y_um"], bus["output_bus_start_x_um"] + 20),
    ):
        cut = geom.intersection(LineString([(x, y - 5), (x, y + 5)]))
        widths.append(cut.length)
    require(
        all(abs(v - g["waveguide_width_um"]) <= 0.002 for v in widths),
        "Measured bus width drift",
    )
    require(
        abs(rings[-1].bounds[2] - rings[0].bounds[0] - g["crow_array_span_um"])
        <= 0.002,
        "Measured array span drift",
    )
    return {
        "method": "Merged serialized 203/0 GDS regions; axes and polygon distances; tolerance 2 nm for nominal dimensional comparison",
        "per_ring": measurements,
        "neighbor_gaps_um": gaps,
        "end_bus_gaps_um": bus_gaps,
        "end_bus_widths_um": widths,
        "array_span_um": rings[-1].bounds[2] - rings[0].bounds[0],
    }


def build(
    master_path, manifest_path, cache_dir, gc_path, gc_meta_path, out_dir, root=ROOT
):
    config_path = root / "config/sin300_r1_external_contact.yaml"
    cfg = yload(config_path)["architecture"]
    a = yload(root / "config/open_pdk_architecture.yaml")["architecture"]
    p = yload(root / "config/open_pdk_target.yaml")
    require(cfg["pdk_commit"] == p["process"]["pdk_commit"] == PDK, "PDK mismatch")
    require(
        all(
            cfg["release"][k] is False
            for k in (
                "architecture_promoted_to_active",
                "r0_optical_calibration_reusable_as_r1",
                "r0_thermal_calibration_reusable_as_r1",
                "coupling_validated",
                "thermal_validated",
                "metal_absorption_validated",
                "package_verified",
                "fabrication_ready",
                "physical_gate_fidelity_verified",
            )
        )
        and cfg["release"]["foundry_full_drc"] == "NOT_RUN",
        "Release state must stay closed",
    )
    require(
        cfg["release"]["gate_fidelity_target"] == 0.99,
        "Keep independent 99% acceptance gate",
    )
    require(
        cfg["heater"]["layer"] == [39, 0]
        and cfg["external_contacts"]["layer"] == [41, 0],
        "Unsupported metal layers",
    )
    require(
        cfg["cladding_opening_layer_22"] == "INTENTIONALLY_EMPTY"
        and cfg["label_layer_100"].startswith("INTENTIONALLY_EMPTY"),
        "Review cladding/labels contract",
    )
    pdk_hashes = {
        name: checked_blob(cache_dir / name, pin) for name, pin in PINS.items()
    }
    pdk_hashes["standard_grating_gds"] = checked_blob(gc_path, GC_PIN)
    pdk_hashes["standard_grating_yaml"] = checked_blob(gc_meta_path, GC_META_PIN)
    ov = yload(cache_dir / "process_overview.yaml")
    xs = yload(cache_dir / "cross_sections.yaml")
    dc = next(v for v in xs if v["name"] == "dc")
    strip = next(v for v in xs if v["name"] == "strip_1550nm")
    require(
        dc["width"] == cfg["external_contacts"]["pad_width_um"] == 80.0
        and dc["layers"][0]["layer"] == [41, 0],
        "External landing width must match pinned DC cross-section",
    )
    g = a["optical_geometry"]
    require(
        strip["width"] == g["waveguide_width_um"] == 1.2
        and strip["minimum_bend_radius"] <= g["ring_centerline_radius_um"],
        "Optical cross-section mismatch",
    )
    require(
        any(
            m["polarisation"] == "TE"
            and m["wavelength"] == a["operating_wavelength_nm"]
            for m in strip["modes"]
        ),
        "No pinned TE mode",
    )
    source_manifest = json.loads(manifest_path.read_text())
    require(
        source_manifest["pdk_commit"] == PDK
        and source_manifest["sha256"]["master"] == sha256(master_path),
        "Optical artifact hash/PDK mismatch",
    )
    mg = source_manifest["ring_array"]
    for mk, ak in (
        ("count", "ring_count"),
        ("centerline_radius_um", "ring_centerline_radius_um"),
        ("waveguide_width_um", "waveguide_width_um"),
        ("center_pitch_um", "ring_pitch_um"),
        ("ring_to_ring_edge_gap_um", "ring_to_ring_edge_gap_um"),
        ("array_span_um", "crow_array_span_um"),
    ):
        require(
            math.isclose(mg[mk], g[ak], abs_tol=1e-8),
            f"Optical manifest mismatch: {mk}",
        )
    centers = mg["centers_um"]
    require(
        len(centers) == 8
        and all(
            math.isclose(
                centers[i + 1][0] - centers[i][0], g["ring_pitch_um"], abs_tol=1e-8
            )
            and centers[i][1] == centers[i + 1][1]
            for i in range(7)
        ),
        "Ring center/pitch mismatch",
    )
    lib = gdstk.read_gds(master_path)
    require(lib.unit == 1e-6 and lib.precision == 1e-9, "Wrong GDS units")
    (top,) = lib.top_level()
    original = grouped(top)
    require(
        not any(original[k] for k in ((39, 0), (41, 0), (22, 0), (100, 0))),
        "Expected optical-only baseline without patterned heater masks",
    )
    orig_geo = {k: geo(original[k]) for k in LAYERS}
    # Compare original pinned GC cell itself, independent of manifest metadata.
    gc_lib = gdstk.read_gds(gc_path)
    (reference,) = gc_lib.top_level()
    embedded = next(c for c in lib.cells if c.name == reference.name)
    for k in ((203, 0), (204, 0)):
        rg = reference.get_polygons(layer=k[0], datatype=k[1])
        eg = embedded.get_polygons(layer=k[0], datatype=k[1])
        require(
            geometry_digest(rg) == geometry_digest(eg), f"Pinned GC shape mismatch: {k}"
        )
    require(
        sum(1 for ref in top.references if ref.cell.name == reference.name) == 2,
        "Expected two grating references",
    )
    require(
        len(original[(204, 0)]) == 60
        and len(original[(203, 0)]) == source_manifest["polygon_counts"]["layer_203_0"]
        and len(original[(99, 0)]) == 1,
        "Unexpected optical shape count",
    )
    # Existing masks are kept (including pinned dark-field grating negatives). For
    # projected clearance conservatively include ALL optical mask polygons.
    optical = orig_geo[(203, 0)].union(orig_geo[(204, 0)])
    raw_sets = build_masks(centers, cfg)
    sets = []
    top.name = cfg["top_cell"]
    top.remove(*top.labels)
    for s in raw_sets:
        tin = write_region(top, s["tin"], 39)
        al = [write_region(top, x, 41) for x in s["al"]]
        sets.append({**s, "tin": tin, "al": al})
    out_dir.mkdir(parents=True, exist_ok=True)
    master = out_dir / (cfg["top_cell"] + ".gds")
    lib.write_gds(master, max_points=8190)
    roundlib = gdstk.read_gds(master)
    (rtop,) = roundlib.top_level()
    actual = grouped(rtop)
    require(not rtop.get_labels(), "No etched label geometry requested")
    for k in ((203, 0), (204, 0), (99, 0)):
        require(
            equal_region(orig_geo[k], geo(actual[k])),
            f"Optical/floorplan masks changed after GDS roundtrip: {k}",
        )
    require(
        not actual[(22, 0)] and not actual[(100, 0)],
        "Unexpected cladding or etched label polygons",
    )
    require(
        equal_region(geo(actual[(39, 0)]), unary_union([s["tin"] for s in sets])),
        "TiN roundtrip mismatch",
    )
    require(
        equal_region(
            geo(actual[(41, 0)]), unary_union([x for s in sets for x in s["al"]])
        ),
        "Al roundtrip mismatch",
    )

    # Assign actual round-tripped connected components by designed geometric membership.
    def components(region):
        return list(region.geoms) if region.geom_type == "MultiPolygon" else [region]

    tin_parts = components(geo(actual[(39, 0)]))
    al_parts = components(geo(actual[(41, 0)]))
    require(
        len(tin_parts) == 8 and len(al_parts) == 16,
        "Unexpected disconnected or shorted metal networks",
    )
    attached = []
    for s in sets:
        tin = next(x for x in tin_parts if equal_region(x, s["tin"]))
        al = [next(x for x in al_parts if equal_region(x, v)) for v in s["al"]]
        attached.append({**s, "tin": tin, "al": al})
    metrics = verify_metal(
        attached, optical, geo(actual[(22, 0)]), cfg, orig_geo[(99, 0)]
    )
    measured = measure_optics(
        geo(actual[(203, 0)]), g, centers, source_manifest["bus_io"]
    )
    # Independent cross-sections through the serialized metal geometry.
    metal_measurements = []
    for s, (cx, cy) in zip(attached, centers):
        h, c = cfg["heater"], cfg["external_contacts"]
        sign = 1 if s["ports"][0]["orientation"] == "top" else -1
        apex_y = cy + sign * h["centerline_radius_um"]
        apex_width = (
            s["tin"]
            .intersection(LineString([(cx, apex_y - 5), (cx, apex_y + 5)]))
            .length
        )
        require(
            abs(apex_width - h["width_um"]) <= 0.002,
            "R1 serialized TiN apex width drift",
        )
        port_metrics = []
        for pad, al in zip(s["ports"], s["al"]):
            px, py = pad["center_um"]
            pw, ph = pad["pad_um"]
            intended = box(px - pw / 2, py - ph / 2, px + pw / 2, py + ph / 2)
            require(
                intended.difference(al).area < 1e-7,
                "R1 Al pad square not fully present",
            )
            width = al.intersection(LineString([(px - pw, py), (px + pw, py)])).length
            # Al route is centered underneath the square; choose a section
            # halfway between the terminal overlap and the inner pad edge.
            route_y = (
                py
                - sign * ph / 2
                + cy
                + sign
                * (
                    h["centerline_radius_um"]
                    * math.cos(math.radians(h["arc_sweep_deg"] / 2))
                    + h["terminal_length_um"]
                )
            ) / 2
            route_width = al.intersection(
                LineString([(px - pw, route_y), (px + pw, route_y)])
            ).length
            require(
                abs(width - pw) <= 0.002
                and abs(route_width - c["route_width_um"]) <= 0.002,
                "R1 serialized Al pad or route width drift",
            )
            port_metrics.append(
                {
                    "id": pad["id"],
                    "center_cut_width_um": width,
                    "full_square_coverage_um2": intended.intersection(al).area,
                    "route_cut_width_um": route_width,
                }
            )
        metal_measurements.append(
            {"heater": s["ring"], "apex_width_um": apex_width, "ports": port_metrics}
        )

    length = attached[0]["centerline_length_um"]
    w = cfg["heater"]["width_um"]
    thickness = next(
        v["thickness"]["value"]
        for v in ov["layer_stack"]
        if v["name"] == "Heater_filament"
    )
    rhos = a["heater_design"]["tin_resistivity_literature_scenarios_ohm_m"]
    resistance = {
        "basis": "DC ideal rectangular TiN only; R=rho L/(w t); bulk literature scenarios, no measured film/contact or safe drive",
        "length_um": length,
        "width_um": w,
        "thickness_um": thickness,
        "nominal_squares": length / w,
        "scenarios": [
            {
                "resistivity_ohm_m": v,
                "resistance_ohm": v * length * 1e6 / (w * thickness),
            }
            for v in rhos
        ],
        "ring_centerline_angular_coverage_fraction": cfg["heater"]["arc_sweep_deg"]
        / 360,
        "operating_voltage": None,
        "operating_current": None,
        "pi_power": None,
        "temperature_rise": None,
    }
    # Layer extracts contain actual flattened GDS masks. Never substitute these
    # independent files for foundry-approved final submission.
    exports = {}
    for k in LAYERS:
        code = str(k[0])
        dest = out_dir / f"layer_{code}_r1.gds"
        l = gdstk.Library(unit=1e-6, precision=1e-9)
        c = l.new_cell("R1_LAYER_" + code)
        if actual[k]:
            c.add(*[v.copy() for v in actual[k]])
        l.write_gds(dest, max_points=8190)
        check = gdstk.read_gds(dest).top_level()[0].get_polygons()
        require(equal_region(geo(check), geo(actual[k])), "Layer export mismatch")
        exports[f"{k[0]}/{k[1]}"] = {
            "name": NAMES[k[0]],
            "file": dest.name,
            "boundary_count": len(check),
            "area_um2": round(geo(check).area, 6),
            "sha256": sha256(dest),
        }
    stack = [
        {
            "name": v["name"],
            "description": v["description"],
            "material": v["material"],
            "thickness_um": v["thickness"]["value"],
            "tolerance_um": v["thickness"].get("tol"),
            "gds_layer": v["gds_layer"],
        }
        for v in ov["layer_stack"]
    ]
    bbox = optical.union(geo(actual[(39, 0)])).union(geo(actual[(41, 0)])).bounds
    report = {
        "architecture_id": cfg["id"],
        "status": "GDS_ROUNDTRIP_GEOMETRY_AUDIT_PASS_NOT_FABRICATION_READY",
        "source_optical_baseline": {
            "master_sha256": sha256(master_path),
            "manifest_sha256": sha256(manifest_path),
            "pdk_commit": PDK,
            "preserved_masks": ["203/0", "204/0", "99/0"],
            "source_gc_geometry_verified": True,
        },
        "source_config_sha256": {
            name: sha256(root / "config" / name)
            for name in (
                "sin300_r1_external_contact.yaml",
                "open_pdk_architecture.yaml",
                "open_pdk_target.yaml",
            )
        },
        "source_pdk_git_blobs": pdk_hashes,
        "physical_stack": {
            "silicon_handle": {
                "thickness_um": None,
                "status": "UNSPECIFIED_BY_PINNED_LAYER_STACK",
            },
            "films": stack,
        },
        "geometry": {
            **metrics,
            "ring_count": 8,
            "ring_radius_um": g["ring_centerline_radius_um"],
            "waveguide_width_um": g["waveguide_width_um"],
            "ring_gap_um": g["ring_to_ring_edge_gap_um"],
            "ring_span_um": g["crow_array_span_um"],
            "pitch_um": g["ring_pitch_um"],
            "heater_centerline_radius_um": cfg["heater"]["centerline_radius_um"],
            "heater_arc_sweep_deg": cfg["heater"]["arc_sweep_deg"],
            "heater_width_um": cfg["heater"]["width_um"],
            "landing_pad_um": [
                cfg["external_contacts"]["pad_width_um"],
                cfg["external_contacts"]["pad_height_um"],
            ],
            "al_route_width_um": cfg["external_contacts"]["route_width_um"],
            "device_pattern_bbox_um": list(bbox),
            "device_pattern_extent_um": [bbox[2] - bbox[0], bbox[3] - bbox[1]],
            "user_cell_um": source_manifest["user_cell_um"],
            "centerline_lengths_um": [s["centerline_length_um"] for s in attached],
        },
        "measured_gds_optical_geometry": measured,
        "measured_gds_metal_geometry": metal_measurements,
        "r1_electrical_screen": resistance,
        "ports": [p for s in attached for p in s["ports"]],
        "mask_exports": exports,
        "master": {"file": master.name, "sha256": sha256(master)},
        "release": cfg["release"],
        "limitations": [
            "R1 geometry proposal, not certified physical chip; no measured layer thicknesses.",
            "External landing width is from pinned DC cross-section; height/routing are design choices, not a package specification.",
            "90 degree outside heater changes thermal tuning, loss and power; R0 thermal results cannot qualify R1.",
            "204/0 is the pinned grating dark-field mask, not a separate physical film; 100/0 omitted pending label convention.",
            "Official public macro and foundry full DRC are separate; no physical gate evidence added.",
        ],
    }
    (out_dir / "r1_layer_geometry_report.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    base = ROOT / "gds/open_pdk_sin300"
    cache = ROOT / ".cache/cornerstone-sin300-pdk"
    p.add_argument(
        "--master", type=Path, default=base / "Cell0_INSTITUTION_PENDING_CANDIDATE.gds"
    )
    p.add_argument(
        "--manifest", type=Path, default=base / "sin300_optical_candidate_manifest.json"
    )
    p.add_argument("--pdk-cache", type=Path, default=cache)
    p.add_argument(
        "--gc", type=Path, default=base / "upstream_cache/SiN300_1550nm_TE_strip_GC.gds"
    )
    p.add_argument(
        "--gc-meta",
        type=Path,
        default=base / "upstream_cache/SiN300_1550nm_TE_strip_GC.yaml",
    )
    p.add_argument("--out", type=Path, default=ROOT / "gds/open_pdk_sin300_r1")
    a = p.parse_args()
    r = build(a.master, a.manifest, a.pdk_cache, a.gc, a.gc_meta, a.out)
    print(json.dumps(r["geometry"], indent=2))


if __name__ == "__main__":
    main()
