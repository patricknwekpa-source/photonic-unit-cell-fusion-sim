"""Tests for the MPW #14 architecture and layer-rule baseline."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cornerstone_mpw14_audit as audit  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class CornerstoneMPW14Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.process = yaml.safe_load((ROOT / "config" / "open_pdk_target.yaml").read_text(encoding="utf-8"))
        cls.arch = yaml.safe_load((ROOT / "config" / "open_pdk_architecture.yaml").read_text(encoding="utf-8"))

    def test_mpw14_design_area_grid_and_deadlines_are_recorded(self) -> None:
        mpw = self.process["mpw14"]["design_guidelines"]
        self.assertEqual(mpw["design_grid_nm"], 1)
        self.assertEqual(mpw["user_cell_area_mm"], [11.47, 15.45])
        self.assertEqual(mpw["sign_up_deadline"], "2027-01-20T23:59:00+00:00")
        self.assertEqual(mpw["design_submission_deadline"], "2027-02-17T23:59:00+00:00")

    def test_layer_203_and_204_conditional_rules_are_distinct(self) -> None:
        layers = self.process["mpw14"]
        self.assertEqual(layers["layer_203_light_field"]["minimum_width_without_length_restriction_um"], 0.35)
        self.assertEqual(layers["layer_204_dark_field"]["minimum_gap_without_length_restriction_um"], 0.35)

    def test_8_ring_candidate_uses_pdk_cross_section_and_reference_radius(self) -> None:
        report = audit.evaluate(self.process, self.arch)
        self.assertEqual(report["ring_count"], 8)
        self.assertEqual(report["candidate_ring_radius_um"], 80.0)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(statuses["ring_count_matches_simulation"], "PASS")
        self.assertEqual(statuses["waveguide_width_matches_pdk"], "PASS")
        self.assertEqual(statuses["bend_radius_reference"], "PASS")

    def test_intentional_coupling_is_not_mislabelled_as_drc_failure(self) -> None:
        report = audit.evaluate(self.process, self.arch)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(statuses["ring_ring_gap"], "INTENTIONAL_COUPLING_REVIEW")
        self.assertEqual(statuses["bus_ring_gap"], "INTENTIONAL_COUPLING_REVIEW")

    def test_no_tfln_or_rf_masks_are_claimed_for_sin300(self) -> None:
        report = audit.evaluate(self.process, self.arch)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(statuses["tfln_removed_from_mask_scope"], "PASS")
        self.assertEqual(statuses["on_chip_rf_modulator_removed"], "PASS")

    def test_architecture_is_not_released_until_heaters_and_couplers_are_validated(self) -> None:
        report = audit.evaluate(self.process, self.arch)
        self.assertEqual(report["status"], "BLOCKED")
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(statuses["thermal_heater_geometry"], "CANDIDATE_PENDING_THERMAL_OPTICAL_AND_FOUNDRY_REVIEW")
        self.assertEqual(statuses["coupling_validation"], "NOT_VALIDATED")
        self.assertEqual(statuses["top_cell_naming"], "INSTITUTION_NAME_REQUIRED")


if __name__ == "__main__":
    unittest.main()
