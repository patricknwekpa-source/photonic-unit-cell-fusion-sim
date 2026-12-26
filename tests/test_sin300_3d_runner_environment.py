from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.audit_sin300_3d_runner_environment import (
    REQUIRED_MEEP_APIS,
    build_report,
    probe_meep,
    read_cgroup_cpu_quota,
    read_cgroup_memory,
    read_linux_memory,
    read_self_cgroup_telemetry,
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

    def test_reads_cgroup_v2_memory_limit_and_available_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            group = Path(temp_dir)
            (group / "memory.max").write_text(str(8 * 1024**3), encoding="utf-8")
            (group / "memory.current").write_text(str(3 * 1024**3), encoding="utf-8")
            result = read_cgroup_memory(group)

        self.assertEqual(result["source"], "cgroup_v2")
        self.assertEqual(result["status"], "LIMITED")
        self.assertEqual(result["limit_bytes"], 8 * 1024**3)
        self.assertEqual(result["available_bytes"], 5 * 1024**3)

    def test_cgroup_v2_max_is_reported_as_unlimited(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            group = Path(temp_dir)
            (group / "memory.max").write_text("max", encoding="utf-8")
            (group / "memory.current").write_text("4096", encoding="utf-8")
            result = read_cgroup_memory(group)
        self.assertEqual(result["status"], "UNLIMITED")
        self.assertIsNone(result["limit_bytes"])

    def test_invalid_cgroup_v2_memory_limit_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            group = Path(temp_dir)
            (group / "memory.max").write_text("not-a-limit", encoding="utf-8")
            (group / "memory.current").write_text("4096", encoding="utf-8")
            result = read_cgroup_memory(group)
        self.assertEqual(result["status"], "INVALID")
        self.assertIsNone(result["available_bytes"])

    def test_unreadable_cgroup_v2_memory_limit_is_unresolved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            group = Path(temp_dir)
            limit_file = group / "memory.max"
            limit_file.write_text(str(8 * 1024**3), encoding="utf-8")
            original_read_text = Path.read_text

            def deny_limit_file(path: Path, *args: object, **kwargs: object) -> str:
                if path == limit_file:
                    raise PermissionError("permission denied")
                return original_read_text(path, *args, **kwargs)  # type: ignore[arg-type]

            with patch.object(Path, "read_text", new=deny_limit_file):
                result = read_cgroup_memory(group)

        self.assertEqual(result["status"], "UNRESOLVED")
        self.assertIn("unreadable", result["resolution_error"])

    def test_unreadable_cgroup_v2_cpu_quota_is_unresolved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            group = Path(temp_dir)
            quota_file = group / "cpu.max"
            quota_file.write_text("150000 100000", encoding="utf-8")
            original_read_text = Path.read_text

            def deny_quota_file(path: Path, *args: object, **kwargs: object) -> str:
                if path == quota_file:
                    raise PermissionError("permission denied")
                return original_read_text(path, *args, **kwargs)  # type: ignore[arg-type]

            with patch.object(Path, "read_text", new=deny_quota_file):
                result = read_cgroup_cpu_quota(group)

        self.assertEqual(result["status"], "UNRESOLVED")
        self.assertIn("unreadable", result["resolution_error"])

    def test_reads_cgroup_v1_memory_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            group = Path(temp_dir)
            (group / "memory.limit_in_bytes").write_text(str(8 * 1024**3), encoding="utf-8")
            (group / "memory.usage_in_bytes").write_text(str(2 * 1024**3), encoding="utf-8")
            result = read_cgroup_memory(group)
        self.assertEqual(result["source"], "cgroup_v1")
        self.assertEqual(result["available_bytes"], 6 * 1024**3)

    def test_unreadable_cgroup_v1_memory_limit_is_unresolved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            group = Path(temp_dir)
            limit_file = group / "memory.limit_in_bytes"
            limit_file.write_text(str(8 * 1024**3), encoding="utf-8")
            original_read_text = Path.read_text

            def deny_limit_file(path: Path, *args: object, **kwargs: object) -> str:
                if path == limit_file:
                    raise PermissionError("permission denied")
                return original_read_text(path, *args, **kwargs)  # type: ignore[arg-type]

            with patch.object(Path, "read_text", new=deny_limit_file):
                result = read_cgroup_memory(group)

        self.assertEqual(result["status"], "UNRESOLVED")
        self.assertIn("unreadable", result["resolution_error"])

    def test_cgroup_v1_unlimited_memory_sentinel_is_not_treated_as_capacity(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            group = Path(temp_dir)
            (group / "memory.limit_in_bytes").write_text(str(1 << 61), encoding="utf-8")
            (group / "memory.usage_in_bytes").write_text("4096", encoding="utf-8")
            result = read_cgroup_memory(group)
        self.assertEqual(result["status"], "UNLIMITED")
        self.assertIsNone(result["limit_bytes"])

    def test_reads_cgroup_v2_cpu_quota_as_fractional_capacity(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            group = Path(temp_dir)
            (group / "cpu.max").write_text("150000 100000", encoding="utf-8")
            result = read_cgroup_cpu_quota(group)
        self.assertEqual(result["status"], "LIMITED")
        self.assertEqual(result["quota_cpus"], 1.5)

    def test_cgroup_v2_unlimited_cpu_quota(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            group = Path(temp_dir)
            (group / "cpu.max").write_text("max 100000", encoding="utf-8")
            result = read_cgroup_cpu_quota(group)
        self.assertEqual(result["status"], "UNLIMITED")
        self.assertIsNone(result["quota_cpus"])

    def test_reads_cgroup_v1_cpu_quota(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            group = Path(temp_dir)
            (group / "cpu.cfs_quota_us").write_text("250000", encoding="utf-8")
            (group / "cpu.cfs_period_us").write_text("100000", encoding="utf-8")
            result = read_cgroup_cpu_quota(group)
        self.assertEqual(result["source"], "cgroup_v1")
        self.assertEqual(result["quota_cpus"], 2.5)

    def test_aggregates_parent_and_child_cgroup_limits(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            parent = root / "jobs"
            child = parent / "worker"
            child.mkdir(parents=True)
            (parent / "memory.max").write_text(str(16 * 1024**3), encoding="utf-8")
            (parent / "memory.current").write_text(str(8 * 1024**3), encoding="utf-8")
            (parent / "cpu.max").write_text("250000 100000", encoding="utf-8")
            (child / "memory.max").write_text(str(12 * 1024**3), encoding="utf-8")
            (child / "memory.current").write_text(str(11 * 1024**3), encoding="utf-8")
            (child / "cpu.max").write_text("400000 100000", encoding="utf-8")
            membership = root / "proc-self-cgroup"
            membership.write_text("0::/jobs/worker\n", encoding="utf-8")

            result = read_self_cgroup_telemetry(membership, root)

        self.assertEqual(result["version"], "v2")
        self.assertEqual(result["memory"]["limit_bytes"], 12 * 1024**3)
        self.assertEqual(result["memory"]["available_bytes"], 1 * 1024**3)
        self.assertEqual(result["cpu"]["quota_cpus"], 2.5)

    def test_cgroup_path_cannot_escape_the_mount_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            membership = root / "proc-self-cgroup"
            membership.write_text("0::/../../tmp\n", encoding="utf-8")
            result = read_self_cgroup_telemetry(membership, root)
        self.assertEqual(result["memory"]["status"], "UNRESOLVED")
        self.assertEqual(result["cpu"]["status"], "UNRESOLVED")

    def test_missing_cgroup_membership_directory_is_unresolved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            membership = root / "proc-self-cgroup"
            membership.write_text("0::/jobs/runner\n", encoding="utf-8")
            result = read_self_cgroup_telemetry(membership, root)

        self.assertEqual(result["memory"]["status"], "UNRESOLVED")
        self.assertEqual(result["cpu"]["status"], "UNRESOLVED")
        self.assertIn("could not be mapped", result["memory"]["resolution_error"])

    def test_unmapped_cgroup_v1_controller_paths_are_unresolved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            membership = root / "proc-self-cgroup"
            membership.write_text("5:memory,cpu:/jobs/runner\n", encoding="utf-8")
            result = read_self_cgroup_telemetry(membership, root / "cgroup")

        self.assertEqual(result["version"], "v1")
        self.assertEqual(result["memory"]["status"], "UNRESOLVED")
        self.assertEqual(result["cpu"]["status"], "UNRESOLVED")

    def test_unreadable_proc_cgroup_is_unresolved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            missing = Path(temp_dir) / "missing-proc-cgroup"
            result = read_self_cgroup_telemetry(missing, Path(temp_dir))

        self.assertEqual(result["memory"]["status"], "UNRESOLVED")
        self.assertEqual(result["cpu"]["status"], "UNRESOLVED")

    def test_unparseable_proc_cgroup_is_unresolved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            membership = Path(temp_dir) / "proc-self-cgroup"
            membership.write_text("not-a-valid-controller-record\n", encoding="utf-8")
            result = read_self_cgroup_telemetry(membership, Path(temp_dir))

        self.assertEqual(result["memory"]["status"], "UNRESOLVED")
        self.assertEqual(result["cpu"]["status"], "UNRESOLVED")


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
            "cpu_affinity_count": 12,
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
        self.assertEqual(report["resources"]["effective_cpu_capacity"], 12.0)  # type: ignore[index]
        self.assertEqual(report["schema_version"], 3)

    def test_report_uses_cgroup_limits_instead_of_host_capacity(self) -> None:
        cgroup = {
            "version": "v2",
            "memory": {
                "status": "LIMITED",
                "limit_bytes": 16 * 1024**3,
                "current_bytes": 10 * 1024**3,
                "available_bytes": 6 * 1024**3,
            },
            "cpu": {"status": "LIMITED", "quota_cpus": 2.5},
        }
        report = self.make_report(
            total_memory_bytes=64 * 1024**3,
            available_memory_bytes=40 * 1024**3,
            cpu_affinity_count=8,
            cgroup=cgroup,
        )
        self.assertEqual(report["resources"]["total_memory_gib"], 16.0)  # type: ignore[index]
        self.assertEqual(report["resources"]["available_memory_gib"], 6.0)  # type: ignore[index]
        self.assertEqual(report["resources"]["effective_cpu_capacity"], 2.5)  # type: ignore[index]

    def test_missing_cgroup_usage_fails_closed_when_a_limit_exists(self) -> None:
        cgroup = {
            "version": "v2",
            "memory": {
                "status": "LIMIT_DETECTED_USAGE_UNAVAILABLE",
                "limit_bytes": 16 * 1024**3,
                "current_bytes": None,
                "available_bytes": None,
            },
            "cpu": {"status": "NOT_DETECTED", "quota_cpus": None},
        }
        report = self.make_report(cgroup=cgroup)
        self.assertIn("memory_telemetry_available", report["failed_checks"])
        self.assertIsNone(report["resources"]["available_memory_bytes"])  # type: ignore[index]

    def test_unresolved_cgroup_telemetry_fails_closed_without_host_fallback(self) -> None:
        cgroup = {
            "version": "v2",
            "memory": {
                "status": "UNRESOLVED",
                "limit_bytes": None,
                "current_bytes": None,
                "available_bytes": None,
            },
            "cpu": {"status": "UNRESOLVED", "quota_cpus": None},
        }
        report = self.make_report(cgroup=cgroup)

        self.assertIn("cgroup_memory_telemetry_valid", report["failed_checks"])
        self.assertIn("cgroup_cpu_quota_telemetry_valid", report["failed_checks"])
        self.assertIn("memory_telemetry_available", report["failed_checks"])
        self.assertIsNone(report["resources"]["total_memory_bytes"])  # type: ignore[index]
        self.assertIsNone(report["resources"]["available_memory_bytes"])  # type: ignore[index]
        self.assertIsNone(report["resources"]["effective_cpu_capacity"])  # type: ignore[index]
        self.assertFalse(report["environment_compatible"])

    def test_invalid_cgroup_memory_limit_fails_closed(self) -> None:
        cgroup = {
            "version": "v2",
            "memory": {"status": "INVALID", "limit_bytes": None, "available_bytes": None},
            "cpu": {"status": "UNLIMITED", "quota_cpus": None},
        }
        report = self.make_report(cgroup=cgroup)
        self.assertIn("cgroup_memory_telemetry_valid", report["failed_checks"])

    def test_invalid_cgroup_cpu_quota_fails_closed(self) -> None:
        cgroup = {
            "version": "v2",
            "memory": {"status": "UNLIMITED", "limit_bytes": None, "available_bytes": None},
            "cpu": {"status": "INVALID", "quota_cpus": None},
        }
        report = self.make_report(cgroup=cgroup)
        self.assertIn("cgroup_cpu_quota_telemetry_valid", report["failed_checks"])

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
