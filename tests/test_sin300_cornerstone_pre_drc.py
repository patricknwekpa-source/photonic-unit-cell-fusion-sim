"""Tests for parsing CORNERSTONE KLayout pre-DRC marker databases."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import audit_sin300_cornerstone_pre_drc as drc_audit  # noqa: E402


def report_xml(items: str = "", categories: set[str] | None = None) -> str:
    names = categories if categories is not None else drc_audit.REQUIRED_CATEGORIES
    categories_xml = "\n".join(
        f"<category><name>{name.replace('&', '&amp;').replace('<', '&lt;')}</name><description/><categories/></category>"
        for name in sorted(names)
    )
    return (
        "<?xml version='1.0'?>"
        "<report-database><description>DRC SiN</description>"
        "<top-cell>Cell0_INSTITUTION_PENDING_CANDIDATE</top-cell>"
        f"<categories>{categories_xml}</categories><items>{items}</items></report-database>"
    )


class CornerstonePreDRCAuditTests(unittest.TestCase):
    def audit_xml(self, xml: str, scope: str = "full"):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.lyrdb"
            path.write_text(xml, encoding="utf-8")
            return drc_audit.audit_report(path, scope=scope)

    def test_empty_marker_database_is_clean_full_pre_drc(self) -> None:
        result = self.audit_xml(report_xml())
        self.assertEqual(result["status"], "PUBLIC_PDK_PRE_DRC_ZERO_MARKERS")
        self.assertEqual(result["marker_item_count"], 0)
        self.assertEqual(result["rule_violation_count"], 0)
        self.assertEqual(result["warning_count"], 0)
        self.assertEqual(result["scope"], "full")
        self.assertFalse(result["fabrication_ready"])

    def test_optical_scope_allows_absent_heater_layer_categories(self) -> None:
        optical_categories = drc_audit.required_categories("optical")
        xml = report_xml(categories=optical_categories)
        result = self.audit_xml(xml, scope="optical")
        self.assertEqual(result["status"], "PUBLIC_PDK_PRE_DRC_ZERO_MARKERS")
        self.assertEqual(result["scope"], "optical")
        self.assertFalse(result["fabrication_ready"])

    def test_full_scope_still_requires_heater_categories(self) -> None:
        optical_categories = drc_audit.required_categories("optical")
        xml = report_xml(categories=optical_categories)
        with self.assertRaises(AssertionError):
            self.audit_xml(xml, scope="full")

    def test_optical_rule_markers_are_still_violations(self) -> None:
        xml = report_xml(
            "<item><category>Minimum gap violation (GDS203&lt;250nm)</category>"
            "<text>optical spacing marker</text></item>",
            categories=drc_audit.required_categories("optical"),
        )
        result = self.audit_xml(xml, scope="optical")
        self.assertEqual(result["rule_violation_count"], 1)
        self.assertEqual(result["status"], "PRE_DRC_RULE_MARKERS_PRESENT_REVIEW_REQUIRED")

    def test_rule_markers_are_classified_as_violations(self) -> None:
        xml = report_xml(
            "<item><category>Minimum gap violation (GDS39 &lt; 5um)</category>"
            "<text>spacing marker</text></item>"
        )
        result = self.audit_xml(xml)
        self.assertEqual(result["rule_violation_count"], 1)
        self.assertEqual(result["status"], "PRE_DRC_RULE_MARKERS_PRESENT_REVIEW_REQUIRED")

    def test_undercut_markers_are_reported_as_warnings(self) -> None:
        xml = report_xml(
            "<item><category>WARNING: Void-induced undercut notice in GDS203</category>"
            "<text>undercut notice</text></item>"
        )
        result = self.audit_xml(xml)
        self.assertEqual(result["warning_count"], 1)
        self.assertEqual(result["rule_violation_count"], 0)
        self.assertEqual(
            result["status"],
            "PRE_DRC_NO_RULE_VIOLATIONS_WARNINGS_PRESENT_REVIEW_REQUIRED",
        )


if __name__ == "__main__":
    unittest.main()
