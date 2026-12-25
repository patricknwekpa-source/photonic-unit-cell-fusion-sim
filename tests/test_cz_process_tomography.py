from __future__ import annotations

import copy
import hashlib
import tempfile
import unittest
from pathlib import Path

import numpy as np
import yaml

from tools.audit_cz_process_tomography import (
    CHOI_CONVENTION,
    D,
    audit_dataset,
    average_gate_fidelity,
    validate_choi,
    wilson_lower_bound,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load(
    (ROOT / "config" / "quantum_gate_fidelity.yaml").read_text(encoding="utf-8")
)
TEST_CONFIG = copy.deepcopy(CONFIG)
TEST_CONFIG["process_tomography"]["minimum_bootstrap_samples"] = 500


def choi_from_unitary(unitary: np.ndarray) -> np.ndarray:
    vector = unitary.reshape(-1) / np.sqrt(D)
    return np.outer(vector, vector.conj())


def matrix_json(matrix: np.ndarray) -> dict:
    return {"real": matrix.real.tolist(), "imag": matrix.imag.tolist()}


def synthetic_payload(directory: Path, *, target_fidelity: float = 1.0) -> dict:
    ideal = choi_from_unitary(np.diag([1.0, 1.0, 1.0, -1.0]).astype(complex))
    depolarizing = np.eye(16, dtype=complex) / 16.0
    process_fidelity = (5.0 * target_fidelity - 1.0) / 4.0
    mixture = (process_fidelity - 1.0 / 16.0) / (15.0 / 16.0)
    mixture = min(1.0, max(0.0, mixture))
    estimate = mixture * ideal + (1.0 - mixture) * depolarizing

    raw_file = directory / "detector_counts.csv"
    raw_file.write_text("synthetic test fixture only\n", encoding="utf-8")
    raw_hash = hashlib.sha256(raw_file.read_bytes()).hexdigest()
    return {
        "schema_version": "1.0",
        "data_class": "SYNTHETIC_SOFTWARE_TEST_FIXTURE",
        "gate_name": "CZ",
        "choi_convention": CHOI_CONVENTION,
        "device_id": "SYNTHETIC_ONLY",
        "wafer_lot": "SYNTHETIC_ONLY",
        "die_id": "SYNTHETIC_ONLY",
        "measurement_run_id": "SYNTHETIC_ONLY",
        "calibration_id": "SYNTHETIC_ONLY",
        "measurement_date": "2026-12-25T12:00:00Z",
        "chip_temperature_k": 293.15,
        "polarization": "TE",
        "wavelength_nm": 1550.0,
        "time_bin_separation_s": 2.0e-9,
        "total_gate_attempts": 10000,
        "clean_herald_successes": 5000,
        "process_choi": matrix_json(estimate),
        "bootstrap_process_choi_samples": [
            matrix_json(estimate) for _ in range(500)
        ],
        "raw_data_manifest": [
            {
                "path": "detector_counts.csv",
                "sha256": raw_hash,
                "description": "Synthetic detector counts; software test only.",
            }
        ],
    }


class CZProcessTomographyAuditTests(unittest.TestCase):
    def test_physical_config_uses_high_resolution_bootstrap_tail(self) -> None:
        self.assertEqual(CONFIG["process_tomography"]["minimum_bootstrap_samples"], 10000)
        self.assertEqual(CONFIG["gate"]["confidence_family_size"], 7)

    def test_ideal_cz_choi_has_unit_average_gate_fidelity(self) -> None:
        ideal = choi_from_unitary(
            np.diag([1.0, 1.0, 1.0, -1.0]).astype(complex)
        )
        diagnostics = validate_choi(ideal, "ideal")
        process, average = average_gate_fidelity(ideal)
        self.assertAlmostEqual(process, 1.0, places=12)
        self.assertAlmostEqual(average, 1.0, places=12)
        self.assertGreaterEqual(diagnostics["minimum_choi_eigenvalue"], -1e-12)

    def test_identity_channel_is_not_misidentified_as_cz(self) -> None:
        identity = choi_from_unitary(np.eye(4, dtype=complex))
        _, average = average_gate_fidelity(identity)
        self.assertAlmostEqual(average, 0.4, places=12)

    def test_non_hermitian_choi_is_rejected(self) -> None:
        invalid = np.eye(16, dtype=complex) / 16.0
        invalid[0, 1] += 0.2j
        with self.assertRaises(ValueError):
            validate_choi(invalid, "non-hermitian")

    def test_non_completely_positive_choi_is_rejected(self) -> None:
        invalid = np.eye(16, dtype=complex) / 16.0
        invalid[0, 0] = -0.1
        invalid[1, 1] = 0.225
        with self.assertRaises(ValueError):
            validate_choi(invalid, "not-cp")

    def test_trace_preservation_is_checked(self) -> None:
        invalid = np.zeros((16, 16), dtype=complex)
        invalid[0, 0] = 1.0
        with self.assertRaises(ValueError):
            validate_choi(invalid, "not-tp")

    def test_synthetic_perfect_choi_exercises_logic_but_never_physical_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = synthetic_payload(Path(tmp))
            report = audit_dataset(
                payload, Path(tmp), TEST_CONFIG, allow_synthetic=True
            )
        self.assertEqual(report["status"], "SYNTHETIC_TEST_ONLY_NOT_PHYSICAL")
        self.assertFalse(report["physical_process_tomography_pass"])
        self.assertAlmostEqual(
            report["acceptance"]["average_gate_fidelity_lower_confidence_bound"],
            1.0,
            places=10,
        )

    def test_synthetic_subtarget_channel_does_not_pass_fidelity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = synthetic_payload(Path(tmp), target_fidelity=0.98)
            report = audit_dataset(
                payload, Path(tmp), TEST_CONFIG, allow_synthetic=True
            )
        self.assertFalse(report["acceptance"]["fidelity_gate_pass"])
        self.assertFalse(report["physical_process_tomography_pass"])

    def test_physical_data_class_is_required_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = synthetic_payload(Path(tmp))
            with self.assertRaises(ValueError):
                audit_dataset(payload, Path(tmp), TEST_CONFIG)

    def test_raw_manifest_hash_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = synthetic_payload(Path(tmp))
            payload["raw_data_manifest"][0]["sha256"] = "0" * 64
            with self.assertRaises(ValueError):
                audit_dataset(payload, Path(tmp), TEST_CONFIG, allow_synthetic=True)

    def test_raw_manifest_path_traversal_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = synthetic_payload(Path(tmp))
            payload["raw_data_manifest"][0]["path"] = "../outside.csv"
            with self.assertRaises(ValueError):
                audit_dataset(payload, Path(tmp), TEST_CONFIG, allow_synthetic=True)

    def test_wrong_polarization_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = synthetic_payload(Path(tmp))
            payload["polarization"] = "TM"
            with self.assertRaises(ValueError):
                audit_dataset(payload, Path(tmp), TEST_CONFIG, allow_synthetic=True)

    def test_bootstrap_sample_count_is_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = synthetic_payload(Path(tmp))
            payload["bootstrap_process_choi_samples"] = payload[
                "bootstrap_process_choi_samples"
            ][:499]
            with self.assertRaises(ValueError):
                audit_dataset(payload, Path(tmp), TEST_CONFIG, allow_synthetic=True)

    def test_low_success_rate_fails_even_when_fidelity_is_perfect(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = synthetic_payload(Path(tmp))
            payload["clean_herald_successes"] = 5
            report = audit_dataset(
                payload, Path(tmp), TEST_CONFIG, allow_synthetic=True
            )
        self.assertTrue(report["acceptance"]["fidelity_gate_pass"])
        self.assertFalse(report["acceptance"]["clean_herald_success_gate_pass"])
        self.assertFalse(report["physical_process_tomography_pass"])

    def test_heralded_success_count_must_be_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = synthetic_payload(Path(tmp))
            payload["clean_herald_successes"] = 10001
            with self.assertRaises(ValueError):
                audit_dataset(payload, Path(tmp), TEST_CONFIG, allow_synthetic=True)

    def test_wilson_lower_bound_is_below_observed_rate(self) -> None:
        lower = wilson_lower_bound(5000, 10000, 2.5)
        self.assertLess(lower, 0.5)
        self.assertGreater(lower, 0.48)


if __name__ == "__main__":
    unittest.main()
