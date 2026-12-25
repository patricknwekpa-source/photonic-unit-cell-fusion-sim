#!/usr/bin/env python3
"""Validate measured two-qubit CZ process tomography using a normalized Choi matrix.

The input uses the convention J = (E tensor I)(|Phi><Phi|), where the output
system is the first subsystem and the reference/input system is the second.
The 16x16 Choi matrix must be trace one, completely positive and trace
preserving. Synthetic fixtures are permitted only by explicit unit-test flag
and can never produce physical_gate_pass=true.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "quantum_gate_fidelity.yaml"
D = 4
CHOI_DIM = D * D
CHOI_CONVENTION = "NORMALIZED_CHO_OUTPUT_TENSOR_REFERENCE_V1"


def _finite(value: Any, label: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite.")
    return number


def _complex_matrix(value: dict[str, Any], label: str) -> np.ndarray:
    if not isinstance(value, dict) or "real" not in value or "imag" not in value:
        raise ValueError(f"{label} must contain real and imag 16x16 arrays.")
    real = np.asarray(value["real"], dtype=float)
    imag = np.asarray(value["imag"], dtype=float)
    if real.shape != (CHOI_DIM, CHOI_DIM) or imag.shape != (CHOI_DIM, CHOI_DIM):
        raise ValueError(f"{label} must be a 16x16 matrix.")
    matrix = real + 1j * imag
    if not np.all(np.isfinite(matrix)):
        raise ValueError(f"{label} contains non-finite values.")
    return matrix


def ideal_cz_choi_vector() -> np.ndarray:
    """Return the normalized Choi state vector for diag(1,1,1,-1)."""
    unitary = np.diag([1.0, 1.0, 1.0, -1.0]).astype(complex)
    return unitary.reshape(-1) / math.sqrt(D)


def validate_choi(
    matrix: np.ndarray,
    label: str,
    *,
    hermitian_tolerance: float = 1.0e-8,
    trace_tolerance: float = 1.0e-8,
    cp_tolerance: float = 1.0e-8,
    trace_preserving_tolerance: float = 1.0e-5,
) -> dict[str, float]:
    """Check normalized Choi-state Hermiticity, trace, CP and TP constraints."""
    if matrix.shape != (CHOI_DIM, CHOI_DIM):
        raise ValueError(f"{label} must be 16x16.")
    if not np.all(np.isfinite(matrix)):
        raise ValueError(f"{label} contains non-finite entries.")
    hermitian_residual = float(np.linalg.norm(matrix - matrix.conj().T, ord="fro"))
    if hermitian_residual > hermitian_tolerance:
        raise ValueError(
            f"{label} is not Hermitian (residual {hermitian_residual:.3e})."
        )
    sym = (matrix + matrix.conj().T) / 2.0
    trace = np.trace(sym)
    if abs(trace.imag) > trace_tolerance or abs(float(trace.real) - 1.0) > trace_tolerance:
        raise ValueError(f"{label} must have unit trace.")
    eigenvalues = np.linalg.eigvalsh(sym)
    minimum_eigenvalue = float(eigenvalues.min())
    if minimum_eigenvalue < -cp_tolerance:
        raise ValueError(
            f"{label} is not completely positive (minimum eigenvalue "
            f"{minimum_eigenvalue:.3e})."
        )
    # Tensor indices are output, reference/input, output', reference'.
    tensor = sym.reshape(D, D, D, D)
    partial_trace_output = np.einsum("aiaj->ij", tensor)
    target = np.eye(D, dtype=complex) / D
    tp_residual = float(np.linalg.norm(partial_trace_output - target, ord="fro"))
    if tp_residual > trace_preserving_tolerance:
        raise ValueError(
            f"{label} is not trace preserving (residual {tp_residual:.3e})."
        )
    return {
        "hermitian_residual_fro": hermitian_residual,
        "trace_real": float(trace.real),
        "minimum_choi_eigenvalue": minimum_eigenvalue,
        "trace_preserving_residual_fro": tp_residual,
    }


def process_fidelity(matrix: np.ndarray) -> float:
    vector = ideal_cz_choi_vector()
    return float(np.real(np.vdot(vector, matrix @ vector)))


def average_gate_fidelity(matrix: np.ndarray) -> tuple[float, float]:
    """Return process fidelity and Haar-averaged two-qubit gate fidelity."""
    fidelity = min(1.0, max(0.0, process_fidelity(matrix)))
    return fidelity, (D * fidelity + 1.0) / (D + 1.0)


def percentile(values: list[float], percent: float) -> float:
    if not values or not 0.0 <= percent <= 100.0:
        raise ValueError("A non-empty sample and percentile in [0,100] are required.")
    ordered = sorted(float(value) for value in values)
    position = (len(ordered) - 1) * percent / 100.0
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return ordered[low]
    fraction = position - low
    return ordered[low] * (1.0 - fraction) + ordered[high] * fraction


def one_sided_z(confidence_level: float, family_size: int) -> float:
    from statistics import NormalDist

    if not 0.0 < confidence_level < 1.0 or family_size < 1:
        raise ValueError("Confidence level and family size are invalid.")
    alpha = (1.0 - confidence_level) / family_size
    return float(NormalDist().inv_cdf(1.0 - alpha))


def wilson_lower_bound(successes: int, attempts: int, z: float) -> float:
    if isinstance(successes, bool) or isinstance(attempts, bool):
        raise ValueError("Heralded counts must be integers.")
    if attempts <= 0 or successes < 0 or successes > attempts:
        raise ValueError("Invalid heralded success/attempt counts.")
    p = successes / attempts
    z2 = z * z
    denominator = 1.0 + z2 / attempts
    centre = p + z2 / (2.0 * attempts)
    radius = z * math.sqrt(
        p * (1.0 - p) / attempts + z2 / (4.0 * attempts * attempts)
    )
    return max(0.0, (centre - radius) / denominator)


def verify_raw_manifest(items: list[dict[str, Any]], base_dir: Path) -> list[dict[str, str]]:
    if not isinstance(items, list) or not items:
        raise ValueError("At least one raw_data_manifest entry is required.")
    root = base_dir.resolve()
    verified = []
    for item in items:
        relative = Path(str(item.get("path", "")))
        if not str(relative) or relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Raw-data manifest paths must be relative and cannot traverse parent directories.")
        path = (root / relative).resolve()
        if root not in path.parents or not path.is_file():
            raise ValueError(f"Raw measurement file is missing or outside evidence root: {relative}")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        expected = str(item.get("sha256", "")).lower()
        if len(expected) != 64 or actual != expected:
            raise ValueError(f"Raw measurement SHA-256 mismatch for {relative}.")
        verified.append({
            "path": relative.as_posix(),
            "sha256": actual,
            "description": str(item.get("description", "")),
        })
    return verified


def audit_dataset(
    payload: dict[str, Any],
    base_dir: Path,
    config: dict[str, Any] | None = None,
    *,
    allow_synthetic: bool = False,
) -> dict[str, Any]:
    if config is None:
        config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    gate = config["gate"]
    pt = config["process_tomography"]
    data_class = str(payload.get("data_class", ""))
    physical = data_class == "MEASURED_PHYSICAL_DEVICE"
    synthetic = allow_synthetic and data_class == "SYNTHETIC_SOFTWARE_TEST_FIXTURE"
    if not physical and not synthetic:
        raise ValueError("Process tomography requires data_class=MEASURED_PHYSICAL_DEVICE.")
    if payload.get("schema_version") != pt["schema_version"]:
        raise ValueError("Unsupported process-tomography schema_version.")
    if payload.get("gate_name") != "CZ":
        raise ValueError("This process-tomography audit accepts only a CZ gate.")
    if payload.get("choi_convention") != pt["choi_convention"]:
        raise ValueError("Unexpected Choi convention or subsystem ordering.")

    for field in (
        "device_id", "wafer_lot", "die_id", "measurement_run_id",
        "calibration_id", "measurement_date",
    ):
        if not str(payload.get(field, "")).strip():
            raise ValueError(f"Missing process-tomography provenance field: {field}.")
    try:
        measured_at = datetime.fromisoformat(
            str(payload["measurement_date"]).replace("Z", "+00:00")
        )
    except ValueError as exc:
        raise ValueError("measurement_date must be an ISO-8601 timestamp.") from exc
    if measured_at.tzinfo is None:
        raise ValueError("measurement_date must include a timezone offset.")
    temperature = _finite(payload["chip_temperature_k"], "chip_temperature_k")
    if temperature <= 0.0:
        raise ValueError("chip_temperature_k must be positive Kelvin.")
    if payload.get("polarization") != gate["expected_polarization"]:
        raise ValueError("Process-tomography polarization is outside the configured gate basis.")
    wavelength = _finite(payload["wavelength_nm"], "wavelength_nm")
    if abs(wavelength - float(gate["nominal_wavelength_nm"])) > float(gate["wavelength_tolerance_nm"]):
        raise ValueError("Process-tomography wavelength is outside the configured gate band.")
    time_bin = _finite(payload["time_bin_separation_s"], "time_bin_separation_s")
    if abs(time_bin - float(gate["nominal_time_bin_separation_s"])) > float(gate["time_bin_separation_tolerance_s"]):
        raise ValueError("Process-tomography time-bin separation is outside the configured tolerance.")

    attempts = payload["total_gate_attempts"]
    successes = payload["clean_herald_successes"]
    if isinstance(attempts, bool) or not isinstance(attempts, int):
        raise ValueError("total_gate_attempts must be an integer.")
    if isinstance(successes, bool) or not isinstance(successes, int):
        raise ValueError("clean_herald_successes must be an integer.")
    if attempts < int(gate["minimum_gate_attempts"]):
        raise ValueError("Too few gate attempts for the herald-success confidence gate.")
    if not 0 <= successes <= attempts:
        raise ValueError("clean_herald_successes must be between zero and total_gate_attempts.")

    raw_files = verify_raw_manifest(payload.get("raw_data_manifest", []), base_dir)
    tolerances = pt["choi_tolerances"]
    measured = _complex_matrix(payload["process_choi"], "process_choi")
    measured_checks = validate_choi(
        measured,
        "process_choi",
        hermitian_tolerance=float(tolerances["hermitian"]),
        trace_tolerance=float(tolerances["trace"]),
        cp_tolerance=float(tolerances["complete_positivity"]),
        trace_preserving_tolerance=float(tolerances["trace_preserving"]),
    )
    process_value, average_value = average_gate_fidelity(measured)

    bootstrap = payload.get("bootstrap_process_choi_samples")
    minimum_bootstrap = int(pt["minimum_bootstrap_samples"])
    if not isinstance(bootstrap, list) or len(bootstrap) < minimum_bootstrap:
        raise ValueError(f"At least {minimum_bootstrap} bootstrap Choi matrices are required.")
    averages = []
    minimum_eigenvalues = []
    maximum_tp_residual = []
    for index, item in enumerate(bootstrap):
        matrix = _complex_matrix(item, f"bootstrap_process_choi_samples[{index}]")
        check = validate_choi(
            matrix,
            f"bootstrap_process_choi_samples[{index}]",
            hermitian_tolerance=float(tolerances["hermitian"]),
            trace_tolerance=float(tolerances["trace"]),
            cp_tolerance=float(tolerances["complete_positivity"]),
            trace_preserving_tolerance=float(tolerances["trace_preserving"]),
        )
        _, sample_average = average_gate_fidelity(matrix)
        averages.append(sample_average)
        minimum_eigenvalues.append(check["minimum_choi_eigenvalue"])
        maximum_tp_residual.append(check["trace_preserving_residual_fro"])

    confidence = float(gate["confidence_level"])
    family_size = int(gate["confidence_family_size"])
    alpha_each = (1.0 - confidence) / family_size
    fidelity_lower = percentile(averages, alpha_each * 100.0)
    fidelity_upper = percentile(averages, (1.0 - alpha_each) * 100.0)
    z = one_sided_z(confidence, family_size)
    success_lower = wilson_lower_bound(successes, attempts, z)
    success_point = successes / attempts

    fidelity_target = float(gate["required_conditional_average_gate_fidelity"])
    success_target = float(gate["minimum_clean_herald_success_probability"])
    fidelity_pass = fidelity_lower >= fidelity_target
    success_pass = success_lower >= success_target
    physical_pass = physical and fidelity_pass and success_pass
    if physical:
        status = "PASS_99_PERCENT_PROCESS_TOMOGRAPHY" if physical_pass else "FAIL_OR_BELOW_99_PERCENT_PROCESS_TOMOGRAPHY"
    else:
        status = "SYNTHETIC_TEST_ONLY_NOT_PHYSICAL"

    return {
        "schema_version": "1.0",
        "status": status,
        "data_class": data_class,
        "physical_process_tomography_pass": bool(physical_pass),
        "device_id": payload["device_id"],
        "gate_name": "CZ",
        "wavelength_nm": wavelength,
        "polarization": payload["polarization"],
        "chip_temperature_k": temperature,
        "time_bin_separation_s": time_bin,
        "measurement_date": payload["measurement_date"],
        "fidelity_metric": "Haar-averaged two-qubit average gate fidelity from normalized Choi overlap with ideal CZ",
        "acceptance": {
            "confidence_level_one_sided_family_wise": confidence,
            "bonferroni_family_size": family_size,
            "average_gate_fidelity_target": fidelity_target,
            "average_gate_fidelity_point_estimate": average_value,
            "average_gate_fidelity_lower_confidence_bound": fidelity_lower,
            "average_gate_fidelity_upper_confidence_bound": fidelity_upper,
            "fidelity_gate_pass": bool(fidelity_pass),
            "minimum_clean_herald_success_probability": success_target,
            "clean_herald_success_probability_point_estimate": success_point,
            "clean_herald_success_probability_lower_confidence_bound": success_lower,
            "clean_herald_success_gate_pass": bool(success_pass),
            "total_gate_attempts": attempts,
            "clean_herald_successes": successes,
        },
        "process_metrics": {
            "process_fidelity": process_value,
            "average_gate_fidelity": average_value,
            "bootstrap_sample_count": len(averages),
            "minimum_bootstrap_choi_eigenvalue": min(minimum_eigenvalues),
            "maximum_bootstrap_trace_preserving_residual_fro": max(maximum_tp_residual),
            "measured_choi_validation": measured_checks,
        },
        "provenance": {
            "wafer_lot": payload["wafer_lot"],
            "die_id": payload["die_id"],
            "measurement_run_id": payload["measurement_run_id"],
            "calibration_id": payload["calibration_id"],
            "raw_data_files_sha256_verified": bool(raw_files),
            "raw_data_manifest": raw_files,
        },
        "limitations": [
            "Bootstrap Choi samples must be reconstructed from original detector counts by a documented pipeline.",
            "The result is conditional on a clean herald; loss and erasure are accounted for separately by the success gate.",
            "The process-tomography Choi matrix must use the documented normalized output-system tensor reference-input convention.",
            "Synthetic fixtures validate software only and can never set physical_process_tomography_pass=true.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "cz_process_tomography_audit.json")
    parser.add_argument("--allow-synthetic-test-fixture", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    report = audit_dataset(
        payload,
        args.input.parent,
        config,
        allow_synthetic=args.allow_synthetic_test_fixture,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Process-tomography audit: {report['status']}")
    print(f"Average gate fidelity: {report['acceptance']['average_gate_fidelity_point_estimate']:.8f}")
    print(f"Family-wise lower bound: {report['acceptance']['average_gate_fidelity_lower_confidence_bound']:.8f}")
    print(f"Clean-herald lower bound: {report['acceptance']['clean_herald_success_probability_lower_confidence_bound']:.8f}")
    return 0 if report["physical_process_tomography_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
