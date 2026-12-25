from __future__ import annotations

import unittest

from tools.build_sin300_measurement_readiness import AUDITS, build_report


class SiN300MeasurementReadinessTests(unittest.TestCase):
    def _passing_results(self):
        return {
            name: {"status": f"{name.upper()}_STRUCTURE_PASS", "fabrication_ready": False}
            for name, _ in AUDITS
        }

    def test_all_design_audits_aggregate_without_claiming_fabrication_readiness(self):
        report = build_report(self._passing_results())
        self.assertEqual(report["status"], "MEASUREMENT_DESIGN_AUDITS_PASS")
        self.assertEqual(report["audit_count"], 4)
        self.assertEqual(report["passed_audit_count"], 4)
        self.assertFalse(report["fabrication_ready"])
        self.assertFalse(report["physical_measurements_available"])
        self.assertFalse(report["foundry_approval_obtained"])

    def test_failed_or_incomplete_audit_blocks_aggregate(self):
        results = self._passing_results()
        first = next(iter(results))
        results[first] = {"status": "STRUCTURE_FAIL", "fabrication_ready": False}
        report = build_report(results)
        self.assertEqual(report["status"], "MEASUREMENT_DESIGN_AUDIT_BLOCKED")
        self.assertEqual(report["passed_audit_count"], 3)
        self.assertFalse(report["fabrication_ready"])

    def test_missing_audit_is_rejected(self):
        results = self._passing_results()
        results.pop(next(iter(results)))
        with self.assertRaises(ValueError):
            build_report(results)


if __name__ == "__main__":
    unittest.main()
