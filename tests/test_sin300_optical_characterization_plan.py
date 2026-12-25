from __future__ import annotations

import copy
import unittest

from tools.audit_sin300_optical_characterization_plan import load_inputs, validate_plan


class Sin300OpticalCharacterizationPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.process, cls.plan = load_inputs()

    def test_reference_contract_matches_pdk(self) -> None:
        report = validate_plan(self.process, self.plan)
        self.assertEqual(report["status"], "OPTICAL_CHARACTERIZATION_PLAN_CONTRACT_PASS")
        self.assertEqual(report["pdk_commit"], self.process["process"]["pdk_commit"])
        self.assertEqual(report["reference_wavelength_nm"], 1550.0)

    def test_cutback_is_increasing_and_repeated(self) -> None:
        cutback = self.plan["structures"]["waveguide_cutback"]
        lengths = cutback["straight_lengths_mm"]
        self.assertEqual(lengths, sorted(set(lengths)))
        self.assertGreaterEqual(cutback["repeats_per_length"], 3)

    def test_official_grating_hashes_and_ports_are_pinned(self) -> None:
        gc = self.plan["official_grating_coupler"]
        self.assertEqual(gc["gds_git_blob_sha"], "0be67914a4907d61f5765d9fce91ec383782cd35")
        self.assertEqual(gc["yaml_git_blob_sha"], "1670da633f32c875691099163861a6dc0067bc3a")
        self.assertEqual(gc["optical_mode"], "TE00")
        self.assertEqual(gc["coupling_angle_cladding_deg"], 13.7)

    def test_bend_sweep_respects_pdk_radius_reference(self) -> None:
        report = validate_plan(self.process, self.plan)
        self.assertIn(
            self.process["optical_reference"]["recommended_bend_radius_um"],
            report["bend_test_radii_um"],
        )

    def test_measurement_template_has_required_metadata(self) -> None:
        report = validate_plan(self.process, self.plan)
        self.assertEqual(
            report["measurement_template"],
            "experiments/optical_test_structures/measurement_template.csv",
        )

    def test_ring_resonator_gap_sweep_is_audited_and_not_released(self) -> None:
        ring = self.plan["structures"]["ring_resonator"]
        self.assertEqual(ring["candidate_bus_gap_sweep_um"], [0.5, 0.75, 1.0, 1.5, 2.0])
        self.assertEqual(ring["status"], "DESIGN_SWEEP_ONLY_FULL_WAVE_COUPLER_INPUT_REQUIRED")
        self.assertIn("full-wave", ring["mask_gate"].lower())
        changed = copy.deepcopy(self.plan)
        changed["structures"]["ring_resonator"]["candidate_bus_gap_sweep_um"] = [0.5, 1.0, 0.75]
        with self.assertRaises(ValueError):
            validate_plan(self.process, changed)

    def test_coupler_mask_generation_stays_blocked(self) -> None:
        couplers = self.plan["structures"]["directional_coupler"]
        self.assertIsNone(couplers["interaction_lengths_um"])
        self.assertIn("full-wave", couplers["mask_gate"].lower())
        self.assertEqual(couplers["full_wave_model"]["status"], "PROTOTYPE_IMPLEMENTED_NOT_QUALIFIED")
        self.assertEqual(couplers["full_wave_model"]["model_dimension"], 3)
        self.assertEqual(couplers["full_wave_model"]["implementation"]["solver"], "MEEP")
        self.assertFalse(couplers["full_wave_model"]["implementation"]["mesh_converged"])
        self.assertFalse(couplers["full_wave_model"]["implementation"]["complete_multiport_s_matrix"])

    def test_validator_rejects_non_monotonic_coupler_gap_sweep(self) -> None:
        changed = copy.deepcopy(self.plan)
        changed["structures"]["directional_coupler"]["candidate_edge_gap_sweep_um"] = [0.5, 1.0, 0.75]
        with self.assertRaises(ValueError):
            validate_plan(self.process, changed)

    def test_validator_rejects_missing_full_wave_convergence_requirement(self) -> None:
        changed = copy.deepcopy(self.plan)
        changed["structures"]["directional_coupler"]["full_wave_model"]["required_convergence_checks"].remove("power_balance")
        with self.assertRaises(ValueError):
            validate_plan(self.process, changed)

    def test_yaml_loader_rejects_duplicate_mapping_keys(self) -> None:
        from tools.audit_sin300_optical_characterization_plan import load_yaml_text
        with self.assertRaisesRegex(ValueError, "Duplicate YAML key"):
            load_yaml_text("plan:\n  mask_gate: first\n  mask_gate: second\n")

    def test_bend_coupon_candidate_is_complete_but_not_fabrication_ready(self) -> None:
        report = validate_plan(self.process, self.plan)
        bend = self.plan["structures"]["bend_loss"]
        layout = bend["candidate_layout"]
        self.assertEqual(report["bend_coupon_candidate_planned_devices"], 24)
        self.assertEqual(layout["planned_grating_coupler_count"], 48)
        self.assertEqual(layout["grating_core_overlap_um"], 1.0)
        self.assertEqual(bend["centerline_radii_um"], [30.0, 50.0, 80.0, 120.0])
        self.assertFalse(layout["package_aligned"])
        self.assertFalse(layout["fabrication_ready"])
        self.assertIsNone(layout["external_fibre_stage_angle_deg"])

    def test_validator_rejects_missing_grating_core_overlap(self) -> None:
        changed = copy.deepcopy(self.plan)
        changed["structures"]["bend_loss"]["candidate_layout"]["grating_core_overlap_um"] = 0.0
        with self.assertRaises(ValueError):
            validate_plan(self.process, changed)

    def test_bend_analyzer_requires_matched_cutback_reference(self) -> None:
        analysis = self.plan["bend_measurement_analysis"]
        self.assertTrue(analysis["requires_matched_cutback_reference"])
        self.assertFalse(analysis["fabricated_or_measured_data_committed"])

    def test_test_coupon_candidate_remains_individual_probe_only(self) -> None:
        layout = self.plan["candidate_layout"]
        self.assertEqual(layout["planned_device_count"], 20)
        self.assertEqual(layout["planned_grating_coupler_count"], 40)
        self.assertFalse(layout["package_aligned"])
        self.assertFalse(layout["fibre_array_pitch_assumed"])
        self.assertIsNone(layout["external_fibre_stage_angle_deg"])

    def test_specification_cannot_be_promoted_to_fabrication_ready(self) -> None:
        report = validate_plan(self.process, self.plan)
        self.assertFalse(report["fabrication_ready"])
        self.assertTrue(report["mask_geometry_generated"])
        self.assertFalse(report["final_composite_mask_generated"])

    def test_validator_rejects_pdk_mismatch(self) -> None:
        changed = copy.deepcopy(self.plan)
        changed["process_reference"]["pdk_commit"] = "not-the-pinned-commit"
        with self.assertRaises(ValueError):
            validate_plan(self.process, changed)

    def test_validator_rejects_missing_cutback_repeatability(self) -> None:
        changed = copy.deepcopy(self.plan)
        changed["structures"]["waveguide_cutback"]["repeats_per_length"] = 1
        with self.assertRaises(ValueError):
            validate_plan(self.process, changed)

    def test_validator_rejects_coupler_length_guess(self) -> None:
        changed = copy.deepcopy(self.plan)
        changed["structures"]["directional_coupler"]["interaction_lengths_um"] = [50, 100]
        with self.assertRaises(ValueError):
            validate_plan(self.process, changed)


if __name__ == "__main__":
    unittest.main()
