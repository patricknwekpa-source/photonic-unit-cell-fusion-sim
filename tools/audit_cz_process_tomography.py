#!/usr/bin/env python3
"""Audit a measured two-qubit CZ process-tomography Choi matrix against a 99% gate target.

Input matrices use the normalized Choi convention J = (E tensor I)(|Phi><Phi|),
with output subsystem first and reference/input subsystem second. The Choi
matrix is 16 x 16 for a two-qubit channel. Process matrices and bootstrap
replicates must be trace-one, completely positive, and trace preserving.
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
CONFIG_PATH = ROOT / "config" / "quantum_gate_fidelity_gate.yaml"
D = 4
CHOI_DIM = D * D
TP_TOL = 1.0e-5
HERMITIAN_TOL = 1.0e-8
TRACE_TOL = 1.0e-8
CP_TOL = 1.0e-8
Z_ONE_SIDED_95 = 1.6448536269514722
CHOI_CONVENTION = "NORMALIZED_CHO_OUTPUT_TENSOR_REFERENCE_V1"


def _complex_matrix(value: dict[str, Any], label: str) -> np.ndarray:
    if not isinstance(value, dict) or "real" not in value or "imag" not in value:
        raise ValueError(f"{label} must contain real and imag 16x16 arrays.")
    real = np.asarray(value["real"], dtype=float)
    imag = np.asarray(value["imag"], dtype=float)
    if real.shape != (CHOI_DIM, CHOI_DIM) or imag.shape != (CHOI_DIM, CHOI_DIM):
        raise ValueError(f"{label} must be a 16x16 matrix.")
    matrix = real + 1j * imag
    if not np.all(np.isfinite(matrix)):
        raise ValueError(f"{label} contains non-finite entries.")
    return matrix


def _ideal_cz_choi_vector() -> np.ndarray:
    unitary = np.diag([1.0, 1.0, 1.0, -1.0]).astype(complex)
    return unitary.reshape(-1) / math.sqrt(D)


def validate_choi(
    matrix: np.ndarray,
    label: str,
    *,
    hermitian_tolerance: float = HERMITIAN_TOL,
    trace_tolerance: float = TRACE_TOL,
    cp_tolerance: float = CP_TOL,
    trace_preserving_tolerance: float = TP_TOL,
) -> dict[str, float]:
    if matrix.shape != (CHOI_DIM, CHOI_DIM):
        raise ValueError(f"{label} must be 16x16.")
    hermitian_residual = float(np.linalg.norm(matrix - matrix.conj().T, ord="fro"))
    if hermitian_residual > hermitian_tolerance:
        raise ValueError(f"{label} is not Hermitian (residual {hermitian_residual:.3e}).")
    sym = (matrix + matrix.conj().T) / 2.0
    trace = np.trace(sym)
    if abs(trace.imag) > trace_tolerance or abs(float(trace.real) - 1.0) > trace_tolerance:
        raise ValueError(f"{label} must have unit trace.")
    eigenvalues = np.linalg.eigvalsh(sym)
    min_eigenvalue = float(eigenvalues.min())
    if min_eigenvalue < -cp_tolerance:
        raise ValueError(f"{label} is not completely positive (minimum eigenvalue {min_eigenvalue:.3e}).")
    tensor = sym.reshape(D, D, D, D)  # output, reference, output', reference'
    partial_trace_output = np.einsum("aiaj->ij", tensor)
    target = np.eye(D, dtype=complex) / D
    tp_residual = float(np.linalg.norm(partial_trace_output - target, ord="fro"))
    if tp_residual > trace_preserving_tolerance:
        raise ValueError(f"{label} is not trace preserving (residual {tp_residual:.3e}).")
    return {
        "hermitian_residual_fro": hermitian_residual,
        "trace_real": float(trace.real),
        "minimum_choi_eigenvalue": min_eigenvalue,
        "trace_preserving_residual_fro": tp_residual,
    }


def average_gate_fidelity(matrix: np.ndarray) -> tuple[float, float]:
    """Return (process fidelity, average gate fidelity) against ideal CZ."""
    vector = _ideal_cz_choi_vector()
    process_fidelity = float(np.real(np.vdot(vector, matrix @ vector)))
    process_fidelity = min(1.0, max(0.0, process_fidelity))
    average = (D * process_fidelity + 1.0) / (D + 1.0)
    return process_fidelity, average


def wilson_lower_bound(successes: int, attempts: int) -> float:
    if attempts <= 0 or successes < 0 or successes > attempts:
        raise ValueError("Invalid heralded success/attempt counts.")
    p = successes / attempts
    z2 = Z_ONE_SIDED_95**2
    denominator = 1.0 + z2 / attempts
    centre = p + z2 / (2.0 * attempts)
    radius = Z_ONE_SIDED_95 * math.sqrt(
        p * (1.0 - p) / attempts + z2 / (4.0 * attempts**2)
    )
    return max(0.0, (centre - radius) / denominator)


def _percentile(values: list[float], percentile: float) -> float:
    if not values or not 0.0 <= percentile <= 100.0:
        raise ValueError("Percentile requires values and a percentile in [0, 100].")
    ordered = sorted(float(value) for value in values)
    position = (len(ordered) - 1) * percentile / 100.0
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


def _verify_raw_manifest(items: list[dict[str, Any]], base_dir: Path) -> list[dict[str, str]]:
    if not isinstance(items, list) or not items:
        raise ValueError("At least one raw_data_manifest entry is required.")
    verified = []
    base = base_dir.resolve()
    for index, item in enumerate(items):
        relative = Path(str(item["path"]))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Raw-data manifest paths must be relative and cannot traverse parent directories.")
        path = (base / relative).resolve()
        if base not in path.parents:
            raise ValueError("Raw-data manifest path escapes the dataset directory.")
        if not path.is_file():
            raise ValueError(f"Raw measurement file is missing: {relative}")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        expected = str(item["sha256"]).lower()
        if actual != expected:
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
    acceptance = config["acceptance"]
    data_class = str(payload.get("data_class", ""))
    is_physical = data_class == "MEASURED_PHYSICAL_DEVICE"
    if not is_physical and not (allow_synthetic and data_class == "SYNTHETIC_SOFTWARE_TEST_FIXTURE"):
        raise ValueError("Physical gate audit requires data_class=MEASURED_PHYSICAL_DEVICE.")
    if payload.get("schema_version") != "1.0":
        raise ValueError("Unsupported process-tomography schema_version.")
    if payload.get("gate_name") != "CZ":
        raise ValueError("This audit accepts only a CZ process.")
    if payload.get("choi_convention") != CHOI_CONVENTION:
        raise ValueError("Unexpected Choi convention or subsystem ordering.")
    for field in (
        "device_id", "wafer_lot", "die_id", "measurement_run_id",
        "calibration_id", "measurement_date",
    ):
        if not str(payload.get(field, "")).strip():
            raise ValueError(f"Missing required measurement provenance field: {field}.")
    try:
        measured_at = datetime.fromisoformat(str(payload["measurement_date"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("measurement_date must be an ISO-8601 timestamp.") from exc
    if measured_at.tzinfo is None:
        raise ValueError("measurement_date must include a timezone offset.")
    temperature_k = float(payload["chip_temperature_k"])
    if not math.isfinite(temperature_k) or temperature_k <= 0.0:
        raise ValueError("chip_temperature_k must be a finite positive Kelvin value.")
    if payload.get("polarization") != str(acceptance["expected_polarization"]):
        raise ValueError("Polarization does not match the configured gate measurement basis.")
    time_bin = float(payload["time_bin_separation_s"])
    nominal_time_bin = float(acceptance["nominal_time_bin_separation_s"])
    if not math.isfinite(time_bin) or abs(time_bin - nominal_time_bin) > float(acceptance["time_bin_separation_tolerance_s"]):
        raise ValueError("time_bin_separation_s is outside the configured operating-point tolerance.")
    wavelength = float(payload["wavelength_nm"])
    if not math.isfinite(wavelength) or abs(wavelength - float(acceptance["nominal_wavelength_nm"])) > float(acceptance["wavelength_tolerance_nm"]):
        raise ValueError("Measurement wavelength is outside the configured CZ gate band.")

    raw_files = _verify_raw_manifest(payload.get("raw_data_manifest", []), base_dir)
    validation_tolerances = {
        "hermitian_tolerance": float(acceptance["choi_hermitian_tolerance"]),
        "trace_tolerance": float(acceptance["choi_trace_tolerance"]),
        "cp_tolerance": float(acceptance["choi_complete_positivity_tolerance"]),
        "trace_preserving_tolerance": float(acceptance["choi_trace_preserving_tolerance"]),
    }
    measured = _complex_matrix(payload["process_choi"], "process_choi")
    measured_checks = validate_choi(measured, "process_choi", **validation_tolerances)
    process_fidelity, average = average_gate_fidelity(measured)

    samples = payload.get("bootstrap_process_choi_samples")
    minimum_bootstrap = int(acceptance["minimum_bootstrap_samples"])
    if not isinstance(samples, list) or len(samples) < minimum_bootstrap:
        raise ValueError(f"At least {minimum_bootstrap} bootstrap Choi matrices are required.")
    bootstrap_average = []
    bootstrap_min_eigen = []
    bootstrap_max_tp_residual = []
    for index, raw_sample in enumerate(samples):
        sample = _complex_matrix(raw_sample, f"bootstrap_process_choi_samples[{index}]")
        diagnostics = validate_choi(
            sample, f"bootstrap_process_choi_samples[{index}]", **validation_tolerances
        )
        _, sample_average = average_gate_fidelity(sample)
        bootstrap_average.append(sample_average)
        bootstrap_min_eigen.append(diagnostics["minimum_choi_eigenvalue"])
        bootstrap_max_tp_residual.append(diagnostics["trace_preserving_residual_fro"])

    lower_percentile = (1.0 - float(acceptance["confidence_level"])) * 100.0
    fidelity_lower = _percentile(bootstrap_average, lower_percentile)
    fidelity_upper = _percentile(bootstrap_average, 100.0 - lower_percentile)
    raw_attempts = payload["total_attempts"]
    raw_successes = payload["heralded_successes"]
    if isinstance(raw_attempts, bool) or not isinstance(raw_attempts, int):
        raise ValueError("total_attempts must be an integer count.")
    if isinstance(raw_successes, bool) or not isinstance(raw_successes, int):
        raise ValueError("heralded_successes must be an integer count.")
    attempts = raw_attempts
    successes = raw_successes
    if attempts < int(acceptance["minimum_total_attempts"]):
        raise ValueError("Insufficient total attempts for the configured confidence gate.")
    success_lower = wilson_lower_bound(successes, attempts)
    success_probability = successes / attempts

    target_fidelity = float(acceptance["average_gate_fidelity_target"])
    target_success = float(acceptance["heralded_success_probability_minimum"])
    fidelity_pass = fidelity_lower >= target_fidelity
    success_pass = success_lower >= target_success
    met = fidelity_pass and success_pass and is_physical
    if is_physical:
        status = "PASS_99_PERCENT_CZ_GATE_FIDELITY" if met else "FAIL_99_PERCENT_CZ_GATE_ACCEPTANCE"
    else:
        status = "SYNTHETIC_FIXTURE_PASS_NOT_PHYSICAL" if fidelity_pass and success_pass else "SYNTHETIC_FIXTURE_BELOW_TARGET_NOT_PHYSICAL"

    return {
        "schema_version": "1.0",
        "status": status,
        "data_class": data_class,
        "physical_gate_pass": bool(met),
        "device_id": payload["device_id"],
        "wavelength_nm": wavelength,
        "polarization": payload["polarization"],
        "chip_temperature_k": temperature_k,
        "time_bin_separation_s": time_bin,
        "measurement_date": payload["measurement_date"],
        "gate_name": "CZ",
        "fidelity_metric": "Haar-averaged two-qubit average gate fidelity from normalized Choi process fidelity",
        "confidence_method": "one-sided bootstrap percentile lower confidence bound",
        "confidence_level": float(acceptance["confidence_level"]),
        "acceptance": {
            "average_gate_fidelity_target": target_fidelity,
            "average_gate_fidelity_lower_confidence_bound": fidelity_lower,
            "average_gate_fidelity_point_estimate": average,
            "average_gate_fidelity_upper_confidence_bound": fidelity_upper,
            "heralded_success_probability_minimum": target_success,
            "heralded_success_probability_point_estimate": success_probability,
            "heralded_success_probability_wilson_lower_bound": success_lower,
            "fidelity_gate_pass": bool(fidelity_pass),
            "success_probability_gate_pass": bool(success_pass),
        },
        "process_metrics": {
            "process_fidelity": process_fidelity,
            "average_gate_fidelity": average,
            "bootstrap_sample_count": len(bootstrap_average),
            "minimum_bootstrap_choi_eigenvalue": min(bootstrap_min_eigen),
            "maximum_bootstrap_trace_preserving_residual_fro": max(bootstrap_max_tp_residual),
            "measured_choi_validation": measured_checks,
        },
        "heralded_counts": {
            "successes": successes,
            "total_attempts": attempts,
        },
        "provenance": {
            "wafer_lot": payload["wafer_lot"],
            "die_id": payload["die_id"],
            "measurement_run_id": payload["measurement_run_id"],
            "calibration_id": payload["calibration_id"],
            "raw_data_files_sha256_verified": is_physical,
            "raw_data_manifest": raw_files,
        },
        "limitations": [
            "This acceptance applies to the supplied heralded CZ process estimate; it does not include unheralded loss unless that loss is captured in the separately reported success probability.",
            "A trace-preserving conditional process is required. Post-selection, leakage and erasure handling must be documented in the raw-data acquisition protocol.",
            "Process-tomography bootstrap samples must be generated from the raw experimental counts by a documented reconstruction pipeline.",
            "Synthetic software fixtures can test the analyzer but can never set physical_gate_pass=true.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Measured process-tomography JSON dataset.")
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "cz_process_tomography_gate.json")
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    report = audit_dataset(payload, args.input.parent, config)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "physical_gate_pass": report["physical_gate_pass"],
        "fidelity_lower_confidence_bound": report["acceptance"]["average_gate_fidelity_lower_confidence_bound"],
        "success_probability_lower_confidence_bound": report["acceptance"]["heralded_success_probability_wilson_lower_bound"],
        "output": str(args.output),
    }, indent=2))
    return 0 if report["physical_gate_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
