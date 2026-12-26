"""Tests for the MPW #14 architecture and layer-rule baseline."""

from __future__ import annotations

import copy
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
        cls.baseline = yaml.safe_load((ROOT / "config" / "baseline_params.yaml").read_text(encoding="utf-8"))
        cls.fdtd = yaml.safe_load((ROOT / "config" / "sin300_3d_curved_coupler_fdtd.yaml").read_text(encoding="utf-8"))

    def test_active_process_architecture_and_simulation_configs_agree(self) -> None:
        report = audit.evaluate(self.process, self.arch, self.baseline, self.fdtd)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(statuses["architecture_matches_active_process_route"], "PASS")
        self.assertEqual(statuses["simulation_baseline_matches_active_process_route"], "PASS")
        self.assertEqual(statuses["simulation_baseline_pdk_revision_matches"], "PASS")
        self.assertEqual(statuses["ring_count_matches_simulation"], "PASS")
        self.assertEqual(statuses["ring_radius_matches_simulation"], "PASS")
        self.assertEqual(statuses["3d_fdtd_model_pdk_revision_matches"], "PASS")
        self.assertEqual(statuses["ring_radius_matches_3d_fdtd_model"], "PASS")
        self.assertEqual(statuses["waveguide_width_matches_3d_fdtd_model"], "PASS")
        self.assertEqual(statuses["bus_ring_gap_matches_3d_fdtd_model"], "PASS")
        self.assertEqual(statuses["core_thickness_matches_pdk"], "PASS")
        self.assertEqual(statuses["box_thickness_matches_pdk"], "PASS")
        self.assertEqual(statuses["top_cladding_thickness_matches_pdk"], "PASS")
        self.assertEqual(statuses["3d_fdtd_wavelength_matches_architecture_and_pdk"], "PASS")
        self.assertEqual(statuses["simulation_baseline_wavelength_matches_architecture"], "PASS")
        self.assertEqual(statuses["simulation_reference_wavelength_matches_architecture"], "PASS")

    def test_process_architecture_route_mismatch_blocks_audit(self) -> None:
        process = copy.deepcopy(self.process)
        process["process"]["platform"] = "SiN450"
        report = audit.evaluate(process, self.arch, self.baseline, self.fdtd)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(statuses["architecture_matches_active_process_route"], "MISMATCH")

    def test_active_simulation_ring_count_drift_blocks_audit(self) -> None:
        baseline = copy.deepcopy(self.baseline)
        baseline["crow_circuit"]["physical"]["ring_count"] = 7
        report = audit.evaluate(self.process, self.arch, baseline, self.fdtd)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(statuses["ring_count_matches_simulation"], "MISMATCH")

    def test_active_simulation_radius_drift_blocks_audit(self) -> None:
        baseline = copy.deepcopy(self.baseline)
        baseline["crow_circuit"]["physical"]["ring_radius_m"] = 70e-6
        report = audit.evaluate(self.process, self.arch, baseline, self.fdtd)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(statuses["ring_radius_matches_simulation"], "MISMATCH")

    def test_3d_meep_geometry_and_pdk_revision_drift_block_audit(self) -> None:
        fdtd = copy.deepcopy(self.fdtd)
        fdtd["model"]["pdk_commit"] = "different-pdk-revision"
        fdtd["model"]["geometry"]["ring_radius_um"] = 70.0
        fdtd["model"]["geometry"]["core_width_um"] = 1.0
        fdtd["model"]["geometry"]["bus_ring_edge_gap_um"] = 0.7
        report = audit.evaluate(self.process, self.arch, self.baseline, fdtd)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(statuses["3d_fdtd_model_pdk_revision_matches"], "MISMATCH")
        self.assertEqual(statuses["ring_radius_matches_3d_fdtd_model"], "MISMATCH")
        self.assertEqual(statuses["waveguide_width_matches_3d_fdtd_model"], "MISMATCH")
        self.assertEqual(statuses["bus_ring_gap_matches_3d_fdtd_model"], "MISMATCH")

    def test_3d_meep_stack_and_wavelength_drift_block_audit(self) -> None:
        fdtd = copy.deepcopy(self.fdtd)
        fdtd["model"]["geometry"]["core_thickness_um"] = 0.31
        fdtd["model"]["geometry"]["box_thickness_um"] = 3.1
        fdtd["model"]["geometry"]["top_cladding_thickness_um"] = 2.1
        fdtd["model"]["simulation"]["wavelength_nm"] = 1549.0
        baseline = copy.deepcopy(self.baseline)
        baseline["fabrication_target"]["target_wavelength_nm"] = 1540.0
        baseline["project"]["reference_wavelength_m"] = 1.54e-6
        report = audit.evaluate(self.process, self.arch, baseline, fdtd)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(statuses["core_thickness_matches_pdk"], "MISMATCH")
        self.assertEqual(statuses["box_thickness_matches_pdk"], "MISMATCH")
        self.assertEqual(statuses["top_cladding_thickness_matches_pdk"], "MISMATCH")
        self.assertEqual(statuses["3d_fdtd_wavelength_matches_architecture_and_pdk"], "MISMATCH")
        self.assertEqual(statuses["simulation_baseline_wavelength_matches_architecture"], "MISMATCH")
        self.assertEqual(statuses["simulation_reference_wavelength_matches_architecture"], "MISMATCH")

    def test_missing_simulation_baseline_fails_closed(self) -> None:
        report = audit.evaluate(self.process, self.arch, None, self.fdtd)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(statuses["simulation_baseline_matches_active_process_route"], "MISSING_INPUT")
        self.assertEqual(statuses["ring_count_matches_simulation"], "MISSING_INPUT")
        self.assertEqual(statuses["ring_radius_matches_simulation"], "MISSING_INPUT")

    def test_missing_3d_meep_config_fails_closed(self) -> None:
        report = audit.evaluate(self.process, self.arch, self.baseline)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(statuses["3d_fdtd_model_pdk_revision_matches"], "MISSING_INPUT")
        self.assertEqual(statuses["ring_radius_matches_3d_fdtd_model"], "MISSING_INPUT")
        self.assertEqual(statuses["waveguide_width_matches_3d_fdtd_model"], "MISSING_INPUT")
        self.assertEqual(statuses["bus_ring_gap_matches_3d_fdtd_model"], "MISSING_INPUT")
        self.assertEqual(statuses["core_thickness_matches_pdk"], "MISSING_INPUT")
        self.assertEqual(statuses["box_thickness_matches_pdk"], "MISSING_INPUT")
        self.assertEqual(statuses["top_cladding_thickness_matches_pdk"], "MISSING_INPUT")
        self.assertEqual(statuses["3d_fdtd_wavelength_matches_architecture_and_pdk"], "MISSING_INPUT")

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
        report = audit.evaluate(self.process, self.arch, self.baseline, self.fdtd)
        self.assertEqual(report["ring_count"], 8)
        self.assertEqual(report["candidate_ring_radius_um"], 80.0)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(statuses["ring_count_matches_simulation"], "PASS")
        self.assertEqual(statuses["waveguide_width_matches_pdk"], "PASS")
        self.assertEqual(statuses["bend_radius_reference"], "PASS")

    def test_intentional_coupling_is_not_mislabelled_as_drc_failure(self) -> None:
        report = audit.evaluate(self.process, self.arch, self.baseline, self.fdtd)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(statuses["ring_ring_gap"], "INTENTIONAL_COUPLING_REVIEW")
        self.assertEqual(statuses["bus_ring_gap"], "INTENTIONAL_COUPLING_REVIEW")

    def test_no_tfln_or_rf_masks_are_claimed_for_sin300(self) -> None:
        report = audit.evaluate(self.process, self.arch, self.baseline, self.fdtd)
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(statuses["tfln_removed_from_mask_scope"], "PASS")
        self.assertEqual(statuses["on_chip_rf_modulator_removed"], "PASS")

    def test_architecture_is_not_released_until_heaters_and_couplers_are_validated(self) -> None:
        report = audit.evaluate(self.process, self.arch, self.baseline, self.fdtd)
        self.assertEqual(report["status"], "BLOCKED")
        statuses = {item["check"]: item["status"] for item in report["findings"]}
        self.assertEqual(statuses["thermal_heater_geometry"], "CANDIDATE_PENDING_THERMAL_OPTICAL_AND_FOUNDRY_REVIEW")
        self.assertEqual(statuses["coupling_validation"], "NOT_VALIDATED")
        self.assertEqual(statuses["top_cell_naming"], "INSTITUTION_NAME_REQUIRED")


if __name__ == "__main__":
    unittest.main()
