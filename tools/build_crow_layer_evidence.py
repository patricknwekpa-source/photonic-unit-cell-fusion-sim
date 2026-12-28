#!/usr/bin/env python3
"""Build a geometry-only, traceable presentation contract from the active SiN300 YAML."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def require_equal(name, a, b, tol=1e-9):
    if not math.isclose(float(a), float(b), rel_tol=0, abs_tol=tol):
        raise ValueError(f"{name} mismatch: {a} != {b}")


def build(root=ROOT):
    sources = {}
    docs = []
    for path in ("config/open_pdk_architecture.yaml", "config/open_pdk_target.yaml"):
        raw = (root / path).read_bytes()
        sources[path] = hashlib.sha256(raw).hexdigest()
        docs.append(yaml.safe_load(raw))
    a, p = docs[0]["architecture"], docs[1]
    g, h, s = a["optical_geometry"], a["heater_design"], p["stack"]
    if a["platform"] != "SiN300" or p["process"]["platform"] != "SiN300":
        raise ValueError("Active SiN300 route required.")
    if a["status"] != "ARCHITECTURE_CANDIDATE_NOT_MASK_RELEASE":
        raise ValueError("Review publication status before using this candidate presentation.")
    if (a["release"]["fabrication_ready"] or p["qualification"]["release_ready"]
            or a["release"]["ring_coupling_validated"] or a["release"]["thermal_heaters_validated"]):
        raise ValueError("Review changed qualification state before using candidate presentation.")
    require_equal("wavelength", a["operating_wavelength_nm"], s["nominal_reference_wavelength_nm"])
    require_equal("waveguide width",g["waveguide_width_um"],p["optical_reference"]["nominal_waveguide_width_um"])
    radius, width, gap, pitch = (float(g[k]) for k in ("ring_centerline_radius_um","waveguide_width_um","ring_to_ring_edge_gap_um","ring_pitch_um"))
    n = int(g["ring_count"])
    if n != 8:
        raise ValueError("The presentation contract is for the eight-ring candidate.")
    outer = radius+width/2
    span = 2*outer+(n-1)*pitch
    require_equal("pitch",pitch,2*outer+gap)
    require_equal("span",g["crow_array_span_um"],span)
    require_equal("outer radius",g["ring_outer_radius_um"],outer)
    require_equal("top cladding",a["cladding"]["nominal_top_cladding_thickness_um"],s["top_cladding"]["thickness_um"])
    heater_radius, heater_width = float(h["candidate_centerline_radius_um"]),float(h["candidate_filament_width_um"])
    require_equal("heater clearance",h["candidate_minimum_planar_edge_clearance_to_waveguide_um"],radius-width/2-(heater_radius+heater_width/2))
    require_equal("heater radial offset",h["candidate_radial_offset_inside_waveguide_um"],radius-heater_radius)
    require_equal("heater neighbor arc gap",h["candidate_estimated_adjacent_arc_edge_gap_um"],pitch-2*(heater_radius+heater_width/2))
    if h["filament_layer"] != s["heater"]["layer"] or h["contact_layer"] != s["heater_contact"]["layer"] or a["cladding"]["opening_layer"] != s["top_cladding"]["opening_layer"]:
        raise ValueError("Mask layer mapping disagrees between architecture and PDK.")
    if a["cladding"]["geometry_status"] != "NO_OPENINGS_BY_DESIGN_EMPTY_LAYER_22_CANDIDATE":
        raise ValueError("Review changed oxide-opening design before publication.")
    if a["photonic_function"]["monolithic_tfln"] or a["photonic_function"]["on_chip_rf_modulator"] or s["tfln"]["supported_by_this_standard_process"] or s["rf_electrodes"]["supported_by_this_standard_process"]:
        raise ValueError("This contract does not describe a monolithic electro-optic design.")
    for k in ("substrate_box","core","top_cladding","heater","heater_contact"):
        if not math.isfinite(float(s[k]["thickness_um"])) or float(s[k]["thickness_um"]) <= 0:
            raise ValueError(f"Invalid nominal thickness: {k}")
    layer_specs = [
        {"name":"Silicon handle", "role":"Mechanical support", "thickness_um":None, "mask":None},
        {"name":"Buried SiO2", "role":"Optical isolation from silicon handle", "thickness_um":s["substrate_box"]["thickness_um"], "mask":None},
        {"name":"SiN core", "role":"Guided optical mode", "thickness_um":s["core"]["thickness_um"],"tolerance_um":s["core"]["thickness_tolerance_um"],"mask":[203,0]},
        {"name":"Top SiO2", "role":"Optical cladding; retained in candidate", "thickness_um":s["top_cladding"]["thickness_um"],"tolerance_um":s["top_cladding"]["thickness_tolerance_um"],"mask":None},
        {"name":"TiN heater", "role":"Quasi-static thermal resonance trim", "thickness_um":s["heater"]["thickness_um"],"tolerance_um":s["heater"]["thickness_tolerance_um"],"mask":s["heater"]["layer"]},
        {"name":"Al contact", "role":"Heater electrical contact", "thickness_um":s["heater_contact"]["thickness_um"],"tolerance_um":s["heater_contact"]["thickness_tolerance_um"],"mask":s["heater_contact"]["layer"]},
    ]
    return {
        "schema":"crow_layer_evidence_v1","status":"DESIGN_NOMINALS_ONLY_NOT_FABRICATION_READY",
        "source_sha256":sources,"pdk_commit":p["process"]["pdk_commit"],
        "architecture_id":a["id"],"wavelength_nm":a["operating_wavelength_nm"],
        "geometry":{"ring_count":n,"radius_um":radius,"waveguide_width_um":width,"gap_um":gap,"bus_gap_um":g["bus_to_end_ring_edge_gap_um"],"pitch_um":pitch,"span_um":round(span,9),"centers_um":[round((i-(n-1)/2)*pitch,9) for i in range(n)], "outer_radius_um":outer},
        "heater":{"width_um":heater_width,"radius_um":heater_radius,"sweep_deg":h["candidate_arc_sweep_deg"],"lead_length_um":h["candidate_radial_lead_length_um"],"pad_size_um":h["candidate_contact_pad_size_um"],"min_planar_clearance_um":h["candidate_minimum_planar_edge_clearance_to_waveguide_um"],"neighbor_arc_gap_um":h["candidate_estimated_adjacent_arc_edge_gap_um"],"count":n,"pad_count":2*n},
        "physical_layers":layer_specs,
        "mask_roles":{"203/0":"SiN core; rings, strip buses and standard grating core","204/0":"Alternate-polarity grating features in pinned standard component only; not another film","22/0":"Intentionally empty; no cladding openings","39/0":"TiN heater pattern","41/0":"Al contact pattern","99/0":"Information-only floorplan","100/0":"Information-only label; rule clarification pending"},
        "limitations":["Silicon handle thickness unspecified; substrate depicted truncated.","Physical order is a nominal process drawing, not measured vertical interfaces or detailed contact cross-section.","0.5 um intentional gaps require coupling extraction and foundry review.","TiN and Al are patterned films, not blanket layers; no exact contact overlap vertical stack asserted.","No monolithic TFLN/RF modulation. No measured gate fidelity or full foundry approval."],
        "evidence":{"coupling_validated":False,"thermal_validated":False,"fabrication_ready":False,"physical_gate_fidelity_verified":False}
    }


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"results/crow_layer_evidence.json")
    args=parser.parse_args()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(build(),indent=2)+"\n")
    print(f"Nominal layer contract written to {args.output}")
if __name__=="__main__":
    main()
