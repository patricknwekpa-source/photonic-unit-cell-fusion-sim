#!/usr/bin/env python3
"""Screen the current exploratory layout against the pinned CORNERSTONE SiN300 PDK.

This is a compatibility assessment, not a foundry DRC. It reads the project
parameters and the reviewed public SiN300 profile, reports mismatches, and
keeps the current GDS blocked until it is rebuilt for the selected process.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "config" / "open_pdk_target.yaml"
BASELINE = ROOT / "config" / "baseline_params.yaml"
OUTPUT = ROOT / "results" / "open_pdk_compatibility.json"


def evaluate(profile: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
    process = profile["process"]
    stack = profile["stack"]
    optics = profile["optical_reference"]
    layout = baseline["initial_layout_baseline"]
    optical = layout["sin_crow_bus_geometry"]
    gds = layout["gds_layout"]

    findings: list[dict[str, str]] = []

    def add(code: str, status: str, detail: str) -> None:
        findings.append({"check": code, "status": status, "detail": detail})

    taper = float(gds["taper_tip_width_um"])
    min_feature = 0.25
    add(
        "taper_tip",
        "FAIL" if taper < min_feature else "PASS",
        f"Current {taper:.3f} um; SiN300 minimum feature {min_feature:.3f} um.",
    )

    width = float(optical["waveguide_width_um"])
    nominal_width = float(optics["nominal_waveguide_width_um"])
    add(
        "waveguide_cross_section",
        "MISMATCH" if abs(width - nominal_width) > 1e-9 else "PASS",
        f"Current {width:.3f} um; PDK 1550 nm reference width {nominal_width:.3f} um.",
    )

    radius = float(optical["ring_radius_um"])
    minimum_radius = float(optics["minimum_bend_radius_um"])
    add(
        "ring_bend_radius_reference",
        "MISMATCH" if radius < minimum_radius else "PASS",
        f"Current {radius:.3f} um; PDK reference bend radius {minimum_radius:.3f} um. This is a component cross-section reference, not a separate foundry DRC rule.",
    )

    ring_count_gds = int(optical["ring_count"])
    simulation_count = int(baseline["crow_circuit"]["physical"]["ring_count"])
    add(
        "ring_count_consistency",
        "MISMATCH" if ring_count_gds != simulation_count else "PASS",
        f"GDS has {ring_count_gds} rings; simulation has {simulation_count} rings.",
    )

    add(
        "tfln_layer",
        "UNSUPPORTED" if not stack["tfln"]["supported_by_this_standard_process"] else "PASS",
        "Existing layer 3/0 TFLN overlay has no equivalent in standard CORNERSTONE SiN300.",
    )
    add(
        "rf_electrodes",
        "UNSUPPORTED" if not stack["rf_electrodes"]["supported_by_this_standard_process"] else "PASS",
        "Existing layer 4/0 RF polygons cannot be mapped to this no-RF-layer process; redesign as heaters only if appropriate.",
    )
    add(
        "waveguide_layer_map",
        "MISMATCH",
        "Legacy optical layer 2/0 must be regenerated on SiN300 light-field layer 203/0; do not simply rename the layer.",
    )
    add(
        "box_layer",
        "MISMATCH",
        "Legacy layer 1/0 BOX polygon is not a mask in SiN300; the 3 um BOX is part of the physical stack.",
    )

    gap = float(optical["bus_to_ring_edge_gap_um"])
    pdk_gap = 0.25
    add(
        "nominal_gap_rule",
        "PASS" if gap >= pdk_gap else "FAIL",
        f"Current bus/ring geometric gap {gap:.3f} um; public SiN300 minimum gap {pdk_gap:.3f} um. Coupling performance is not validated by this rule.",
    )

    pdk_dir = "https://github.com/cornerstone-uos/cornerstone-pdk/tree/8ee990c9cfe779afababc51a16a87ba64b7daee1/SiN300"
    blockers = [f for f in findings if f["status"] != "PASS"]
    return {
        "status": "BLOCKED" if blockers else "COMPATIBLE_FOR_FURTHER_REVIEW",
        "foundry": process["foundry"],
        "platform": process["platform"],
        "upstream_pdk_commit": process["pdk_commit"],
        "pdk_reference": pdk_dir,
        "nominal_stack": {
            "sin_thickness_um": stack["core"]["thickness_um"],
            "box_thickness_um": stack["substrate_box"]["thickness_um"],
            "top_cladding_thickness_um": stack["top_cladding"]["thickness_um"],
            "tfln_supported": stack["tfln"]["supported_by_this_standard_process"],
            "rf_electrodes_supported": stack["rf_electrodes"]["supported_by_this_standard_process"],
        },
        "findings": findings,
        "blockers": blockers,
        "interpretation": (
            "This is an upstream-profile compatibility screen only. "
            "It is not KLayout DRC, a foundry pre-DRC, full foundry DRC, LVS, or tape-out approval."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require-compatible",
        action="store_true",
        help="Exit 2 unless all PDK compatibility checks are PASS.",
    )
    args = parser.parse_args(argv)

    profile = yaml.safe_load(PROFILE.read_text(encoding="utf-8"))
    baseline = yaml.safe_load(BASELINE.read_text(encoding="utf-8"))
    report = evaluate(profile, baseline)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Open-PDK compatibility: {report['status']}")
    for finding in report["findings"]:
        print(f"{finding['status']}: {finding['check']} - {finding['detail']}")
    if args.require_compatible and report["status"] == "BLOCKED":
        print("MASK RELEASE DENIED: current geometry is not compatible with the open PDK.")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
