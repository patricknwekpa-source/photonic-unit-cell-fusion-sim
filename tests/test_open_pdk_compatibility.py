"""Tests for CORNERSTONE SiN300 open-PDK compatibility screening."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import open_pdk_compatibility_audit as audit  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]


class OpenPdkCompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.profile = yaml.safe_load((ROOT / "config" / "open_pdk_target.yaml").read_text(encoding="utf-8"))
        cls.baseline = yaml.safe_load((ROOT / "config" / "baseline_params.yaml").read_text(encoding="utf-8"))

    def test_current_layout_is_blocked_for_sin300(self) -> None:
        report = audit.evaluate(self.profile, self.baseline)
        self.assertEqual(report["status"], "BLOCKED")
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(statuses["taper_tip"], "FAIL")
        self.assertEqual(statuses["ring_bend_radius_reference"], "MISMATCH")
        self.assertEqual(statuses["tfln_layer"], "UNSUPPORTED")
        self.assertEqual(statuses["rf_electrodes"], "UNSUPPORTED")

    def test_minimum_gap_is_only_a_geometric_rule(self) -> None:
        report = audit.evaluate(self.profile, self.baseline)
        finding = next(item for item in report["findings"] if item["check"] == "nominal_gap_rule")
        self.assertEqual(finding["status"], "PASS")
        self.assertIn("Coupling performance is not validated", finding["detail"])

    def test_pdk_reference_is_pinned(self) -> None:
        self.assertEqual(
            self.profile["process"]["pdk_commit"],
            "8ee990c9cfe779afababc51a16a87ba64b7daee1",
        )
        self.assertEqual(self.profile["optical_reference"]["nominal_waveguide_width_um"], 1.2)
        self.assertEqual(self.profile["optical_reference"]["minimum_bend_radius_um"], 30)


if __name__ == "__main__":
    unittest.main()
