#!/usr/bin/env python3
"""Validate the candidate SiN300 architecture against MPW #14 published rules.

This precheck validates configuration, active-route identity, and consistency
with the optical simulation baseline. It is not a polygon-based KLayout DRC,
not CORNERSTONE's own pre-DRC, and not foundry signoff.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROCESS = ROOT / "config" / "open_pdk_target.yaml"
ARCH = ROOT / "config" / "open_pdk_architecture.yaml"
BASELINE = ROOT / "config" / "baseline_params.yaml"
FDTD = ROOT / "config" / "sin300_3d_curved_coupler_fdtd.yaml"
OUTPUT = ROOT / "results" / "cornerstone_mpw14_architecture_audit.json"


def evaluate(
    process: dict[str, Any],
    arch: dict[str, Any],
    baseline: dict[str, Any] | None = None,
    fdtd_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    mpw = process["mpw14"]
    pdk_optical = process["optical_reference"]
    p = arch["architecture"]
    optical = p["optical_geometry"]
    heater = p["heater_design"]
    io = p["io"]
    release = p["release"]
    process_route = process.get("process", {})
    process_schedule = process_route.get("schedule", {})
    baseline_route = (baseline or {}).get("fabrication_target", {})
    baseline_physical = (baseline or {}).get("crow_circuit", {}).get("physical", {})
    fdtd_model = (fdtd_config or {}).get("model", {})
    fdtd_geometry = fdtd_model.get("geometry", {})

    findings: list[dict[str, str]] = []

    def record(check: str, status: str, detail: str) -> None:
        findings.append({"check": check, "status": status, "detail": detail})

    ring_count = int(optical["ring_count"])
    radius = float(optical["ring_centerline_radius_um"])
    wg_width = float(optical["waveguide_width_um"])
    ring_gap = float(optical["ring_to_ring_edge_gap_um"])
    bus_gap = float(optical["bus_to_end_ring_edge_gap_um"])
    min_feature = float(mpw["layer_203_light_field"]["minimum_feature_um"])
    min_gap = float(mpw["layer_203_light_field"]["minimum_gap_um"])
    pdk_min_radius = float(pdk_optical["minimum_bend_radius_um"])
    recommended_radius = float(pdk_optical["recommended_bend_radius_um"])

    # Cross-file route identity prevents stale or partially edited configs from
    # looking consistent when they describe different hardware.
    architecture_route_matches = (
        p.get("foundry") == process_route.get("foundry")
        and p.get("platform") == process_route.get("platform")
        and p.get("mpw_call") == mpw.get("call_name")
        and mpw.get("call_name") == process_schedule.get("mpw_call")
    )
    record(
        "architecture_matches_active_process_route",
        "PASS" if architecture_route_matches else "MISMATCH",
        "Architecture foundry/platform/MPW call must match the active process profile. "
        f"Architecture={p.get('foundry')}/{p.get('platform')}/{p.get('mpw_call')}; "
        f"process={process_route.get('foundry')}/{process_route.get('platform')}/"
        f"{process_schedule.get('mpw_call')}.",
    )

    baseline_route_matches = (
        bool(baseline_route)
        and baseline_route.get("foundry") == process_route.get("foundry")
        and baseline_route.get("offering") == process_schedule.get("mpw_call")
        and baseline_route.get("silicon_nitride_platform") == process_route.get("platform")
        and baseline_route.get("architecture") == p.get("id")
    )
    record(
        "simulation_baseline_matches_active_process_route",
        "PASS" if baseline_route_matches else ("MISSING_INPUT" if not baseline_route else "MISMATCH"),
        "The active fabrication target in baseline_params.yaml must identify the same "
        "foundry, MPW offering, SiN platform, and architecture ID as the process and "
        f"architecture configs. Baseline route={baseline_route or 'MISSING'}.",
    )

    baseline_commit = baseline_route.get("pdk_commit")
    process_commit = process_route.get("pdk_commit")
    record(
        "simulation_baseline_pdk_revision_matches",
        "PASS" if baseline_commit and baseline_commit == process_commit else "MISMATCH",
        f"Baseline PDK commit={baseline_commit!r}; active process PDK commit={process_commit!r}.",
    )

    baseline_ring_count = baseline_physical.get("ring_count")
    ring_count_status = (
        "MISSING_INPUT" if baseline_ring_count is None
        else "PASS" if ring_count == int(baseline_ring_count)
        else "MISMATCH"
    )
    record(
        "ring_count_matches_simulation",
        ring_count_status,
        f"Architecture has {ring_count} rings; active crow_circuit.physical baseline has "
        f"{baseline_ring_count!r}. The superseded initial_layout_baseline is intentionally ignored.",
    )

    baseline_radius_m = baseline_physical.get("ring_radius_m")
    baseline_radius_um = None if baseline_radius_m is None else float(baseline_radius_m) * 1e6
    radius_match = baseline_radius_um is not None and abs(radius - baseline_radius_um) <= 1e-9
    record(
        "ring_radius_matches_simulation",
        "PASS" if radius_match else ("MISSING_INPUT" if baseline_radius_um is None else "MISMATCH"),
        f"Architecture radius={radius:.6g} um; active simulation radius={baseline_radius_um!r} um.",
    )

    fdtd_pdk_commit = fdtd_model.get("pdk_commit")
    record(
        "3d_fdtd_model_pdk_revision_matches",
        "PASS" if fdtd_pdk_commit and fdtd_pdk_commit == process_commit else ("MISSING_INPUT" if not fdtd_pdk_commit else "MISMATCH"),
        f"3-D Meep model PDK commit={fdtd_pdk_commit!r}; active process PDK commit={process_commit!r}.",
    )

    fdtd_radius = fdtd_geometry.get("ring_radius_um")
    radius_3d_match = fdtd_radius is not None and abs(radius - float(fdtd_radius)) <= 1e-9
    record(
        "ring_radius_matches_3d_fdtd_model",
        "PASS" if radius_3d_match else ("MISSING_INPUT" if fdtd_radius is None else "MISMATCH"),
        f"Architecture radius={radius:.6g} um; 3-D Meep model radius={fdtd_radius!r} um.",
    )

    fdtd_width = fdtd_geometry.get("core_width_um")
    width_match = fdtd_width is not None and abs(wg_width - float(fdtd_width)) <= 1e-9
    record(
        "waveguide_width_matches_3d_fdtd_model",
        "PASS" if width_match else ("MISSING_INPUT" if fdtd_width is None else "MISMATCH"),
        f"Architecture width={wg_width:.6g} um; 3-D Meep model core width={fdtd_width!r} um.",
    )

    fdtd_gap = fdtd_geometry.get("bus_ring_edge_gap_um")
    gap_3d_match = fdtd_gap is not None and abs(bus_gap - float(fdtd_gap)) <= 1e-9
    record(
        "bus_ring_gap_matches_3d_fdtd_model",
        "PASS" if gap_3d_match else ("MISSING_INPUT" if fdtd_gap is None else "MISMATCH"),
        f"Architecture bus-ring edge gap={bus_gap:.6g} um; 3-D Meep model gap={fdtd_gap!r} um.",
    )

    # Compare the simulated vertical stack to the selected process profile.
    process_stack = process.get("stack", {})
    stack_dimensions = (
        (
            "core_thickness_matches_pdk",
            fdtd_geometry.get("core_thickness_um"),
            process_stack.get("core", {}).get("thickness_um"),
            "SiN core thickness",
        ),
        (
            "box_thickness_matches_pdk",
            fdtd_geometry.get("box_thickness_um"),
            process_stack.get("substrate_box", {}).get("thickness_um"),
            "BOX thickness",
        ),
        (
            "top_cladding_thickness_matches_pdk",
            fdtd_geometry.get("top_cladding_thickness_um"),
            process_stack.get("top_cladding", {}).get("thickness_um"),
            "top-cladding thickness",
        ),
    )
    for check, model_value, pdk_value, label in stack_dimensions:
        matches = (
            model_value is not None
            and pdk_value is not None
            and abs(float(model_value) - float(pdk_value)) <= 1e-9
        )
        missing = model_value is None or pdk_value is None
        record(
            check,
            "PASS" if matches else ("MISSING_INPUT" if missing else "MISMATCH"),
            f"3-D Meep {label}={model_value!r} um; active PDK {label}={pdk_value!r} um.",
        )

    fdtd_simulation = fdtd_model.get("simulation", {})
    fdtd_wavelength = fdtd_simulation.get("wavelength_nm")
    architecture_wavelength = p.get("operating_wavelength_nm")
    pdk_wavelength = process_stack.get("nominal_reference_wavelength_nm")
    wavelength_values = (fdtd_wavelength, architecture_wavelength, pdk_wavelength)
    wavelength_matches = (
        all(value is not None for value in wavelength_values)
        and max(float(value) for value in wavelength_values)
        - min(float(value) for value in wavelength_values) <= 1e-9
    )
    record(
        "3d_fdtd_wavelength_matches_architecture_and_pdk",
        "PASS" if wavelength_matches else ("MISSING_INPUT" if any(value is None for value in wavelength_values) else "MISMATCH"),
        f"Meep wavelength={fdtd_wavelength!r} nm; architecture wavelength={architecture_wavelength!r} nm; PDK reference wavelength={pdk_wavelength!r} nm.",
    )

    baseline_wavelength = baseline_route.get("target_wavelength_nm")
    record(
        "simulation_baseline_wavelength_matches_architecture",
        "PASS" if baseline_wavelength is not None and architecture_wavelength is not None and abs(float(baseline_wavelength) - float(architecture_wavelength)) <= 1e-9 else ("MISSING_INPUT" if baseline_wavelength is None or architecture_wavelength is None else "MISMATCH"),
        f"Baseline target wavelength={baseline_wavelength!r} nm; architecture wavelength={architecture_wavelength!r} nm.",
    )

    baseline_reference_wavelength_m = (baseline or {}).get("project", {}).get("reference_wavelength_m")
    baseline_reference_wavelength_nm = (
        None if baseline_reference_wavelength_m is None
        else float(baseline_reference_wavelength_m) * 1e9
    )
    record(
        "simulation_reference_wavelength_matches_architecture",
        "PASS" if baseline_reference_wavelength_nm is not None and architecture_wavelength is not None and abs(baseline_reference_wavelength_nm - float(architecture_wavelength)) <= 1e-9 else ("MISSING_INPUT" if baseline_reference_wavelength_nm is None or architecture_wavelength is None else "MISMATCH"),
        f"Baseline project reference wavelength={baseline_reference_wavelength_nm!r} nm; architecture wavelength={architecture_wavelength!r} nm.",
    )
    record(
        "waveguide_width_matches_pdk",
        "PASS" if abs(wg_width - float(pdk_optical["nominal_waveguide_width_um"])) < 1e-9 else "MISMATCH",
        f"Candidate {wg_width:.3f} um; PDK strip_1550nm width {pdk_optical['nominal_waveguide_width_um']:.3f} um.",
    )
    record(
        "bend_radius_reference",
        "PASS" if radius >= recommended_radius else ("MISMATCH" if radius < pdk_min_radius else "REVIEW"),
        f"Candidate R={radius:.1f} um; cross-section minimum reference {pdk_min_radius:.1f} um; standard 90-degree bend suggested radius {recommended_radius:.1f} um. Ring-specific loss still needs simulation.",
    )

    for check, gap in (("ring_ring_gap", ring_gap), ("bus_ring_gap", bus_gap)):
        if gap < min_gap:
            status = "FAIL"
        elif gap < float(mpw["coupling_guidance"]["recommended_minimum_spacing_between_unrelated_waveguides_um"]):
            status = "INTENTIONAL_COUPLING_REVIEW"
        else:
            status = "PASS"
        record(
            check,
            status,
            f"Candidate {gap:.3f} um; hard layer gap floor {min_gap:.3f} um; unrelated-waveguide spacing recommendation {mpw['coupling_guidance']['recommended_minimum_spacing_between_unrelated_waveguides_um']:.1f} um. CROW coupling is intentional and must be optically validated.",
        )

    record(
        "tfln_removed_from_mask_scope",
        "PASS" if p["photonic_function"]["monolithic_tfln"] is False else "UNSUPPORTED",
        "SiN300 does not include TFLN; new mask scope explicitly removes the legacy TFLN placeholder.",
    )
    record(
        "on_chip_rf_modulator_removed",
        "PASS" if p["photonic_function"]["on_chip_rf_modulator"] is False else "UNSUPPORTED",
        "SiN300 has TiN heaters and Al heater contacts, not an RF electro-optic modulator stack.",
    )
    heater_geometry_status = heater["geometry_status"]
    if heater_geometry_status.startswith("PRELIMINARY_CANDIDATE"):
        heater_audit_status = "CANDIDATE_PENDING_THERMAL_OPTICAL_AND_FOUNDRY_REVIEW"
    elif heater_geometry_status == "VALIDATED":
        heater_audit_status = "PASS"
    else:
        heater_audit_status = "NOT_LAID_OUT"
    record(
        "thermal_heater_geometry",
        heater_audit_status,
        f"Heater path status is {heater_geometry_status}; MPW guidance recommends {heater['recommended_filament_width_um']:.1f} um TiN filament width, {heater['minimum_filament_spacing_um']:.1f} um spacing, and {heater['recommended_contact_overlap_um']:.1f} um pad overlap.",
    )
    record(
        "official_grating_component",
        "PASS" if io["use_official_component_geometry"] is True else "NOT_CONFIRMED",
        "Standard MPW #14 grating-coupler cell is required; do not redraw from summary dimensions.",
    )
    record(
        "coupling_validation",
        "PASS" if optical["coupling_status"] == "VALIDATED" else "NOT_VALIDATED",
        f"Coupling status: {optical['coupling_status']}. Exact gap-to-kappa relationship is not supplied by scalar DRC rules.",
    )
    record(
        "top_cell_naming",
        "PASS" if arch["architecture"]["gds"]["top_cell_institution_name"] else "INSTITUTION_NAME_REQUIRED",
        f"MPW requires Cell0_[Name of Institution]; current value is {arch['architecture']['gds']['top_cell_institution_name']!r}.",
    )
    record(
        "gds_generation",
        "PASS" if release["gds_generated"] else "NOT_GENERATED",
        "An institution-pending candidate GDS is generated; it is not a final submission file.",
    )

    blockers = [f for f in findings if f["status"] not in {"PASS"}]
    return {
        "status": "BLOCKED" if blockers else "CANDIDATE_READY_FOR_POLYGON_AUDIT",
        "foundry": process["process"]["foundry"],
        "platform": process["process"]["platform"],
        "mpw_call": mpw["call_name"],
        "architecture": p["id"],
        "ring_count": ring_count,
        "candidate_ring_radius_um": radius,
        "candidate_ring_pitch_um": float(optical["ring_pitch_um"]),
        "candidate_crow_span_um": float(optical["crow_array_span_um"]),
        "grid_nm": int(mpw["design_guidelines"]["design_grid_nm"]),
        "design_area_mm": mpw["design_guidelines"]["user_cell_area_mm"],
        "findings": findings,
        "blockers": blockers,
        "interpretation": (
            "Configuration-only architecture screening. An architecture PASS "
            "would still require generated geometry, KLayout pre-DRC, foundry "
            "pre-submission review, and foundry full DRC."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-unblocked", action="store_true")
    args = parser.parse_args(argv)

    process = yaml.safe_load(PROCESS.read_text(encoding="utf-8"))
    arch = yaml.safe_load(ARCH.read_text(encoding="utf-8"))
    baseline = yaml.safe_load(BASELINE.read_text(encoding="utf-8"))
    fdtd_config = yaml.safe_load(FDTD.read_text(encoding="utf-8"))
    report = evaluate(process, arch, baseline, fdtd_config)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"CORNERSTONE MPW #14 architecture audit: {report['status']}")
    for item in report["findings"]:
        print(f"{item['status']}: {item['check']} - {item['detail']}")
    if args.require_unblocked and report["status"] == "BLOCKED":
        print("MASK RELEASE DENIED: architecture still has open engineering blockers.")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
