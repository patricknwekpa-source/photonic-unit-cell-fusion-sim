#!/usr/bin/env python3
"""Audit the host environment before a SiN300 3-D Meep convergence run.

This is a compatibility and telemetry check only. It deliberately does not
predict Meep memory consumption or certify that a host can complete a sweep.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MEMINFO_PATH = Path("/proc/meminfo")

REQUIRED_MEEP_APIS = (
    "Simulation",
    "Vector3",
    "Medium",
    "Block",
    "Prism",
    "inf",
    "EigenModeSource",
    "GaussianSource",
    "PML",
    "FluxRegion",
    "stop_when_fields_decayed",
    "get_fluxes",
    "air",
    "X",
    "Ey",
)


def read_linux_memory(meminfo_path: Path = MEMINFO_PATH) -> tuple[int | None, int | None]:
    """Return total and available bytes from Linux /proc/meminfo."""
    if not meminfo_path.is_file():
        return None, None

    values: dict[str, int] = {}
    for line in meminfo_path.read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) < 2:
            continue
        key = fields[0].rstrip(":")
        if key not in {"MemTotal", "MemAvailable"}:
            continue
        try:
            amount = int(fields[1])
        except ValueError:
            continue
        unit = fields[2].lower() if len(fields) > 2 else ""
        multiplier = 1024 if unit in {"kb", "kib"} else 1
        values[key] = amount * multiplier

    return values.get("MemTotal"), values.get("MemAvailable")


def probe_meep(importer: Any = importlib.import_module) -> dict[str, Any]:
    """Import Meep and verify the API used by this repository's FDTD solver."""
    try:
        meep = importer("meep")
    except Exception as exc:  # record loader/runtime failures for the audit artifact
        return {
            "available": False,
            "version": None,
            "missing_apis": list(REQUIRED_MEEP_APIS),
            "modal_decomposition_api_available": False,
            "import_error": f"{type(exc).__name__}: {exc}",
        }

    missing = [name for name in REQUIRED_MEEP_APIS if not hasattr(meep, name)]
    simulation_type = getattr(meep, "Simulation", None)
    modal_api = callable(getattr(simulation_type, "get_eigenmode_coefficients", None))
    if not modal_api:
        missing.append("Simulation.get_eigenmode_coefficients")

    return {
        "available": True,
        "version": str(getattr(meep, "__version__", "version_not_exposed_by_package")),
        "missing_apis": missing,
        "modal_decomposition_api_available": modal_api,
        "import_error": None,
    }


def build_report(
    *,
    system_name: str,
    machine: str,
    python_version: tuple[int, int, int],
    python_version_string: str,
    cpu_count: int | None,
    total_memory_bytes: int | None,
    available_memory_bytes: int | None,
    free_disk_bytes: int | None,
    meep: dict[str, Any],
) -> dict[str, Any]:
    """Build a deterministic audit document from collected host telemetry."""
    normalized_machine = machine.lower()
    checks = {
        "linux_host": system_name.lower() == "linux",
        "x86_64_host": normalized_machine in {"x86_64", "amd64"},
        "python_3_10_or_newer": tuple(python_version) >= (3, 10, 0),
        "cpu_count_available": isinstance(cpu_count, int) and cpu_count >= 1,
        "memory_telemetry_available": (
            isinstance(total_memory_bytes, int)
            and total_memory_bytes > 0
            and isinstance(available_memory_bytes, int)
            and available_memory_bytes > 0
        ),
        "workspace_disk_telemetry_available": (
            isinstance(free_disk_bytes, int) and free_disk_bytes > 0
        ),
        "meep_importable": bool(meep.get("available")) and not meep.get("import_error"),
        "required_meep_apis_available": not meep.get("missing_apis"),
        "modal_decomposition_api_available": bool(
            meep.get("modal_decomposition_api_available")
        ),
    }
    compatible = all(checks.values())

    def gib(value: int | None) -> float | None:
        return round(value / (1024**3), 3) if isinstance(value, int) else None

    return {
        "schema_version": 1,
        "audit_id": "SIN300_3D_MEEP_RUNNER_ENVIRONMENT",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "PASS_COMPATIBILITY_ONLY" if compatible else "FAIL",
        "environment_compatible": compatible,
        "capacity_assessment": "NOT_ASSESSED",
        "simulation_executed": False,
        "fabrication_ready": False,
        "platform": {
            "system": system_name,
            "machine": machine,
            "python_version": python_version_string,
        },
        "resources": {
            "logical_cpu_count": cpu_count,
            "total_memory_bytes": total_memory_bytes,
            "available_memory_bytes": available_memory_bytes,
            "free_workspace_disk_bytes": free_disk_bytes,
            "total_memory_gib": gib(total_memory_bytes),
            "available_memory_gib": gib(available_memory_bytes),
            "free_workspace_disk_gib": gib(free_disk_bytes),
        },
        "meep": meep,
        "checks": checks,
        "failed_checks": [name for name, passed in checks.items() if not passed],
        "interpretation": [
            "A passing report confirms only platform, interpreter, telemetry, and Meep API compatibility.",
            "This audit does not estimate Meep RAM consumption, MPI scaling, wall time, or scratch-space needs.",
            "Available memory and free disk are point-in-time observations, not guarantees for the duration of a sweep.",
            "No Maxwell solve, numerical convergence decision, physical measurement, or fabrication qualification is performed.",
        ],
    }


def collect_report(workspace: Path) -> dict[str, Any]:
    total_memory, available_memory = read_linux_memory()
    try:
        free_disk = shutil.disk_usage(workspace).free
    except OSError:
        free_disk = None

    return build_report(
        system_name=platform.system(),
        machine=platform.machine(),
        python_version=tuple(sys.version_info[:3]),
        python_version_string=platform.python_version(),
        cpu_count=os.cpu_count(),
        total_memory_bytes=total_memory,
        available_memory_bytes=available_memory,
        free_disk_bytes=free_disk,
        meep=probe_meep(),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workspace",
        type=Path,
        default=ROOT,
        help="Workspace path whose filesystem free space should be reported.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional JSON report output path.",
    )
    args = parser.parse_args()

    report = collect_report(args.workspace.resolve())
    rendered = json.dumps(report, indent=2, sort_keys=True)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if report["environment_compatible"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
