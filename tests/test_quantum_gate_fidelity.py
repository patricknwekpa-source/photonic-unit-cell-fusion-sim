from __future__ import annotations

import csv
import hashlib
import tempfile
import unittest
from pathlib import Path

import yaml

from tools.qualify_quantum_gate_fidelity import (
    average_gate_fidelity_from_channel,
    build_report,
    confidence_lower_bound,
    decide_gate,
    evidence_completeness,
    validate_process_tomography_matches_calibration,
    qualify_scenario,
    required_stage_parameter,
    simultaneous_one_sided_z,
    verify_numerical_reference,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load(
    (ROOT / "config" / "quantum_gate_fidelity.yaml").read_text(encoding="utf-8")
)


class QuantumGateFidelityQualificationTests(unittest.TestCase):
    def test_process_tomography_bootstrap_requirement_is_10000(self) -> None:
        self.assertEqual(CONFIG["process_tomography"]["minimum_bootstrap_samples"], 10000)

    def test_ideal_cz_channel_has_unit_average_gate_fidelity(self) -> None:
        result = average_gate_fidelity_from_channel(1.0, 0.0, 0.0)
        self.assertAlmostEqual(
            result["conditional_average_gate_fidelity"], 1.0, places=14
        )

    def test_completely_depolarizing_channel_has_quarter_fidelity(self) -> None:
        result = average_gate_fidelity_from_channel(0.0, 0.0, 0.0)
        self.assertAlmostEqual(
            result["conditional_average_gate_fidelity"], 0.25, places=14
        )

    def test_phase_noise_decreases_average_gate_fidelity(self) -> None:
        ideal_phase = average_gate_fidelity_from_channel(1.0, 0.0, 0.0)
        noisy_phase = average_gate_fidelity_from_channel(1.0, 0.0, 0.1)
        self.assertLess(
            noisy_phase["conditional_average_gate_fidelity"],
            ideal_phase["conditional_average_gate_fidelity"],
        )

    def test_two_fusion_channels_compose_depolarizing_parameter(self) -> None:
        result = qualify_scenario(0.6, 0.98, 0.01, 0.0, 0.0, fusion_stages=2)
        self.assertAlmostEqual(
            result["combined_depolarizing_parameter"],
            result["depolarizing_parameter_per_fusion"] ** 2,
            places=14,
        )

    def test_kraus_reference_matches_closed_form_on_full_grid(self) -> None:
        result = verify_numerical_reference()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["cases_checked"], 108)
        self.assertLessEqual(
            result["maximum_analytic_vs_kraus_absolute_error"], 2.0e-12
        )
        self.assertLessEqual(
            result["maximum_kraus_trace_preservation_error"], 2.0e-12
        )

    def test_reported_scenario_is_not_mistaken_for_physical_acceptance(self) -> None:
        report = build_report(CONFIG)
        self.assertEqual(
            report["numerical_model_verification"]["status"], "PASS"
        )
        self.assertGreaterEqual(
            report["numerical_model_verification"]["agreement_fraction"],
            0.999999999,
        )
        self.assertLess(
            report["scenario_only_screen"]["metrics"][
                "conditional_average_gate_fidelity"
            ],
            0.99,
        )
        self.assertEqual(report["status"], "BLOCKED_MISSING_PHYSICAL_EVIDENCE")
        self.assertFalse(report["acceptance"]["passes_99_percent_gate"])
        self.assertFalse(report["acceptance"]["current_sin300_crow_demonstrated_as_quantum_gate"])

    def test_ninety_nine_percent_budget_is_not_met_by_legacy_defaults(self) -> None:
        report = build_report(CONFIG)
        budget = report["design_budget_for_target"]
        self.assertFalse(budget["current_visibility_and_pair_mean_can_meet_target"])
        self.assertGreater(
            budget["minimum_visibility_at_current_extra_pair_mean"], 1.0
        )
        self.assertAlmostEqual(
            budget["minimum_visibility_at_zero_extra_pairs"],
            0.9933109617,
            places=8,
        )
        self.assertAlmostEqual(
            budget["maximum_extra_pair_mean_at_perfect_visibility"],
            0.0033557551,
            places=8,
        )

    def test_required_stage_parameter_rejects_unreachable_phase_floor(self) -> None:
        required = required_stage_parameter(
            0.99, phase_mean_rad=0.0, phase_sigma_rad=0.5
        )
        self.assertIsNone(required)

    def test_confidence_z_is_bonferroni_corrected_for_six_estimates(self) -> None:
        z = simultaneous_one_sided_z(0.95, 6)
        self.assertAlmostEqual(z, 2.3939797998, places=9)
        self.assertGreater(z, 1.96)
        with self.assertRaises(ValueError):
            simultaneous_one_sided_z(0.95, 0)

    def test_confidence_bound_is_conservative(self) -> None:
        uncertainties = {
            "total_per_photon_efficiency": 0.01,
            "two_photon_visibility": 0.002,
            "extra_pair_mean_per_source": 0.0002,
            "phase_error_mean_rad": 0.001,
            "phase_error_sigma_rad": 0.001,
        }
        bound = confidence_lower_bound(
            visibility=0.998,
            extra_pair_mean=0.001,
            phase_mean_rad=0.0,
            phase_sigma_rad=0.0,
            total_efficiency=0.8,
            standard_uncertainties=uncertainties,
            confidence_z=1.96,
        )
        nominal = qualify_scenario(0.8, 0.998, 0.001, 0.0, 0.0)
        self.assertLess(
            bound, nominal["conditional_average_gate_fidelity"]
        )

    def test_gate_decision_needs_fidelity_and_success_bounds(self) -> None:
        status = decide_gate(
            target_fidelity=0.99,
            numerical_reference_passed=True,
            evidence_complete=True,
            missing_evidence=[],
            model_lower_bound=0.995,
            process_tomography_lower_bound=0.992,
            heralded_success_lower_bound=0.015,
            minimum_heralded_success_probability=0.01,
        )
        self.assertEqual(status, "PASS_99_PERCENT_CONFIDENCE_GATE")
        below = decide_gate(
            target_fidelity=0.99,
            numerical_reference_passed=True,
            evidence_complete=True,
            missing_evidence=[],
            model_lower_bound=0.995,
            process_tomography_lower_bound=0.989,
            heralded_success_lower_bound=0.015,
            minimum_heralded_success_probability=0.01,
        )
        self.assertEqual(below, "FAIL_BELOW_99_PERCENT_CONFIDENCE_TARGET")

    def test_gate_decision_rejects_low_success_even_with_99_percent_fidelity(self) -> None:
        status = decide_gate(
            target_fidelity=0.99,
            numerical_reference_passed=True,
            evidence_complete=True,
            missing_evidence=[],
            model_lower_bound=0.999,
            process_tomography_lower_bound=0.995,
            heralded_success_lower_bound=0.009,
            minimum_heralded_success_probability=0.01,
        )
        self.assertEqual(status, "FAIL_BELOW_HERALDED_SUCCESS_TARGET")

    def test_wilson_lower_bound_is_below_observed_probability(self) -> None:
        from tools.qualify_quantum_gate_fidelity import wilson_lower_bound
        lower = wilson_lower_bound(5000, 10000, 2.5)
        self.assertLess(lower, 0.5)
        self.assertGreater(lower, 0.48)

    def test_raw_data_hashes_are_verified_against_actual_files(self) -> None:
        import hashlib
        import tempfile

        from tools.qualify_quantum_gate_fidelity import _verify_dataset_file

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "calibration.csv"
            raw.write_text("calibration fixture\n", encoding="utf-8")
            digest = hashlib.sha256(raw.read_bytes()).hexdigest()
            ok, actual = _verify_dataset_file(root, "calibration.csv", digest)
            self.assertTrue(ok)
            self.assertEqual(actual, digest)
            mismatch, _ = _verify_dataset_file(root, "calibration.csv", "0" * 64)
            self.assertFalse(mismatch)
            traversal, _ = _verify_dataset_file(root, "../outside.csv", digest)
            self.assertFalse(traversal)
            missing, _ = _verify_dataset_file(root, "missing.csv", digest)
            self.assertFalse(missing)

    def _write_calibration_fixture(self, root: Path, sample_count: int = 100) -> dict:
        metadata = {
            "device_id": "DUT-01",
            "wafer_lot": "LOT-2026-01",
            "die_id": "DIE-007",
            "measurement_run_id": "RUN-01",
            "calibration_id": "CAL-01",
            "measurement_date": "2026-12-25T10:00:00Z",
            "chip_temperature_k": 300.0,
            "wavelength_nm": 1550.0,
            "polarization": "TE",
            "time_bin_separation_s": 2.0e-9,
        }
        calibration_path = root / "calibration.csv"
        fields = [
            "sample_id", "timestamp_utc", "sample_role", "reference_check_passed",
            *metadata.keys(), "total_per_photon_efficiency", "two_photon_visibility",
            "extra_pair_mean_per_source", "phase_error_mean_rad", "phase_error_sigma_rad",
        ]
        with calibration_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for index in range(sample_count):
                writer.writerow({
                    "sample_id": f"MEAS-{index:04d}",
                    "timestamp_utc": f"2026-12-25T10:{index // 60:02d}:{index % 60:02d}Z",
                    "sample_role": "DEVICE",
                    "reference_check_passed": "false",
                    **metadata,
                    "total_per_photon_efficiency": 0.80 + (index % 3) * 0.0001,
                    "two_photon_visibility": 0.999 - (index % 3) * 0.0001,
                    "extra_pair_mean_per_source": 0.001 + (index % 3) * 0.00001,
                    "phase_error_mean_rad": (index % 3 - 1) * 0.0001,
                    "phase_error_sigma_rad": 0.001 + (index % 3) * 0.00001,
                })
            writer.writerow({
                "sample_id": "REFERENCE-01",
                "timestamp_utc": "2026-12-25T10:02:00Z",
                "sample_role": "REFERENCE",
                "reference_check_passed": "true",
                **{**metadata, "device_id": "REFERENCE-DEVICE"},
                "total_per_photon_efficiency": "",
                "two_photon_visibility": "",
                "extra_pair_mean_per_source": "",
                "phase_error_mean_rad": "",
                "phase_error_sigma_rad": "",
            })
        tomography = root / "process_tomography.json"
        tomography.write_text('{"synthetic_test_only": true}\\n', encoding="utf-8")
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        evidence = {
            "source_class": "MEASURED_DEVICE_DATA",
            "measurement_dataset_path": calibration_path.name,
            "measurement_dataset_sha256": digest(calibration_path),
            "independent_measurement_samples": sample_count,
            "independent_reference_check_passed": True,
            **metadata,
            "process_tomography_input_path": tomography.name,
            "process_tomography_input_sha256": digest(tomography),
        }
        architecture = {
            "integration_status": "VERIFIED",
            "device_level_gate_test_passed": True,
            "reference_stack_qualified": True,
        }
        return {
            "metadata": metadata,
            "evidence": evidence,
            "architecture": architecture,
            "calibration_path": calibration_path,
        }

    def test_process_tomography_must_match_calibration_operating_point(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fixture = self._write_calibration_fixture(Path(directory))
            payload = {
                **fixture["metadata"],
                "chip_temperature_k": 300.1,
                "wavelength_nm": 1550.01,
                "polarization": "TE",
                "time_bin_separation_s": 2.0e-9,
            }
            validate_process_tomography_matches_calibration(
                payload,
                fixture["metadata"],
                {
                    "chip_temperature_k": 300.0,
                    "wavelength_nm": 1550.0,
                    "time_bin_separation_s": 2.0e-9,
                },
            )
            for field, wrong_value in (
                ("chip_temperature_k", 301.0),
                ("wavelength_nm", 1550.1),
                ("time_bin_separation_s", 2.1e-9),
                ("polarization", "TM"),
                ("device_id", "OTHER-DUT"),
                ("measurement_date", "2026-12-25T11:00:00Z"),
            ):
                bad_payload = {**payload, field: wrong_value}
                with self.subTest(field=field):
                    with self.assertRaises(ValueError):
                        validate_process_tomography_matches_calibration(
                            bad_payload,
                            fixture["metadata"],
                            {
                                "chip_temperature_k": 300.0,
                                "wavelength_nm": 1550.0,
                                "time_bin_separation_s": 2.0e-9,
                            },
                        )

    def test_raw_calibration_file_derives_means_and_standard_errors(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = self._write_calibration_fixture(root)
            complete, missing, verified = evidence_completeness(
                fixture["evidence"], fixture["architecture"], 100, evidence_root=root
            )
            self.assertTrue(complete, msg=missing)
            self.assertEqual(verified["independent_measurement_samples"], 100)
            self.assertAlmostEqual(verified["measured_values"]["two_photon_visibility"], 0.998901, places=10)
            self.assertGreaterEqual(
                verified["standard_uncertainties"]["two_photon_visibility"], 0.0
            )
            self.assertEqual(
                verified["verified_dataset_sha256"]["measurement_dataset_sha256"],
                fixture["evidence"]["measurement_dataset_sha256"],
            )

    def test_raw_calibration_digest_mismatch_blocks_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = self._write_calibration_fixture(root)
            fixture["evidence"]["measurement_dataset_sha256"] = "0" * 64
            complete, missing, _ = evidence_completeness(
                fixture["evidence"], fixture["architecture"], 100, evidence_root=root
            )
            self.assertFalse(complete)
            self.assertTrue(any("raw calibration dataset" in item for item in missing))

    def test_duplicate_or_insufficient_calibration_samples_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = self._write_calibration_fixture(root, sample_count=99)
            complete, missing, _ = evidence_completeness(
                fixture["evidence"], fixture["architecture"], 100, evidence_root=root
            )
            self.assertFalse(complete)
            self.assertTrue(any("100 independent measurement samples" in item for item in missing))

    def test_synthetic_or_missing_measurement_data_cannot_pass(self) -> None:
        report = build_report(CONFIG)
        self.assertFalse(report["measurement_evidence"]["complete"])
        self.assertGreater(
            len(report["measurement_evidence"]["missing_items"]), 0
        )
        self.assertIsNone(
            report["measurement_evidence"]["measured_confidence_bounds"]
        )
        self.assertIsNone(
            report["measurement_evidence"]["independent_choi_process_tomography_audit"]
        )

    def test_invalid_visibility_and_pair_mean_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            qualify_scenario(0.6, 1.01, 0.01, 0.0, 0.0)
        with self.assertRaises(ValueError):
            qualify_scenario(0.6, 0.98, -0.01, 0.0, 0.0)


if __name__ == "__main__":
    unittest.main()
