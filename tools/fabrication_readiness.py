#!/usr/bin/env python3
"""Report the historical LIGENTEC readiness contract without confusing it with active SiN300.

A PASS from tools/gds_audit.py only means that the repository's internal
geometry checks passed. It is not foundry DRC, LVS, or fabrication approval.

The original LIGENTEC MPW-LN/AN800 profile is retained as a superseded
historical route. The active process candidate is CORNERSTONE SiN300 and is
reported separately in every readiness report. This script does not qualify
the active SiN300 layout.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "fabrication_target.yaml"
ACTIVE_TARGET_CONFIG = ROOT / "config" / "open_pdk_target.yaml"
GEOMETRY_AUDIT = ROOT / "results" / "gds_audit.json"
OUTPUT = ROOT / "results" / "fabrication_readiness.json"

REQUIRED_PDK_EVIDENCE = (
    "written_run_confirmation",
    "pdk_version",
    "source_package",
    "layer_map_file",
    "drc_deck_file",
    "lvs_deck_or_foundry_connectivity_guidance",
    "validated_cross_sections",
    "tfln_overlay_and_transition_components",
    "electrode_and_rf_stack_specification",
    "die_edge_scribe_seal_and_pad_rules",
    "density_fill_rules",
)


def nonempty(value: Any) -> bool:
    """Return True only for a non-null, non-blank evidence reference."""
    return value is not None and str(value).strip() != ""


def evaluate_readiness(
    config: dict[str, Any],
    geometry_audit: dict[str, Any] | None,
    active_target_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate the legacy route contract and report the distinct active process."""
    target = config["target"]
    pdk = config["pdk_access"]
    qualification = config["qualification"]
    selection_status = str(target.get("selection_status", "ACTIVE_TARGET_NOT_MARKED"))
    historical = "SUPERSEDED" in selection_status.upper() or "HISTORICAL" in selection_status.upper()

    active_route: dict[str, Any] | None = None
    if active_target_config is not None:
        active_process = active_target_config.get("process", {})
        active_schedule = active_process.get("schedule", {})
        active_access = active_process.get("access", {})
        active_stack = active_target_config.get("stack", {})
        active_optical = active_target_config.get("optical_reference", {})
        active_qualification = active_target_config.get("qualification", {})
        active_route = {
            "foundry": active_process.get("foundry"),
            "offering": active_schedule.get("mpw_call"),
            "platform": active_process.get("platform"),
            "pdk_commit": active_process.get("pdk_commit"),
            "pdk_open_access": active_access.get("pdk_open_access"),
            "tfln_supported_by_standard_process": active_stack.get("tfln", {}).get(
                "supported_by_this_standard_process"
            ),
            "rf_electrodes_supported_by_standard_process": active_stack.get(
                "rf_electrodes", {}
            ).get("supported_by_this_standard_process"),
            "nominal_waveguide_width_um": active_optical.get("nominal_waveguide_width_um"),
            "recommended_bend_radius_um": active_optical.get("recommended_bend_radius_um"),
            "release_ready_in_config": active_qualification.get("release_ready"),
        }

    blockers: list[str] = []

    if historical:
        blockers.append(
            "The LIGENTEC MPW-LN/AN800 profile is superseded; historical evidence cannot "
            "authorize fabrication of the active CORNERSTONE SiN300 design."
        )

    if pdk.get("status") != "ACQUIRED":
        blockers.append("Licensed foundry PDK has not been acquired.")

    for key in REQUIRED_PDK_EVIDENCE:
        if not nonempty(pdk.get(key)):
            blockers.append(f"Missing PDK evidence: pdk_access.{key}")

    geometry_status = "NOT_RUN"
    if geometry_audit is None:
        blockers.append("Internal geometry audit report is missing.")
    else:
        geometry_status = str(geometry_audit.get("status", "UNKNOWN"))
        if geometry_status != "PASS":
            blockers.append("Internal geometry audit is absent or not PASS.")

    if qualification.get("layout_mapped_to_pdk") is not True:
        blockers.append("Final layout has not been mapped to the licensed PDK layer map.")
    if qualification.get("pdk_approved_tfln_and_rf_components_used") is not True:
        blockers.append("TFLN transitions and RF structures are not confirmed PDK-approved.")
    if qualification.get("final_five_gds_regenerated") is not True:
        blockers.append("The five final PDK-mapped GDS deliverables have not been regenerated.")
    if qualification.get("final_gds_checksums_recorded") is not True:
        blockers.append("Checksums for the five final GDS deliverables have not been recorded.")
    if qualification.get("foundry_drc") != "PASS":
        blockers.append("Foundry DRC has not been recorded as PASS.")
    if qualification.get("lvs_or_connectivity") not in {
        "PASS",
        "NOT_SUPPORTED_WITH_FOUNDRY_CONFIRMATION",
    }:
        blockers.append(
            "Foundry LVS/connectivity has not passed or been documented as unsupported."
        )
    if qualification.get("foundry_review") != "APPROVED":
        blockers.append("Foundry review/approval has not been recorded.")

    return {
        "status": "FABRICATION_READY" if not blockers else "BLOCKED",
        "fabrication_ready": not blockers,
        "evaluated_route_scope": (
            "HISTORICAL_SUPERSEDED_ROUTE_ONLY" if historical else "ACTIVE_OR_UNMARKED_ROUTE"
        ),
        "evaluated_route_selection_status": selection_status,
        "active_process_route": active_route,
        "active_route_scope_note": (
            "Metadata only: this report evaluates the superseded LIGENTEC MPW-LN/AN800 "
            "contract and does not qualify the active CORNERSTONE SiN300 process."
            if historical and active_route is not None
            else "No separate active-route metadata was supplied to this report."
            if active_route is None
            else "Active-route metadata only; fabrication qualification is evaluated separately."
        ),
        "foundry": target["foundry"],
        "offering": target["offering"],
        "silicon_nitride_platform": target["silicon_nitride_platform"],
        "target_wavelength_nm": target["target_wavelength_nm"],
        "next_listed_mpw_ln_run": target.get("next_listed_mpw_ln_run"),
        "internal_geometry_audit": geometry_status,
        "foundry_drc": qualification.get("foundry_drc", "NOT_RUN"),
        "lvs_or_connectivity": qualification.get("lvs_or_connectivity", "NOT_RUN"),
        "foundry_review": qualification.get("foundry_review", "NOT_REQUESTED"),
        "blockers": blockers,
        "interpretation": (
            "Internal geometry PASS is not foundry DRC/LVS sign-off. "
            "Do not release GDS for fabrication while status is BLOCKED."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require-ready",
        action="store_true",
        help="Return exit code 2 when the evaluated historical LIGENTEC release prerequisites are missing.",
    )
    args = parser.parse_args(argv)

    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    active_target = (
        yaml.safe_load(ACTIVE_TARGET_CONFIG.read_text(encoding="utf-8"))
        if ACTIVE_TARGET_CONFIG.exists()
        else None
    )
    audit = (
        json.loads(GEOMETRY_AUDIT.read_text(encoding="utf-8"))
        if GEOMETRY_AUDIT.exists()
        else None
    )
    report = evaluate_readiness(config, audit, active_target)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if report["evaluated_route_scope"] == "HISTORICAL_SUPERSEDED_ROUTE_ONLY":
        print(f"Historical LIGENTEC route readiness: {report['status']}")
        print("Scope: historical MPW-LN/AN800 candidate only; this is not the active SiN300 release gate.")
    else:
        print(f"Fabrication readiness: {report['status']}")
    active_route = report.get("active_process_route")
    if active_route:
        print(
            "Active process route: "
            f"{active_route.get('foundry')} {active_route.get('platform')} "
            f"({active_route.get('offering')}); release_ready_in_config="
            f"{active_route.get('release_ready_in_config')}"
        )
    print(f"Internal geometry audit: {report['internal_geometry_audit']} (not foundry DRC)")
    for blocker in report["blockers"]:
        print(f"BLOCKER: {blocker}")

    if args.require_ready and not report["fabrication_ready"]:
        scope = (
            "historical LIGENTEC MPW-LN/AN800 route"
            if report["evaluated_route_scope"] == "HISTORICAL_SUPERSEDED_ROUTE_ONLY"
            else "evaluated route"
        )
        print(f"RELEASE DENIED for {scope}: qualification is incomplete.")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
