#!/usr/bin/env python3
"""Build one evidence-based status report for the SiN300 test-coupon audits.

This aggregates existing structural/specification audits. It does not run a
physical measurement, authenticate measurement provenance, perform foundry
DRC, or grant fabrication approval.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import audit_sin300_bend_test_coupon  # noqa: E402
import audit_sin300_heater_test_coupon  # noqa: E402
import audit_sin300_optical_characterization_plan  # noqa: E402
import audit_sin300_optical_test_coupon  # noqa: E402

REPORT_PATH = ROOT / "results" / "sin300_measurement_readiness.json"

AUDITS: tuple[tuple[str, Callable[[], dict[str, Any]]], ...] = (
    ("optical_characterization_plan", audit_sin300_optical_characterization_plan.audit),
    ("optical_cutback_coupon", audit_sin300_optical_test_coupon.audit),
    ("paired_bend_coupon", audit_sin300_bend_test_coupon.audit),
    ("heater_reference_coupon", audit_sin300_heater_test_coupon.audit),
)


def build_report(results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    expected = {name for name, _ in AUDITS}
    if set(results) != expected:
        raise ValueError(f"Expected audit results for {sorted(expected)}.")

    summaries: dict[str, dict[str, Any]] = {}
    all_pass = True
    for name in sorted(expected):
        result = results[name]
        status = str(result.get("status", "MISSING_STATUS"))
        fabrication_ready = result.get("fabrication_ready")
        passed = status.endswith("PASS") and fabrication_ready is False
        all_pass = all_pass and passed
        summaries[name] = {
            "status": status,
            "fabrication_ready": fabrication_ready,
            "audit_passed": passed,
        }

    return {
        "schema_version": 1,
        "status": (
            "MEASUREMENT_DESIGN_AUDITS_PASS"
            if all_pass
            else "MEASUREMENT_DESIGN_AUDIT_BLOCKED"
        ),
        "fabrication_ready": False,
        "physical_measurements_available": False,
        "foundry_approval_obtained": False,
        "audit_count": len(summaries),
        "passed_audit_count": sum(item["audit_passed"] for item in summaries.values()),
        "audits": summaries,
        "interpretation": (
            "All included specification and test-coupon structure audits passed. "
            "This is not evidence of fabricated devices, measured optical/electrical "
            "performance, final foundry DRC, package alignment, or fabrication approval."
            if all_pass
            else "At least one specification or test-coupon structure audit is blocked; "
            "inspect the individual audit status before proceeding."
        ),
    }


def main() -> int:
    results = {name: audit() for name, audit in AUDITS}
    report = build_report(results)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "MEASUREMENT_DESIGN_AUDITS_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
