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


def choi_for_unitary(unitary: np.ndarray) -> np.ndarray:
    vector = unitary.reshape(-1) / np.sqrt(D)
    return np.outer(vector, vector.conj())


def matrix_json(matrix: np.ndarray) -> dict:
    return {"real": matrix.real.tolist(), "imag": matrix.imag.tolist()}


def build_payload(raw_dir: Path, fidelity: float = 1.0) -> dict:
    unitary = np.diag([1.0, 1.0, 1.0, -1.0]).astype(complex)
    ideal = choi_for_unitary(unitary)
    depolarizing = np.eye(16, dtype=complex) / 16.0
    # Mix the target CZ process with the completely depolarizing channel.
    process_fidelity = (5.0 * fidelity - 1.0) / 4.0
    mix = (process_fidelity - 1.0 / 16.0) / (15.0 / 16.0)
    mix = min(1.0, max(0.0, mix))
    estimate = mix * ideal + (1.0 - mix) * depolarizing
    raw = raw_dir / "raw_counts.csv"
    raw.write_text("synthetic fixture only\n", encoding="utf-8")
    digest = hashlib.sha256(raw.read_bytes()).hexdigest()
    return {
        "schema_version": "1.0",
        "data_class": "SYNTHETIC_SOFTWARE_TEST_FIXTURE",
        "gate_name": "CZ",
        "choi_convention": CHOI_CONVENTION,
        "device_id": "SYNTHETIC_FIXTURE",
        "wafer_lot": "SYNTHETIC_FIXTURE",
        "die_id": "SYNTHETIC_FIXTURE",
        "measurement_run_id": "SYNTHETIC_FIXTURE",
        "calibration_id": "SYNTHETIC_FIXTURE",
        "measurement_date": "2026-12-25T12:00:00Z",
        "chip_temperature_k": 293.15,
        "polarization": "TE",
        "time_bin_separation_s": 2.0e-9,
        "wavelength_nm": 1550.0,
        "total_attempts": 10000,
        "heralded_successes": 5000,
        "process_choi": matrix_json(estimate),
        "bootstrap_process_choi_samples": [matrix_json(estimate) for _ in range(500)],
        "raw_data_manifest": [{"path": "raw_counts.csv", "sha256": digest, "description": "Synthetic fixture; not measured data."}],
    }


class CZProcessTomographyGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = yaml.safe_load((ROOT / "config" / "quantum_gate_fidelity_gate.yaml").read_text())

    def test_ideal_cz_process_has_unit_fidelity(self) -> None:
        unitary = np.diag([1.0, 1.0, 1.0, -1.0]).astype(complex)
        choi = choi_for_unitary(unitary)
        diagnostics = validate_choi(choi, "ideal")
        process, average = average_gate_fidelity(choi)
        self.assertAlmostEqual(process, 1.0, places=12)
        self.assertAlmostEqual(average, 1.0, places=12)
        self.assertGreaterEqual(diagnostics["minimum_choi_eigenvalue"], -1e-12)

    def test_identity_is_not_misreported_as_cz(self) -> None:
        identity = choi_for_unitary(np.eye(4, dtype=complex))
        _, average = average_gate_fidelity(identity)
        self.assertAlmostEqual(average, 0.4, places=12)

    def test_synthetic_ideal_fixture_exercises_gate_but_never_passes_physical_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = audit_dataset(build_payload(Path(tmp)), Path(tmp), self.config, allow_synthetic=True)
        self.assertEqual(report["status"], "SYNTHETIC_FIXTURE_PASS_NOT_PHYSICAL")
        self.assertFalse(report["physical_gate_pass"])
        self.assertGreaterEqual(report["acceptance"]["average_gate_fidelity_lower_confidence_bound"], 0.99)

    def test_synthetic_subthreshold_fixture_fails_99_percent_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = audit_dataset(build_payload(Path(tmp), fidelity=0.98), Path(tmp), self.config, allow_synthetic=True)
        self.assertEqual(report["status"], "SYNTHETIC_FIXTURE_BELOW_TARGET_NOT_PHYSICAL")
        self.assertFalse(report["acceptance"]["fidelity_gate_pass"])

    def test_non_cptp_process_is_rejected(self) -> None:
        invalid = np.eye(16, dtype=complex) / 16.0
        invalid[0, 1] = 0.2
        with self.assertRaises(ValueError):
            validate_choi(invalid, "invalid")

    def test_synthetic_data_cannot_enter_physical_acceptance_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                audit_dataset(build_payload(Path(tmp)), Path(tmp), self.config)

    def test_wrong_polarization_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = build_payload(Path(tmp))
            payload["polarization"] = "TM"
            with self.assertRaises(ValueError):
                audit_dataset(payload, Path(tmp), self.config, allow_synthetic=True)

    def test_bad_raw_file_hash_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = build_payload(Path(tmp))
            payload["raw_data_manifest"][0]["sha256"] = "0" * 64
            with self.assertRaises(ValueError):
                audit_dataset(payload, Path(tmp), self.config, allow_synthetic=True)

    def test_wilson_lower_bound_is_below_observed_fraction(self) -> None:
        lower = wilson_lower_bound(5000, 10000)
        self.assertLess(lower, 0.5)
        self.assertGreater(lower, 0.48)


if __name__ == "__main__":
    unittest.main()
