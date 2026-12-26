#!/usr/bin/env python3
"""Audit the host environment before a SiN300 3-D Meep convergence run.

This is a compatibility and telemetry check only. It deliberately does not
predict Meep memory consumption or certify that a host can complete a sweep.
Host telemetry is separated from cgroup/container limits so resource reports
do not mistake host capacity for the resources available to the runner process.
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
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MEMINFO_PATH = Path("/proc/meminfo")
PROC_CGROUP_PATH = Path("/proc/self/cgroup")
CGROUP_ROOT = Path("/sys/fs/cgroup")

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
    try:
        meminfo_lines = meminfo_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None, None
    for line in meminfo_lines:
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


def _read_int(path: Path) -> int | None:
    try:
        value = path.read_text(encoding="utf-8").strip()
        if not value or value == "max":
            return None
        parsed = int(value)
    except (OSError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def read_cgroup_memory(cgroup_dir: Path) -> dict[str, Any]:
    """Read cgroup v2/v1 memory limits and the current usage, when available."""
    v2_limit = cgroup_dir / "memory.max"
    v2_current = cgroup_dir / "memory.current"
    v1_limit = cgroup_dir / "memory.limit_in_bytes"
    v1_current = cgroup_dir / "memory.usage_in_bytes"

    if v2_limit.is_file():
        source = "cgroup_v2"
        try:
            limit_text = v2_limit.read_text(encoding="utf-8").strip()
        except OSError:
            return {
                "source": source,
                "status": "UNRESOLVED",
                "limit_bytes": None,
                "current_bytes": None,
                "available_bytes": None,
                "resolution_error": "cgroup v2 memory limit file is unreadable",
            }
        current = _read_int(v2_current)
        if limit_text == "max":
            limit = None
            unlimited = True
        else:
            try:
                limit = int(limit_text)
            except ValueError:
                limit = None
                unlimited = False
            else:
                unlimited = False
                if limit < 0:
                    limit = None
    elif v1_limit.is_file():
        source = "cgroup_v1"
        try:
            limit_text = v1_limit.read_text(encoding="utf-8").strip()
        except OSError:
            return {
                "source": source,
                "status": "UNRESOLVED",
                "limit_bytes": None,
                "current_bytes": None,
                "available_bytes": None,
                "resolution_error": "cgroup v1 memory limit file is unreadable",
            }
        try:
            raw_limit = int(limit_text)
        except ValueError:
            return {
                "source": source,
                "status": "INVALID",
                "limit_bytes": None,
                "current_bytes": _read_int(v1_current),
                "available_bytes": None,
            }
        if raw_limit < 0:
            return {
                "source": source,
                "status": "INVALID",
                "limit_bytes": None,
                "current_bytes": _read_int(v1_current),
                "available_bytes": None,
            }
        current = _read_int(v1_current)
        # The v1 kernel API uses a very large sentinel for "unlimited".
        unlimited = raw_limit >= 1 << 60
        limit = None if unlimited else raw_limit
    else:
        return {
            "source": "not_detected",
            "status": "NOT_DETECTED",
            "limit_bytes": None,
            "current_bytes": None,
            "available_bytes": None,
        }

    if limit is None:
        return {
            "source": source,
            "status": "UNLIMITED" if unlimited else "INVALID",
            "limit_bytes": None,
            "current_bytes": current,
            "available_bytes": None,
        }
    if current is None:
        status = "LIMIT_DETECTED_USAGE_UNAVAILABLE"
        available = None
    else:
        status = "LIMITED"
        available = max(0, limit - current)

    return {
        "source": source,
        "status": status,
        "limit_bytes": limit,
        "current_bytes": current,
        "available_bytes": available,
    }


def read_cgroup_cpu_quota(cgroup_dir: Path) -> dict[str, Any]:
    """Return the process cgroup CPU quota as a fractional CPU capacity."""
    v2_quota = cgroup_dir / "cpu.max"
    v1_quota = cgroup_dir / "cpu.cfs_quota_us"
    v1_period = cgroup_dir / "cpu.cfs_period_us"

    if v2_quota.is_file():
        try:
            fields = v2_quota.read_text(encoding="utf-8").split()
        except OSError:
            return {
                "source": "cgroup_v2",
                "status": "UNRESOLVED",
                "quota_cpus": None,
                "resolution_error": "cgroup v2 CPU quota file is unreadable",
            }
        if len(fields) != 2:
            return {"source": "cgroup_v2", "status": "INVALID", "quota_cpus": None}
        if fields[0] == "max":
            return {"source": "cgroup_v2", "status": "UNLIMITED", "quota_cpus": None}
        try:
            quota, period = int(fields[0]), int(fields[1])
        except ValueError:
            return {"source": "cgroup_v2", "status": "INVALID", "quota_cpus": None}
        if quota <= 0 or period <= 0:
            return {"source": "cgroup_v2", "status": "INVALID", "quota_cpus": None}
        return {
            "source": "cgroup_v2",
            "status": "LIMITED",
            "quota_cpus": quota / period,
        }

    if v1_quota.is_file() and v1_period.is_file():
        try:
            quota_text = v1_quota.read_text(encoding="utf-8").strip()
            period_text = v1_period.read_text(encoding="utf-8").strip()
        except OSError:
            return {
                "source": "cgroup_v1",
                "status": "UNRESOLVED",
                "quota_cpus": None,
                "resolution_error": "cgroup v1 CPU quota files are unreadable",
            }
        try:
            quota, period = int(quota_text), int(period_text)
        except ValueError:
            return {"source": "cgroup_v1", "status": "INVALID", "quota_cpus": None}
        if quota < 0:
            return {"source": "cgroup_v1", "status": "UNLIMITED", "quota_cpus": None}
        if quota == 0 or period <= 0:
            return {"source": "cgroup_v1", "status": "INVALID", "quota_cpus": None}
        return {
            "source": "cgroup_v1",
            "status": "LIMITED",
            "quota_cpus": quota / period,
        }

    return {"source": "not_detected", "status": "NOT_DETECTED", "quota_cpus": None}


def _safe_cgroup_directory(root: Path, membership_path: str) -> Path | None:
    """Resolve a process cgroup path without allowing it to escape its mount root."""
    root_resolved = root.resolve()
    relative = PurePosixPath(membership_path)
    if ".." in relative.parts:
        return None
    candidate = root_resolved.joinpath(
        *[part for part in relative.parts if part not in {"/", ""}]
    ).resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        return None
    return candidate if candidate.is_dir() else None


def _cgroup_ancestors(process_dir: Path, mount_root: Path) -> list[Path]:
    """Return cgroup directories from the current process up to the mount root."""
    root = mount_root.resolve()
    current = process_dir.resolve()
    if current != root and root not in current.parents:
        return []
    result: list[Path] = []
    while True:
        result.append(current)
        if current == root:
            break
        current = current.parent
    return result


def _aggregate_memory_limits(
    process_dir: Path | None,
    mount_root: Path,
    version: str,
    unresolved_reason: str | None = None,
) -> dict[str, Any]:
    if process_dir is None:
        return {
            "source": version,
            "status": "UNRESOLVED" if unresolved_reason else "NOT_DETECTED",
            "limit_bytes": None,
            "current_bytes": None,
            "available_bytes": None,
            **({"resolution_error": unresolved_reason} if unresolved_reason else {}),
        }
    records = [
        read_cgroup_memory(directory)
        for directory in _cgroup_ancestors(process_dir, mount_root)
    ]
    blocking_statuses = {item.get("status") for item in records} & {"INVALID", "UNRESOLVED"}
    if blocking_statuses:
        blocking_status = "INVALID" if "INVALID" in blocking_statuses else "UNRESOLVED"
        return {
            "source": version,
            "status": blocking_status,
            "limit_bytes": None,
            "current_bytes": None,
            "available_bytes": None,
            "ancestor_limits": records,
        }
    limited = [
        item for item in records
        if item.get("status") in {"LIMITED", "LIMIT_DETECTED_USAGE_UNAVAILABLE"}
    ]
    if not limited:
        status = "UNLIMITED" if any(item.get("status") == "UNLIMITED" for item in records) else "NOT_DETECTED"
        return {
            "source": version,
            "status": status,
            "limit_bytes": None,
            "current_bytes": None,
            "available_bytes": None,
            "ancestor_limits": records,
        }
    limits = [item["limit_bytes"] for item in limited if isinstance(item.get("limit_bytes"), int)]
    availables = [item["available_bytes"] for item in limited if isinstance(item.get("available_bytes"), int)]
    incomplete = any(item.get("available_bytes") is None for item in limited)
    return {
        "source": version,
        "status": "LIMIT_DETECTED_USAGE_UNAVAILABLE" if incomplete else "LIMITED",
        "limit_bytes": min(limits) if limits else None,
        "current_bytes": None,
        "available_bytes": None if incomplete or not availables else min(availables),
        "ancestor_limits": records,
    }


def _aggregate_cpu_quotas(
    process_dir: Path | None,
    mount_root: Path,
    version: str,
    unresolved_reason: str | None = None,
) -> dict[str, Any]:
    if process_dir is None:
        return {
            "source": version,
            "status": "UNRESOLVED" if unresolved_reason else "NOT_DETECTED",
            "quota_cpus": None,
            **({"resolution_error": unresolved_reason} if unresolved_reason else {}),
        }
    records = [
        read_cgroup_cpu_quota(directory)
        for directory in _cgroup_ancestors(process_dir, mount_root)
    ]
    blocking_statuses = {item.get("status") for item in records} & {"INVALID", "UNRESOLVED"}
    if blocking_statuses:
        blocking_status = "INVALID" if "INVALID" in blocking_statuses else "UNRESOLVED"
        return {
            "source": version,
            "status": blocking_status,
            "quota_cpus": None,
            "ancestor_quotas": records,
        }
    quotas = [
        float(item["quota_cpus"])
        for item in records
        if isinstance(item.get("quota_cpus"), (int, float))
    ]
    if quotas:
        return {
            "source": version,
            "status": "LIMITED",
            "quota_cpus": min(quotas),
            "ancestor_quotas": records,
        }
    status = "UNLIMITED" if any(item.get("status") == "UNLIMITED" for item in records) else "NOT_DETECTED"
    return {
        "source": version,
        "status": status,
        "quota_cpus": None,
        "ancestor_quotas": records,
    }


def read_self_cgroup_telemetry(
    proc_cgroup_path: Path = PROC_CGROUP_PATH,
    cgroup_root: Path = CGROUP_ROOT,
) -> dict[str, Any]:
    """Read cgroup v2 or v1 limits for the current process, including parent limits."""
    try:
        lines = proc_cgroup_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {
            "version": "unknown",
            "memory": {
                "source": "cgroup",
                "status": "UNRESOLVED",
                "limit_bytes": None,
                "current_bytes": None,
                "available_bytes": None,
                "resolution_error": "could not read /proc/self/cgroup",
            },
            "cpu": {
                "source": "cgroup",
                "status": "UNRESOLVED",
                "quota_cpus": None,
                "resolution_error": "could not read /proc/self/cgroup",
            },
        }

    unified_path: str | None = None
    controller_paths: dict[str, str] = {}
    for line in lines:
        fields = line.split(":", 2)
        if len(fields) != 3:
            continue
        hierarchy, controllers, membership = fields
        if hierarchy == "0" and not controllers:
            unified_path = membership
            break
        for controller in controllers.split(","):
            controller_paths[controller] = membership

    if unified_path is None and not controller_paths:
        unresolved = "cgroup membership file contained no parseable controller records"
        return {
            "version": "unknown",
            "memory": {
                "source": "cgroup",
                "status": "UNRESOLVED",
                "limit_bytes": None,
                "current_bytes": None,
                "available_bytes": None,
                "resolution_error": unresolved,
            },
            "cpu": {
                "source": "cgroup",
                "status": "UNRESOLVED",
                "quota_cpus": None,
                "resolution_error": unresolved,
            },
        }

    if unified_path is not None:
        process_dir = _safe_cgroup_directory(cgroup_root, unified_path)
        unresolved_reason = (
            "cgroup v2 membership path could not be mapped safely within the cgroup mount"
            if process_dir is None
            else None
        )
        return {
            "version": "v2",
            "memory": _aggregate_memory_limits(
                process_dir, cgroup_root, "cgroup_v2", unresolved_reason
            ),
            "cpu": _aggregate_cpu_quotas(
                process_dir, cgroup_root, "cgroup_v2", unresolved_reason
            ),
        }

    memory_path = controller_paths.get("memory")
    cpu_path = controller_paths.get("cpu") or controller_paths.get("cpuacct")
    memory_root = cgroup_root / "memory"
    cpu_roots = (cgroup_root / "cpu", cgroup_root / "cpu,cpuacct")
    memory_dir = (
        _safe_cgroup_directory(memory_root, memory_path)
        if memory_path is not None
        else None
    )
    cpu_dir = None
    cpu_mount_root: Path | None = None
    if cpu_path is not None:
        for root in cpu_roots:
            candidate = _safe_cgroup_directory(root, cpu_path)
            if candidate is not None:
                cpu_dir = candidate
                cpu_mount_root = root
                break

    memory_unresolved = (
        "cgroup v1 memory-controller membership could not be mapped safely"
        if memory_path is not None and memory_dir is None
        else None
    )
    cpu_unresolved = (
        "cgroup v1 CPU-controller membership could not be mapped safely"
        if cpu_path is not None and cpu_dir is None
        else None
    )
    return {
        "version": "v1" if controller_paths else "unknown",
        "memory": _aggregate_memory_limits(
            memory_dir, memory_root, "cgroup_v1", memory_unresolved
        ),
        "cpu": _aggregate_cpu_quotas(
            cpu_dir, cpu_mount_root or (cgroup_root / "cpu"), "cgroup_v1", cpu_unresolved
        ),
    }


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


def _effective_memory(
    host_total: int | None,
    host_available: int | None,
    cgroup_memory: dict[str, Any],
) -> tuple[int | None, int | None]:
    """Return conservative process-visible totals/availability, not host-only figures."""
    if cgroup_memory.get("status") in {"INVALID", "UNRESOLVED"}:
        return None, None
    limit = cgroup_memory.get("limit_bytes")
    cgroup_available = cgroup_memory.get("available_bytes")
    if isinstance(limit, int):
        total = min(host_total, limit) if isinstance(host_total, int) else limit
        if not isinstance(cgroup_available, int):
            return total, None
        available = (
            min(host_available, cgroup_available)
            if isinstance(host_available, int)
            else cgroup_available
        )
        return total, available
    return host_total, host_available


def _effective_cpu_capacity(
    cpu_count: int | None,
    affinity_count: int | None,
    cgroup_quota: float | None,
) -> float | None:
    candidates: list[float] = []
    if isinstance(affinity_count, int) and affinity_count > 0:
        candidates.append(float(affinity_count))
    elif isinstance(cpu_count, int) and cpu_count > 0:
        candidates.append(float(cpu_count))
    if isinstance(cgroup_quota, (int, float)) and cgroup_quota > 0:
        candidates.append(float(cgroup_quota))
    return min(candidates) if candidates else None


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
    cpu_affinity_count: int | None = None,
    cgroup: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build an audit document using conservative host and cgroup resource telemetry."""
    normalized_machine = machine.lower()
    cgroup_info = cgroup or {
        "version": "unknown",
        "memory": {"status": "NOT_DETECTED", "limit_bytes": None, "current_bytes": None, "available_bytes": None},
        "cpu": {"status": "NOT_DETECTED", "quota_cpus": None},
    }
    memory_cgroup = cgroup_info.get("memory", {})
    cpu_cgroup = cgroup_info.get("cpu", {})
    effective_total, effective_available = _effective_memory(
        total_memory_bytes, available_memory_bytes, memory_cgroup
    )
    effective_cpu = (
        None
        if cpu_cgroup.get("status") in {"INVALID", "UNRESOLVED"}
        else _effective_cpu_capacity(
            cpu_count,
            cpu_affinity_count,
            cpu_cgroup.get("quota_cpus"),
        )
    )

    checks = {
        "linux_host": system_name.lower() == "linux",
        "x86_64_host": normalized_machine in {"x86_64", "amd64"},
        "python_3_10_or_newer": tuple(python_version) >= (3, 10, 0),
        "cpu_count_available": (
            isinstance(cpu_count, int)
            and cpu_count >= 1
            and isinstance(effective_cpu, (int, float))
            and effective_cpu > 0
        ),
        "cgroup_cpu_quota_telemetry_valid": cpu_cgroup.get("status") not in {"INVALID", "UNRESOLVED"},
        "cgroup_memory_telemetry_valid": memory_cgroup.get("status") not in {"INVALID", "UNRESOLVED"},
        "memory_telemetry_available": (
            isinstance(effective_total, int)
            and effective_total > 0
            and isinstance(effective_available, int)
            and effective_available > 0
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

    resources = {
        "logical_cpu_count": cpu_count,
        "cpu_affinity_count": cpu_affinity_count,
        "cgroup_cpu_quota": cpu_cgroup.get("quota_cpus"),
        "effective_cpu_capacity": round(effective_cpu, 3) if effective_cpu is not None else None,
        "host_total_memory_bytes": total_memory_bytes,
        "host_available_memory_bytes": available_memory_bytes,
        "cgroup_memory_limit_bytes": memory_cgroup.get("limit_bytes"),
        "cgroup_memory_current_bytes": memory_cgroup.get("current_bytes"),
        "cgroup_memory_available_bytes": memory_cgroup.get("available_bytes"),
        "total_memory_bytes": effective_total,
        "available_memory_bytes": effective_available,
        "free_workspace_disk_bytes": free_disk_bytes,
        "host_total_memory_gib": gib(total_memory_bytes),
        "host_available_memory_gib": gib(available_memory_bytes),
        "cgroup_memory_limit_gib": gib(memory_cgroup.get("limit_bytes")),
        "cgroup_memory_available_gib": gib(memory_cgroup.get("available_bytes")),
        "total_memory_gib": gib(effective_total),
        "available_memory_gib": gib(effective_available),
        "free_workspace_disk_gib": gib(free_disk_bytes),
    }

    return {
        "schema_version": 3,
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
        "cgroup": cgroup_info,
        "resources": resources,
        "meep": meep,
        "checks": checks,
        "failed_checks": [name for name, passed in checks.items() if not passed],
        "interpretation": [
            "A passing report confirms only platform, interpreter, telemetry, and Meep API compatibility.",
            "Host memory and CPU counts are separated from cgroup/container limits; effective values use the tighter visible limit when available.",
            "If cgroup membership cannot be mapped or a required cgroup file cannot be read, telemetry is UNRESOLVED and host-only resources are not substituted.",
            "This audit does not estimate Meep RAM consumption, MPI scaling, wall time, or scratch-space needs.",
            "Available memory and free disk are point-in-time observations, not guarantees for the duration of a sweep.",
            "No Maxwell solve, numerical convergence decision, physical measurement, or fabrication qualification is performed.",
        ],
    }


def collect_report(workspace: Path) -> dict[str, Any]:
    host_total_memory, host_available_memory = read_linux_memory()
    try:
        free_disk = shutil.disk_usage(workspace).free
    except OSError:
        free_disk = None
    try:
        affinity_count = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        affinity_count = None

    cgroup = read_self_cgroup_telemetry()
    return build_report(
        system_name=platform.system(),
        machine=platform.machine(),
        python_version=tuple(sys.version_info[:3]),
        python_version_string=platform.python_version(),
        cpu_count=os.cpu_count(),
        cpu_affinity_count=affinity_count,
        total_memory_bytes=host_total_memory,
        available_memory_bytes=host_available_memory,
        free_disk_bytes=free_disk,
        meep=probe_meep(),
        cgroup=cgroup,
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
