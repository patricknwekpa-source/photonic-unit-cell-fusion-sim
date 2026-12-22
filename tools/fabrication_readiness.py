#!/usr/bin/env python3
"""Report fabrication readiness separately from the exploratory GDS geometry audit.

A PASS from tools/gds_audit.py only means that the repository's internal
geometry checks passed. It is not foundry DRC, LVS, or fabrication approval.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "fabrication_target.yaml"
GEOMETRY_AUDIT = ROOT / "results" / "gds_audit.json"
OUTPUT = ROOT / "results" / "fabrication_readiness.json"

REQUIRED_EVIDENCE = (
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
    return value is not None and str(value).strip() != ""


def main() -> int:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    target = config["target"]
    pdk = config["pdk_access"]
    qualification = config["qualification"]

    blockers: list[str] = []
    if pdk.get("status") != "ACQUIRED":
        blockers.append("Licensed foundry PDK has not been acquired.")

    for key in REQUIRED_EVIDENCE:
        if not nonempty(pdk.get(key)):
            blockers.append(f"Missing PDK evidence: pdk_access.{key}")

    geometry_status = "NOT_RUN"
    if GEOMETRY_AUDIT.exists():
        audit = json.loads(GEOMETRY_AUDIT.read_text(encoding="utf-8"))
        geometry_status = str(audit.get("status", "UNKNOWN"))
        if geometry_status != "PASS":
            blockers.append("Internal geometry audit is absent or not PASS.")
    else:
        blockers.append("Internal geometry audit report is missing.")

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

    report = {
        "status": "FABRICATION_READY" if not blockers else "BLOCKED",
        "fabrication_ready": not blockers,
        "foundry": target["foundry"],
        "offering": target["offering"],
        "silicon_nitride_platform": target["silicon_nitride_platform"],
        "target_wavelength_nm": target["target_wavelength_nm"],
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

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Fabrication readiness: {report['status']}")
    print(f"Internal geometry audit: {geometry_status} (not foundry DRC)")
    for blocker in blockers:
        print(f"BLOCKER: {blocker}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
