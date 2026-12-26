from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools.audit_sin300_3d_runner_environment import (
    REQUIRED_MEEP_APIS,
    build_report,
    probe_meep,
    read_linux_memory,
)


class SiN300RunnerMemoryProbeTests(unittest.TestCase):
    def test_reads_linux_memtotal_and_memavailable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            meminfo = Path(temp_dir) / "meminfo"
            meminfo.write_text(
                "MemTotal:       131072000 kB\n"
                "MemFree:         1000000 kB\n"
                "MemAvailable:   98304000 kB\n",
                encoding="utf-8",
            )
            total, available = read_linux_memory(meminfo)

        self.assertEqual(total, 131072000 * 1024)
        self.assertEqual(available, 98304000 * 1024)

    def test_missing_meminfo_returns_unknown_values(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            total, available = read_linux_memory(Path(temp_dir) / "missing")
        self.assertIsNone(total)
        self.assertIsNone(available)

    def test_malformed_memory_values_are_not_fabricated(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            meminfo = Path(temp_dir) / "meminfo"
            meminfo.write_text(
                "MemTotal: unknown kB\nMemAvailable: 0 kB\n",
                encoding="utf-8",
            )
            total, available = read_linux_memory(meminfo)
        self.assertIsNone(total)
        self.assertEqual(available, 0)


class SiN300RunnerEnvironmentAuditTests(unittest.TestCase):
    @staticmethod
    def valid_meep_probe() -> dict[str, object]:
        return {
            "available": True,
            "version": "test-version",
            "missing_apis": [],
            "modal_decomposition_api_available": True,
            "import_error": None,
        }

    def make_report(self, **overrides: object) -> dict[str, object]:
        inputs: dict[str, object] = {
            "system_name": "Linux",
            "machine": "x86_64",
            "python_version": (3, 12, 1),
            "python_version_string": "3.12.1",
            "cpu_count": 16,
            "total_memory_bytes": 128 * 1024**3,
            "available_memory_bytes": 96 * 1024**3,
            "free_disk_bytes": 400 * 1024**3,
            "meep": self.valid_meep_probe(),
        }
        inputs.update(overrides)
        return build_report(**inputs)  # type: ignore[arg-type]

    def test_compatible_environment_passes_without_certifying_capacity(self) -> None:
        report = self.make_report()
        self.assertEqual(report["status"], "PASS_COMPATIBILITY_ONLY")
        self.assertTrue(report["environment_compatible"])
        self.assertEqual(report["capacity_assessment"], "NOT_ASSESSED")
        self.assertFalse(report["simulation_executed"])
        self.assertFalse(report["fabrication_ready"])
        self.assertEqual(report["failed_checks"], [])
        self.assertEqual(report["resources"]["available_memory_gib"], 96.0)  # type: ignore[index]

    def test_wrong_architecture_fails_compatibility(self) -> None:
        report = self.make_report(machine="aarch64")
        self.assertEqual(report["status"], "FAIL")
        self.assertFalse(report["environment_compatible"])
        self.assertIn("x86_64_host", report["failed_checks"])

    def test_missing_memory_telemetry_fails_closed(self) -> None:
        report = self.make_report(available_memory_bytes=None)
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("memory_telemetry_available", report["failed_checks"])

    def test_missing_meep_api_fails_compatibility(self) -> None:
        meep = self.valid_meep_probe()
        meep["missing_apis"] = ["Prism"]
        report = self.make_report(meep=meep)
        self.assertIn("required_meep_apis_available", report["failed_checks"])

    def test_old_python_version_fails_compatibility(self) -> None:
        report = self.make_report(python_version=(3, 9, 18))
        self.assertIn("python_3_10_or_newer", report["failed_checks"])

    def test_probe_meep_records_import_failure(self) -> None:
        def fail_import(_name: str) -> object:
            raise ImportError("Meep is not installed")

        result = probe_meep(fail_import)
        self.assertFalse(result["available"])
        self.assertIn("ImportError", result["import_error"])
        self.assertEqual(result["missing_apis"], list(REQUIRED_MEEP_APIS))

    def test_probe_meep_requires_infinite_extent_constant(self) -> None:
        class FakeSimulation:
            def get_eigenmode_coefficients(self) -> None:
                return None

        symbols = {name: object() for name in REQUIRED_MEEP_APIS}
        symbols.pop("inf")
        symbols["Simulation"] = FakeSimulation
        fake_module = SimpleNamespace(**symbols)

        result = probe_meep(lambda _name: fake_module)
        self.assertIn("inf", result["missing_apis"])

    def test_probe_meep_checks_solver_apis(self) -> None:
        class FakeSimulation:
            def get_eigenmode_coefficients(self) -> None:
                return None

        symbols = {name: object() for name in REQUIRED_MEEP_APIS}
        symbols["Simulation"] = FakeSimulation
        symbols["__version__"] = "fake-meep"
        fake_module = SimpleNamespace(**symbols)

        result = probe_meep(lambda _name: fake_module)
        self.assertTrue(result["available"])
        self.assertEqual(result["version"], "fake-meep")
        self.assertEqual(result["missing_apis"], [])
        self.assertTrue(result["modal_decomposition_api_available"])


if __name__ == "__main__":
    unittest.main()
