#!/usr/bin/env python3
"""Validate the marker database emitted by CORNERSTONE's pinned public SiN300 pre-DRC.

A zero-marker result is only a clean public-PDK pre-DRC. The foundry still
performs its full DRC and must review/approve the final submission.
"""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT = ROOT / "results" / "sin300_cornerstone_pre_drc.lyrdb"
DEFAULT_OUTPUT = ROOT / "results" / "sin300_cornerstone_pre_drc_summary.json"

REQUIRED_CATEGORIES = {
    "39/0 grid violations",
    "41/0 grid violations",
    "203/0 grid violations",
    "204/0 grid violations",
    "Minimum width violation (GDS39 < 600nm)",
    "Minimum gap violation (GDS39 < 5um)",
    "Minimum width violation (GDS41 < 2um)",
    "Minimum gap violation (GDS41 < 5um)",
    "Minimum feature size violation (GDS203<250nm)",
    "Minimum gap violation (GDS203<250nm)",
    "Minimum feature size violation (GDS204<250nm)",
    "Minimum gap violation (GDS204<250nm)",
    "Minimum width violation (GDS22 < 20um)",
    "Minimum gap violation (GDS22 < 20um)",
}

HEATER_RULE_CATEGORIES = {
    "39/0 grid violations",
    "41/0 grid violations",
    "Minimum width violation (GDS39 < 600nm)",
    "Minimum gap violation (GDS39 < 5um)",
    "Minimum width violation (GDS41 < 2um)",
    "Minimum gap violation (GDS41 < 5um)",
}
OPTICAL_REQUIRED_CATEGORIES = REQUIRED_CATEGORIES - HEATER_RULE_CATEGORIES


def required_categories(scope: str) -> set[str]:
    if scope == "full":
        return set(REQUIRED_CATEGORIES)
    if scope == "optical":
        return set(OPTICAL_REQUIRED_CATEGORIES)
    raise ValueError(f"Unsupported CORNERSTONE pre-DRC scope: {scope!r}")


def audit_report(report_path: Path, scope: str = "full") -> dict[str, Any]:
    if not report_path.is_file():
        raise FileNotFoundError(f"CORNERSTONE pre-DRC report not found: {report_path}")

    root = ET.parse(report_path).getroot()
    if root.tag != "report-database":
        raise AssertionError(f"Unexpected KLayout report root: {root.tag!r}")

    top_cell = (root.findtext("top-cell") or "").strip()
    if not top_cell.startswith("Cell0_"):
        raise AssertionError(f"Pre-DRC report top cell does not match Cell0_ template: {top_cell!r}")

    categories_element = root.find("categories")
    items_element = root.find("items")
    if categories_element is None or items_element is None:
        raise AssertionError("KLayout report is missing categories or items sections.")

    category_names = [
        (element.findtext("name") or "").strip()
        for element in categories_element.findall("category")
    ]
    required = required_categories(scope)
    missing_categories = sorted(required - set(category_names))
    if missing_categories:
        raise AssertionError(
            "Pinned CORNERSTONE pre-DRC report is missing expected rule categories: "
            + "; ".join(missing_categories)
        )

    marker_items = list(items_element.findall(".//item"))
    warning_items: list[dict[str, str]] = []
    violation_items: list[dict[str, str]] = []

    # KLayout ReportDatabase versions may store a category name or an integer
    # category index on each item. Handle both forms conservatively.
    for item in marker_items:
        raw_category = (item.findtext("category") or "").strip()
        category_name = raw_category
        if raw_category.isdigit():
            index = int(raw_category)
            if 0 <= index < len(category_names):
                category_name = category_names[index]
        detail = (item.findtext("text") or item.findtext("comment") or "").strip()
        record = {"category": category_name or "UNKNOWN_CATEGORY", "detail": detail}
        if category_name.startswith("WARNING:"):
            warning_items.append(record)
        else:
            violation_items.append(record)

    if violation_items:
        status = "PRE_DRC_RULE_MARKERS_PRESENT_REVIEW_REQUIRED"
    elif warning_items:
        status = "PRE_DRC_NO_RULE_VIOLATIONS_WARNINGS_PRESENT_REVIEW_REQUIRED"
    else:
        status = "PUBLIC_PDK_PRE_DRC_ZERO_MARKERS"

    return {
        "status": status,
        "scope": scope,
        "required_categories": sorted(required),
        "fabrication_ready": False,
        "top_cell": top_cell,
        "category_count": len(category_names),
        "marker_item_count": len(marker_items),
        "rule_violation_count": len(violation_items),
        "warning_count": len(warning_items),
        "required_rule_categories_present": True,
        "categories": category_names,
        "rule_violations": violation_items,
        "warnings": warning_items,
        "report_file": str(report_path),
        "interpretation": (
            "This validates only the marker database from the pinned public CORNERSTONE "
            "SiN300 pre-DRC macro. It is not CORNERSTONE's full foundry DRC, design review, "
            "LVS, optical qualification, thermal qualification, or fabrication approval."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--scope",
        choices=("full", "optical"),
        default="full",
        help="Use full layer checks for the combined candidate or optical-only checks for a 203/204 coupon.",
    )
    args = parser.parse_args()

    result = audit_report(args.report, scope=args.scope)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(
        "CORNERSTONE public SiN300 pre-DRC marker audit: "
        f"{result['status']} "
        f"(rule violations={result['rule_violation_count']}, "
        f"warnings={result['warning_count']})"
    )
    if result["rule_violations"]:
        print("CORNERSTONE pre-DRC rule marker details:")
        for marker in result["rule_violations"]:
            print(f"  {marker['category']}: {marker['detail']}")
    if result["warnings"]:
        print("CORNERSTONE pre-DRC warning marker details:")
        for marker in result["warnings"]:
            print(f"  {marker['category']}: {marker['detail']}")
    if result["rule_violation_count"]:
        return 2
    if result["warning_count"]:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
