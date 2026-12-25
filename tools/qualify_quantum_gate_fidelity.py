#!/usr/bin/env python3
"""Evidence-gated 99% average-fidelity qualification for a two-fusion CZ model.

The channel calculation is exact for the declared phenomenological model:
two serial two-qubit depolarizing channels (one per Type-I fusion stage),
followed by a biased Gaussian controlled-phase error. The mapping from
visibility and SPDC extra-pair mean to depolarizing strength is an engineering
approximation, not a device-derived quantum channel.

The script separately checks the closed-form average gate fidelity against
an independent Kraus-operator calculation. Physical acceptance remains
BLOCKED until calibrated device data, independent process tomography and
architecture-integration evidence are supplied.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CONFIG_PATH = ROOT / "config" / "quantum_gate_fidelity.yaml"
DEFAULT_OUTPUT = ROOT / "results" / "quantum_gate_fidelity_qualification.json"
PAULI = (
    np.array([[1, 0], [0, 1]], dtype=complex),
    np.array([[0, 1], [1, 0]], dtype=complex),
    np.array([[0, -1j], [1j, 0]], dtype=complex),
    np.array([[1, 0], [0, -1]], dtype=complex),
)
IDENTITY_4 = np.eye(4, dtype=complex)


def _finite(value: Any, label: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite.")
    return number


def validate_inputs(
    visibility: float,
    extra_pair_mean: float,
    phase_mean_rad: float,
    phase_sigma_rad: float,
    total_efficiency: float,
    fusion_stages: int = 2,
) -> None:
    values = {
        "visibility": visibility,
        "extra_pair_mean": extra_pair_mean,
        "phase_mean_rad": phase_mean_rad,
        "phase_sigma_rad": phase_sigma_rad,
        "total_efficiency": total_efficiency,
    }
    for label, value in values.items():
        if not math.isfinite(float(value)):
            raise ValueError(f"{label} must be finite.")
    if not 0.0 <= visibility <= 1.0:
        raise ValueError("visibility must be in [0, 1].")
    if extra_pair_mean < 0.0:
        raise ValueError("extra_pair_mean must be non-negative.")
    if phase_sigma_rad < 0.0:
        raise ValueError("phase_sigma_rad must be non-negative.")
    if abs(phase_mean_rad) > math.pi:
        raise ValueError("absolute phase_mean_rad must not exceed pi.")
    if not 0.0 <= total_efficiency <= 1.0:
        raise ValueError("total_efficiency must be in [0, 1].")
    if fusion_stages < 1:
        raise ValueError("fusion_stages must be a positive integer.")


def depolarizing_parameter_per_fusion(
    visibility: float,
    extra_pair_mean: float,
) -> float:
    """Declared approximation: lambda_stage = V * exp(-2 * extra_pair_mean)."""
    validate_inputs(visibility, extra_pair_mean, 0.0, 0.0, 1.0)
    return float(visibility * math.exp(-2.0 * extra_pair_mean))


def _channel_probabilities(depolarizing_parameter: float) -> tuple[float, float]:
    lam = _finite(depolarizing_parameter, "depolarizing_parameter")
    if not 0.0 <= lam <= 1.0:
        raise ValueError("depolarizing_parameter must be in [0, 1].")
    p0 = (1.0 + 15.0 * lam) / 16.0
    p_each = (1.0 - lam) / 16.0
    return p0, p_each


def average_gate_fidelity_from_channel(
    combined_depolarizing_parameter: float,
    phase_mean_rad: float = 0.0,
    phase_sigma_rad: float = 0.0,
) -> dict[str, float]:
    """Average two-qubit CZ fidelity for the specified noisy channel."""
    lam = _finite(combined_depolarizing_parameter, "combined_depolarizing_parameter")
    mean = _finite(phase_mean_rad, "phase_mean_rad")
    sigma = _finite(phase_sigma_rad, "phase_sigma_rad")
    if not 0.0 <= lam <= 1.0:
        raise ValueError("combined_depolarizing_parameter must be in [0, 1].")
    if sigma < 0.0 or abs(mean) > math.pi:
        raise ValueError("Invalid phase-error parameters.")

    p0, p_each = _channel_probabilities(lam)
    expected_cosine = math.cos(mean) * math.exp(-0.5 * sigma * sigma)
    entanglement_fidelity = (
        p0 * (10.0 + 6.0 * expected_cosine)
        + 3.0 * p_each * (2.0 - 2.0 * expected_cosine)
    ) / 16.0
    average_fidelity = (4.0 * entanglement_fidelity + 1.0) / 5.0
    return {
        "combined_depolarizing_parameter": lam,
        "expected_phase_cosine": expected_cosine,
        "entanglement_fidelity": entanglement_fidelity,
        "conditional_average_gate_fidelity": average_fidelity,
    }


def numerical_kraus_reference(
    combined_depolarizing_parameter: float,
    phase_mean_rad: float = 0.0,
    phase_sigma_rad: float = 0.0,
    quadrature_order: int = 48,
) -> dict[str, float]:
    """Independent Gauss-Hermite integration of an explicit Kraus channel."""
    lam = _finite(combined_depolarizing_parameter, "combined_depolarizing_parameter")
    mean = _finite(phase_mean_rad, "phase_mean_rad")
    sigma = _finite(phase_sigma_rad, "phase_sigma_rad")
    if not 0.0 <= lam <= 1.0:
        raise ValueError("combined_depolarizing_parameter must be in [0, 1].")
    if sigma < 0.0 or abs(mean) > math.pi:
        raise ValueError("Invalid phase-error parameters.")
    if quadrature_order < 12:
        raise ValueError("quadrature_order must be at least 12.")

    p0, p_each = _channel_probabilities(lam)
    pauli_products = [np.kron(left, right) for left in PAULI for right in PAULI]
    non_identity = pauli_products[1:]
    nodes, weights = np.polynomial.hermite.hermgauss(quadrature_order)

    entanglement_fidelity = 0.0
    trace_preservation_error = 0.0
    for node, weight in zip(nodes, weights):
        delta = mean + math.sqrt(2.0) * sigma * float(node)
        phase_error = np.diag(
            [1.0, 1.0, 1.0, np.exp(1j * delta)]
        ).astype(complex)
        kraus = [math.sqrt(p0) * phase_error]
        kraus.extend(
            math.sqrt(p_each) * (pauli @ phase_error)
            for pauli in non_identity
        )
        completeness = sum(
            (operator.conj().T @ operator for operator in kraus),
            np.zeros((4, 4), dtype=complex),
        )
        trace_preservation_error = max(
            trace_preservation_error,
            float(np.linalg.norm(completeness - IDENTITY_4, ord="fro")),
        )
        sample_fe = sum(
            abs(np.trace(operator)) ** 2 for operator in kraus
        ) / 16.0
        entanglement_fidelity += (
            float(weight) / math.sqrt(math.pi)
        ) * float(sample_fe)

    average_fidelity = (4.0 * entanglement_fidelity + 1.0) / 5.0
    return {
        "entanglement_fidelity": float(entanglement_fidelity),
        "conditional_average_gate_fidelity": float(average_fidelity),
        "trace_preservation_frobenius_error": trace_preservation_error,
    }


def qualify_scenario(
    total_efficiency: float,
    visibility: float,
    extra_pair_mean: float,
    phase_mean_rad: float,
    phase_sigma_rad: float,
    fusion_stages: int = 2,
) -> dict[str, float]:
    validate_inputs(
        visibility, extra_pair_mean, phase_mean_rad, phase_sigma_rad,
        total_efficiency, fusion_stages,
    )
    stage_lambda = depolarizing_parameter_per_fusion(
        visibility, extra_pair_mean
    )
    combined_lambda = stage_lambda ** fusion_stages
    channel = average_gate_fidelity_from_channel(
        combined_lambda, phase_mean_rad, phase_sigma_rad
    )
    p_no_extra_pairs = math.exp(-2.0 * extra_pair_mean)
    p_fusion_clean = 0.5 * total_efficiency**2 * p_no_extra_pairs
    p_cz_clean = p_fusion_clean ** fusion_stages
    return {
        "total_per_photon_efficiency": total_efficiency,
        "visibility": visibility,
        "extra_pair_mean_per_source": extra_pair_mean,
        "phase_error_mean_rad": phase_mean_rad,
        "phase_error_sigma_rad": phase_sigma_rad,
        "fusion_stages": float(fusion_stages),
        "depolarizing_parameter_per_fusion": stage_lambda,
        **channel,
        "clean_herald_success_probability_per_cz_attempt": p_cz_clean,
        "p_no_extra_pairs_per_fusion": p_no_extra_pairs,
    }


def required_stage_parameter(
    target_fidelity: float,
    phase_mean_rad: float = 0.0,
    phase_sigma_rad: float = 0.0,
    fusion_stages: int = 2,
) -> float | None:
    """Find minimum per-stage lambda; None means phase noise alone is too large."""
    target = _finite(target_fidelity, "target_fidelity")
    if not 0.25 <= target <= 1.0:
        raise ValueError("target_fidelity must be in [0.25, 1].")
    if fusion_stages < 1:
        raise ValueError("fusion_stages must be positive.")

    def fidelity_for_stage(stage_lambda: float) -> float:
        return average_gate_fidelity_from_channel(
            stage_lambda ** fusion_stages, phase_mean_rad, phase_sigma_rad
        )["conditional_average_gate_fidelity"]

    if fidelity_for_stage(1.0) < target:
        return None
    low, high = 0.0, 1.0
    for _ in range(100):
        middle = (low + high) / 2.0
        if fidelity_for_stage(middle) >= target:
            high = middle
        else:
            low = middle
    return high


def design_budget(
    target_fidelity: float,
    phase_mean_rad: float,
    phase_sigma_rad: float,
    current_visibility: float,
    current_extra_pair_mean: float,
    fusion_stages: int = 2,
) -> dict[str, Any]:
    needed_stage_lambda = required_stage_parameter(
        target_fidelity, phase_mean_rad, phase_sigma_rad, fusion_stages
    )
    if needed_stage_lambda is None:
        return {
            "target_reachable_even_with_perfect_visibility_and_zero_multipair": False,
            "reason": "The phase-error distribution alone limits fidelity below target.",
            "required_per_fusion_depolarizing_parameter": None,
        }

    required_visibility_at_current_mu = needed_stage_lambda * math.exp(
        2.0 * current_extra_pair_mean
    )
    maximum_mu_at_current_visibility = (
        0.5 * math.log(current_visibility / needed_stage_lambda)
        if current_visibility >= needed_stage_lambda else None
    )
    maximum_mu_at_perfect_visibility = -0.5 * math.log(needed_stage_lambda)
    return {
        "target_reachable_even_with_perfect_visibility_and_zero_multipair": True,
        "required_per_fusion_depolarizing_parameter": needed_stage_lambda,
        "minimum_visibility_at_zero_extra_pairs": needed_stage_lambda,
        "minimum_visibility_at_current_extra_pair_mean": required_visibility_at_current_mu,
        "current_extra_pair_mean_is_compatible_at_perfect_visibility": (
            math.exp(-2.0 * current_extra_pair_mean) >= needed_stage_lambda
        ),
        "maximum_extra_pair_mean_at_current_visibility": maximum_mu_at_current_visibility,
        "maximum_extra_pair_mean_at_perfect_visibility": maximum_mu_at_perfect_visibility,
        "current_visibility_and_pair_mean_can_meet_target": (
            current_visibility * math.exp(-2.0 * current_extra_pair_mean)
            >= needed_stage_lambda
        ),
        "interpretation": (
            "These are conditional model constraints for the declared channel, "
            "not a hardware specification. Nonzero phase noise tightens them."
        ),
    }


def _is_sha256(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _verify_dataset_file(
    evidence_root: Path | None,
    relative_path_value: Any,
    expected_sha256: Any,
) -> tuple[bool, str | None]:
    """Verify a raw data file against its SHA-256 manifest entry."""
    if evidence_root is None or not isinstance(relative_path_value, str) or not relative_path_value.strip():
        return False, None
    relative_path = Path(relative_path_value)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        return False, None
    root = evidence_root.resolve()
    path = (root / relative_path).resolve()
    if root not in path.parents or not path.is_file():
        return False, None
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    expected = str(expected_sha256).lower()
    if not _is_sha256(expected) or actual != expected:
        return False, actual
    return True, actual


def _parse_calibration_csv(
    path: Path,
    evidence: dict[str, Any],
    minimum_samples: int,
) -> dict[str, Any]:
    required = {
        "sample_id", "timestamp_utc", "sample_role", "reference_check_passed",
        "device_id", "wafer_lot", "die_id", "measurement_run_id",
        "calibration_id", "measurement_date", "chip_temperature_k",
        "wavelength_nm", "polarization", "time_bin_separation_s",
        "total_per_photon_efficiency", "two_photon_visibility",
        "extra_pair_mean_per_source", "phase_error_mean_rad",
        "phase_error_sigma_rad",
    }
    with path.open("r", newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        missing_columns = sorted(required - set(reader.fieldnames or []))
        if missing_columns:
            raise ValueError(
                "Calibration CSV missing columns: " + ", ".join(missing_columns)
            )
        rows = list(reader)
    if not rows:
        raise ValueError("Calibration CSV contains no sample rows.")

    seen_ids: set[str] = set()
    for row in rows:
        sample_id = row["sample_id"].strip()
        if not sample_id or sample_id in seen_ids:
            raise ValueError("Calibration sample IDs must be non-empty and unique.")
        seen_ids.add(sample_id)
        try:
            timestamp = datetime.fromisoformat(
                row["timestamp_utc"].strip().replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise ValueError("Calibration timestamps must be ISO-8601.") from exc
        if timestamp.tzinfo is None:
            raise ValueError("Calibration timestamps must include timezone offsets.")
        role = row["sample_role"].strip().upper()
        if role not in {"DEVICE", "REFERENCE"}:
            raise ValueError(f"Unsupported calibration sample_role: {role!r}.")

    device_rows = [
        row for row in rows if row["sample_role"].strip().upper() == "DEVICE"
    ]
    reference_rows = [
        row for row in rows if row["sample_role"].strip().upper() == "REFERENCE"
    ]
    if len(device_rows) < minimum_samples:
        raise ValueError(
            f"At least {minimum_samples} independent measurement samples are required; "
            f"found {len(device_rows)} DEVICE rows."
        )
    if not reference_rows or not any(
        row["reference_check_passed"].strip().lower() in {"true", "1", "yes", "pass"}
        for row in reference_rows
    ):
        raise ValueError("A passing independent REFERENCE-device record is required.")

    consistent_fields = (
        "device_id", "wafer_lot", "die_id", "measurement_run_id",
        "calibration_id", "measurement_date", "polarization",
    )
    metadata: dict[str, str] = {}
    for field in consistent_fields:
        values = {row[field].strip() for row in device_rows}
        if len(values) != 1 or "" in values:
            raise ValueError(f"Calibration {field} must be non-empty and consistent.")
        metadata[field] = next(iter(values))
        expected = evidence.get(field)
        if not str(expected or "").strip() or str(expected).strip() != metadata[field]:
            raise ValueError(f"Calibration {field} does not match the evidence manifest.")

    reference_run_ids = {row["measurement_run_id"].strip() for row in reference_rows}
    if reference_run_ids != {metadata["measurement_run_id"]}:
        raise ValueError("Reference records must belong to the same measurement run.")
    reference_device_ids = {row["device_id"].strip() for row in reference_rows}
    if "" in reference_device_ids or metadata["device_id"] in reference_device_ids:
        raise ValueError("Reference rows must identify a separate reference device.")
    if metadata["polarization"] != "TE" or metadata["polarization"] != evidence.get("polarization"):
        raise ValueError("Calibration polarization must match the configured TE basis.")
    try:
        measured_at = datetime.fromisoformat(
            metadata["measurement_date"].replace("Z", "+00:00")
        )
    except ValueError as exc:
        raise ValueError("measurement_date must be an ISO-8601 timestamp.") from exc
    if measured_at.tzinfo is None:
        raise ValueError("measurement_date must include a timezone offset.")

    numeric_metadata_fields = (
        "chip_temperature_k", "wavelength_nm", "time_bin_separation_s"
    )
    numeric_metadata: dict[str, float] = {}
    tolerances = {
        "chip_temperature_k": 0.25,
        "wavelength_nm": 0.02,
        "time_bin_separation_s": 1.0e-12,
    }
    for field in numeric_metadata_fields:
        values = [_finite(row[field], f"calibration.{field}") for row in device_rows]
        spread = max(values) - min(values)
        if spread > tolerances[field]:
            raise ValueError(f"Calibration {field} varies across the sample set.")
        average = float(np.mean(values))
        configured = _finite(evidence.get(field), f"measurement_evidence.{field}")
        if abs(average - configured) > tolerances[field]:
            raise ValueError(f"Calibration {field} does not match the evidence manifest.")
        numeric_metadata[field] = average
    if numeric_metadata["chip_temperature_k"] <= 0.0:
        raise ValueError("Calibration chip temperature must be positive Kelvin.")
    if abs(numeric_metadata["wavelength_nm"] - 1550.0) > 1.0:
        raise ValueError("Calibration wavelength must be within 1 nm of 1550 nm.")
    if abs(numeric_metadata["time_bin_separation_s"] - 2.0e-9) > 2.0e-11:
        raise ValueError("Calibration time-bin separation must be 2.0 ns within 20 ps.")

    fields = (
        "total_per_photon_efficiency",
        "two_photon_visibility",
        "extra_pair_mean_per_source",
        "phase_error_mean_rad",
        "phase_error_sigma_rad",
    )
    samples: dict[str, list[float]] = {field: [] for field in fields}
    for row in device_rows:
        values = {
            field: _finite(row[field], f"calibration.{field}")
            for field in fields
        }
        if not 0.0 <= values["total_per_photon_efficiency"] <= 1.0:
            raise ValueError("Per-photon efficiency must be in [0,1].")
        if not 0.0 <= values["two_photon_visibility"] <= 1.0:
            raise ValueError("Two-photon visibility must be in [0,1].")
        if values["extra_pair_mean_per_source"] < 0.0:
            raise ValueError("Extra-pair mean must be non-negative.")
        if abs(values["phase_error_mean_rad"]) > math.pi:
            raise ValueError("Phase-error mean must be within [-pi,pi].")
        if values["phase_error_sigma_rad"] < 0.0:
            raise ValueError("Phase-error sigma must be non-negative.")
        for field, value in values.items():
            samples[field].append(value)

    measured_values = {
        field: float(np.mean(values)) for field, values in samples.items()
    }
    standard_uncertainties = {
        field: float(np.std(values, ddof=1) / math.sqrt(len(values)))
        for field, values in samples.items()
    }
    return {
        "independent_measurement_samples": len(device_rows),
        "measured_values": measured_values,
        "standard_uncertainties": standard_uncertainties,
        "metadata": metadata,
        "numeric_metadata": numeric_metadata,
        "reference_check_passed": True,
    }


def validate_process_tomography_matches_calibration(
    tomography_payload: dict[str, Any],
    calibration_metadata: dict[str, str],
    calibration_numeric_metadata: dict[str, float],
) -> None:
    """Require the Choi run to match the exact calibration device and operating point."""
    identity_fields = (
        "device_id", "wafer_lot", "die_id", "measurement_run_id",
        "calibration_id", "polarization",
    )
    for field in identity_fields:
        expected = calibration_metadata.get(field)
        actual = tomography_payload.get(field)
        if actual != expected:
            raise ValueError(
                f"Calibration and process-tomography provenance mismatch: {field}."
            )

    def parse_aware(value: Any, label: str) -> datetime:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"{label} must be an ISO-8601 timestamp.") from exc
        if parsed.tzinfo is None:
            raise ValueError(f"{label} must include a timezone offset.")
        return parsed.astimezone(timezone.utc)

    expected_date = parse_aware(calibration_metadata.get("measurement_date"), "Calibration measurement_date")
    actual_date = parse_aware(tomography_payload.get("measurement_date"), "Process-tomography measurement_date")
    if actual_date != expected_date:
        raise ValueError("Calibration and process tomography must use the same measurement timestamp.")

    tolerances = {
        "chip_temperature_k": 0.25,
        "wavelength_nm": 0.02,
        "time_bin_separation_s": 1.0e-12,
    }
    for field, tolerance in tolerances.items():
        expected = _finite(calibration_numeric_metadata[field], f"calibration.{field}")
        actual = _finite(tomography_payload.get(field), f"process_tomography.{field}")
        if abs(actual - expected) > tolerance:
            raise ValueError(
                f"Calibration and process tomography {field} differ by more than {tolerance:g}."
            )


def evidence_completeness(
    evidence: dict[str, Any],
    architecture: dict[str, Any],
    minimum_samples: int,
    evidence_root: Path | None = None,
) -> tuple[bool, list[str], dict[str, Any]]:
    missing: list[str] = []
    verified: dict[str, Any] = {
        "verified_dataset_sha256": {},
        "measured_values": None,
        "standard_uncertainties": None,
        "independent_measurement_samples": 0,
    }
    if evidence.get("source_class") != "MEASURED_DEVICE_DATA":
        missing.append("source_class must be MEASURED_DEVICE_DATA")

    calibration_ok, calibration_hash = _verify_dataset_file(
        evidence_root,
        evidence.get("measurement_dataset_path"),
        evidence.get("measurement_dataset_sha256"),
    )
    if not calibration_ok:
        missing.append("the raw calibration dataset file is missing or its SHA-256 does not match")
    else:
        verified["verified_dataset_sha256"]["measurement_dataset_sha256"] = calibration_hash
        try:
            calibration_path = (evidence_root / str(evidence["measurement_dataset_path"])).resolve()
            calibration = _parse_calibration_csv(calibration_path, evidence, minimum_samples)
            verified.update(calibration)
        except (OSError, ValueError, csv.Error, TypeError, AttributeError) as exc:
            missing.append(f"raw calibration CSV validation failed: {exc}")

    if evidence.get("independent_reference_check_passed") is not True:
        missing.append("an independent reference-device check must pass")
    for field in ("device_id", "wafer_lot", "die_id", "measurement_run_id", "calibration_id", "measurement_date"):
        if not str(evidence.get(field, "")).strip():
            missing.append(f"measurement provenance field {field} is required")
    try:
        measured_at = datetime.fromisoformat(str(evidence.get("measurement_date", "")).replace("Z", "+00:00"))
        if measured_at.tzinfo is None:
            raise ValueError("measurement_date must include a timezone offset")
    except ValueError:
        missing.append("measurement_date must be an ISO-8601 timestamp with a timezone offset")
    try:
        temperature = _finite(evidence.get("chip_temperature_k"), "chip_temperature_k")
        if temperature <= 0.0:
            raise ValueError
    except (TypeError, ValueError):
        missing.append("chip_temperature_k must be a finite positive Kelvin value")
    if evidence.get("polarization") != "TE":
        missing.append("polarization must be TE")
    try:
        wavelength = _finite(evidence.get("wavelength_nm"), "wavelength_nm")
        if abs(wavelength - 1550.0) > 1.0:
            raise ValueError
    except (TypeError, ValueError):
        missing.append("wavelength_nm must be within 1 nm of 1550 nm")
    try:
        time_bin = _finite(evidence.get("time_bin_separation_s"), "time_bin_separation_s")
        if abs(time_bin - 2.0e-9) > 2.0e-11:
            raise ValueError
    except (TypeError, ValueError):
        missing.append("time_bin_separation_s must be 2.0 ns within 20 ps")

    tomography_ok, tomography_hash = _verify_dataset_file(
        evidence_root,
        evidence.get("process_tomography_input_path"),
        evidence.get("process_tomography_input_sha256"),
    )
    if not tomography_ok:
        missing.append("the process-tomography JSON is missing or its SHA-256 does not match")
    elif tomography_hash:
        verified["verified_dataset_sha256"]["process_tomography_input_sha256"] = tomography_hash

    if architecture.get("integration_status") != "VERIFIED":
        missing.append("gate architecture integration has not been independently verified")
    if architecture.get("device_level_gate_test_passed") is not True:
        missing.append("a device-level gate test has not passed")
    if architecture.get("reference_stack_qualified") is not True:
        missing.append("the reference photonic stack is not qualified for this gate")

    return not missing, missing, verified

def confidence_lower_bound(
    visibility: float,
    extra_pair_mean: float,
    phase_mean_rad: float,
    phase_sigma_rad: float,
    total_efficiency: float,
    standard_uncertainties: dict[str, float],
    confidence_z: float,
    fusion_stages: int = 2,
) -> float:
    """Conservative rectangular k-sigma bound; no covariance credit is taken."""
    z = _finite(confidence_z, "confidence_z")
    if z <= 0.0:
        raise ValueError("confidence_z must be positive.")
    v_low = max(
        0.0,
        visibility - z * standard_uncertainties["two_photon_visibility"],
    )
    mu_high = extra_pair_mean + z * standard_uncertainties["extra_pair_mean_per_source"]
    phase_mean_bound = abs(phase_mean_rad) + z * standard_uncertainties["phase_error_mean_rad"]
    sigma_high = phase_sigma_rad + z * standard_uncertainties["phase_error_sigma_rad"]
    eta_low = max(
        0.0,
        total_efficiency - z * standard_uncertainties["total_per_photon_efficiency"],
    )
    return qualify_scenario(
        eta_low, v_low, mu_high, phase_mean_bound, sigma_high, fusion_stages
    )["conditional_average_gate_fidelity"]


def simultaneous_one_sided_z(
    confidence_level: float,
    family_size: int,
) -> float:
    """Bonferroni-corrected one-sided normal z for family-wise coverage."""
    level = _finite(confidence_level, "confidence_level")
    if not 0.0 < level < 1.0:
        raise ValueError("confidence_level must be strictly between 0 and 1.")
    if family_size < 1:
        raise ValueError("family_size must be a positive integer.")
    per_comparison_tail = (1.0 - level) / family_size
    return float(NormalDist().inv_cdf(1.0 - per_comparison_tail))


def wilson_lower_bound(successes: int, attempts: int, z: float) -> float:
    """One-sided Wilson lower confidence bound for clean-herald probability."""
    if isinstance(successes, bool) or isinstance(attempts, bool):
        raise ValueError("Heralded counts must be integer values, not booleans.")
    if attempts <= 0 or successes < 0 or successes > attempts:
        raise ValueError("Invalid clean-herald success/attempt counts.")
    if not math.isfinite(z) or z <= 0.0:
        raise ValueError("The Wilson z value must be finite and positive.")
    p = successes / attempts
    z2 = z * z
    denominator = 1.0 + z2 / attempts
    centre = p + z2 / (2.0 * attempts)
    radius = z * math.sqrt(p * (1.0 - p) / attempts + z2 / (4.0 * attempts * attempts))
    return max(0.0, (centre - radius) / denominator)


def decide_gate(
    target_fidelity: float,
    numerical_reference_passed: bool,
    evidence_complete: bool,
    missing_evidence: list[str],
    model_lower_bound: float | None,
    process_tomography_lower_bound: float | None,
    heralded_success_lower_bound: float | None,
    minimum_heralded_success_probability: float,
) -> str:
    if not numerical_reference_passed:
        return "FAIL_NUMERICAL_REFERENCE_AGREEMENT"
    if not evidence_complete:
        return "BLOCKED_MISSING_PHYSICAL_EVIDENCE"
    if model_lower_bound is None or process_tomography_lower_bound is None:
        return "BLOCKED_MISSING_FIDELITY_BOUNDS"
    if model_lower_bound < target_fidelity or process_tomography_lower_bound < target_fidelity:
        return "FAIL_BELOW_99_PERCENT_CONFIDENCE_TARGET"
    if heralded_success_lower_bound is None:
        return "BLOCKED_MISSING_HERALDED_SUCCESS_BOUND"
    if heralded_success_lower_bound < minimum_heralded_success_probability:
        return "FAIL_BELOW_HERALDED_SUCCESS_TARGET"
    if missing_evidence:
        return "BLOCKED_MISSING_PHYSICAL_EVIDENCE"
    return "PASS_99_PERCENT_CONFIDENCE_GATE"


def verify_numerical_reference() -> dict[str, Any]:
    cases = 0
    maximum_absolute_error = 0.0
    maximum_trace_preservation_error = 0.0
    for visibility in (0.0, 0.5, 0.98, 1.0):
        for extra_pairs in (0.0, 0.01, 0.1):
            for mean in (0.0, 0.2, 0.8):
                for sigma in (0.0, 0.05, 0.5):
                    stage = depolarizing_parameter_per_fusion(visibility, extra_pairs)
                    combined = stage**2
                    analytic = average_gate_fidelity_from_channel(
                        combined, mean, sigma
                    )
                    numerical = numerical_kraus_reference(combined, mean, sigma)
                    error = abs(
                        analytic["conditional_average_gate_fidelity"]
                        - numerical["conditional_average_gate_fidelity"]
                    )
                    maximum_absolute_error = max(maximum_absolute_error, error)
                    maximum_trace_preservation_error = max(
                        maximum_trace_preservation_error,
                        numerical["trace_preservation_frobenius_error"],
                    )
                    cases += 1
    tolerance = 2.0e-12
    passed = (
        maximum_absolute_error <= tolerance
        and maximum_trace_preservation_error <= tolerance
    )
    return {
        "status": "PASS" if passed else "FAIL",
        "cases_checked": cases,
        "maximum_analytic_vs_kraus_absolute_error": maximum_absolute_error,
        "maximum_kraus_trace_preservation_error": maximum_trace_preservation_error,
        "absolute_error_tolerance": tolerance,
        "agreement_fraction": max(0.0, 1.0 - maximum_absolute_error),
        "scope": (
            "Numerical implementation agreement for the declared channel only; "
            "not an experimental gate-fidelity result."
        ),
    }


def build_report(config: dict[str, Any], evidence_root: Path | None = None) -> dict[str, Any]:
    gate = config["gate"]
    scenario = config["scenario"]
    evidence = config.get("measurement_evidence", {})
    architecture = config.get("architecture_integration", {})
    target = float(gate["required_conditional_average_gate_fidelity"])
    stages = int(gate["fusion_stages"])
    confidence_level = float(gate["confidence_level"])
    confidence_family_size = int(gate["confidence_family_size"])
    z = simultaneous_one_sided_z(confidence_level, confidence_family_size)
    minimum_samples = int(gate["minimum_independent_measurement_samples"])

    scenario_metrics = qualify_scenario(
        total_efficiency=10.0 ** (-float(scenario["chip_loss_db"]) / 10.0)
        * float(scenario["detector_efficiency"]),
        visibility=float(scenario["two_photon_visibility"]),
        extra_pair_mean=float(scenario["extra_pair_mean_per_source"]),
        phase_mean_rad=float(scenario["phase_error_mean_rad"]),
        phase_sigma_rad=float(scenario["phase_error_sigma_rad"]),
        fusion_stages=stages,
    )
    scenario_reference = numerical_kraus_reference(
        scenario_metrics["combined_depolarizing_parameter"],
        float(scenario["phase_error_mean_rad"]),
        float(scenario["phase_error_sigma_rad"]),
    )
    numerical = verify_numerical_reference()
    evidence_complete, missing, verified_evidence = evidence_completeness(
        evidence, architecture, minimum_samples, evidence_root=evidence_root
    )

    model_lower_bound = None
    process_tomography_lower_bound = None
    heralded_success_lower_bound = None
    measured_record: dict[str, Any] | None = None
    process_tomography_report: dict[str, Any] | None = None
    if evidence_complete:
        measured = verified_evidence["measured_values"]
        uncertainties = verified_evidence["standard_uncertainties"]
        model_lower_bound = confidence_lower_bound(
            visibility=float(measured["two_photon_visibility"]),
            extra_pair_mean=float(measured["extra_pair_mean_per_source"]),
            phase_mean_rad=float(measured["phase_error_mean_rad"]),
            phase_sigma_rad=float(measured["phase_error_sigma_rad"]),
            total_efficiency=float(measured["total_per_photon_efficiency"]),
            standard_uncertainties={
                key: float(value) for key, value in uncertainties.items()
            },
            confidence_z=z,
            fusion_stages=stages,
        )
        tomography_path = (evidence_root / str(evidence["process_tomography_input_path"])).resolve()
        try:
            from tools.audit_cz_process_tomography import audit_dataset

            tomography_payload = json.loads(tomography_path.read_text(encoding="utf-8"))
            process_tomography_report = audit_dataset(
                tomography_payload,
                tomography_path.parent,
                config,
                allow_synthetic=False,
            )
            validate_process_tomography_matches_calibration(
                tomography_payload,
                verified_evidence["metadata"],
                verified_evidence["numeric_metadata"],
            )
            process_tomography_lower_bound = float(
                process_tomography_report["acceptance"]["average_gate_fidelity_lower_confidence_bound"]
            )
            heralded_success_lower_bound = float(
                process_tomography_report["acceptance"]["clean_herald_success_probability_lower_confidence_bound"]
            )
            measured_record = {
                "model_conditional_average_fidelity_lower_bound": model_lower_bound,
                "process_tomography_average_fidelity_lower_bound": process_tomography_lower_bound,
                "clean_herald_success_probability_lower_bound": heralded_success_lower_bound,
                "clean_herald_success_probability_point_estimate": process_tomography_report["acceptance"]["clean_herald_success_probability_point_estimate"],
                "confidence_z": z,
                "verified_dataset_sha256": verified_evidence["verified_dataset_sha256"],
                "independent_measurement_samples": verified_evidence["independent_measurement_samples"],
            }
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            evidence_complete = False
            missing.append(f"Independent Choi process-tomography audit failed: {exc}")
            process_tomography_report = None
            process_tomography_lower_bound = None
            heralded_success_lower_bound = None
            measured_record = None

    status = decide_gate(
        target,
        numerical["status"] == "PASS",
        evidence_complete,
        missing,
        model_lower_bound,
        process_tomography_lower_bound,
        heralded_success_lower_bound,
        float(gate["minimum_clean_herald_success_probability"]),
    )
    budget = design_budget(
        target,
        phase_mean_rad=float(scenario["phase_error_mean_rad"]),
        phase_sigma_rad=float(scenario["phase_error_sigma_rad"]),
        current_visibility=float(scenario["two_photon_visibility"]),
        current_extra_pair_mean=float(scenario["extra_pair_mean_per_source"]),
        fusion_stages=stages,
    )
    return {
        "schema_version": "1.0",
        "gate_name": gate["name"],
        "status": status,
        "required_conditional_average_gate_fidelity": target,
        "metric_definition": (
            "Two-qubit average gate fidelity relative to ideal CZ, conditioned "
            "on a clean herald and restricted to the computational subspace. "
            "Photon loss/erasure is reported separately as clean-herald success."
        ),
        "channel_assumption": gate["channel_assumption"],
        "confidence_policy": {
            "family_wise_confidence_level_one_sided": confidence_level,
            "bonferroni_family_size": confidence_family_size,
            "one_sided_z": z,
            "family_members": [
                "total_per_photon_efficiency",
                "two_photon_visibility",
                "extra_pair_mean_per_source",
                "phase_error_mean_rad",
                "phase_error_sigma_rad",
                "process_tomography_average_gate_fidelity",
                "clean_herald_success_probability",
            ],
            "method": "Bonferroni-corrected one-sided normal lower bounds; no covariance credit is taken.",
        },
        "numerical_model_verification": numerical,
        "scenario_only_screen": {
            "source_class": scenario.get("source_class", "UNVERIFIED_SCENARIO"),
            "metrics": scenario_metrics,
            "independent_kraus_reference": scenario_reference,
            "nominal_fidelity_below_target": (
                scenario_metrics["conditional_average_gate_fidelity"] < target
            ),
            "warning": (
                "Scenario defaults are not measurements. The zero phase-error "
                "setting is an optimistic assumption, so this screen is not a "
                "physical fidelity claim."
            ),
        },
        "design_budget_for_target": budget,
        "measurement_evidence": {
            "complete": evidence_complete,
            "missing_items": missing,
            "measured_confidence_bounds": measured_record,
            "verified_raw_dataset_sha256": verified_evidence["verified_dataset_sha256"],
            "derived_calibration_statistics": {
                "independent_measurement_samples": verified_evidence["independent_measurement_samples"],
                "measured_values": verified_evidence["measured_values"],
                "standard_uncertainties": verified_evidence["standard_uncertainties"],
            },
            "raw_data_hashes_verified": evidence_complete,
            "physical_gate_data_committed": bool(evidence_complete),
            "independent_choi_process_tomography_audit": process_tomography_report,
        },
        "architecture_integration": architecture,
        "acceptance": {
            "passes_99_percent_gate": status == "PASS_99_PERCENT_CONFIDENCE_GATE",
            "minimum_clean_herald_success_probability": float(gate["minimum_clean_herald_success_probability"]),
            "clean_herald_success_probability_lower_confidence_bound": heralded_success_lower_bound,
            "clean_herald_success_gate_passed": (
                heralded_success_lower_bound is not None
                and heralded_success_lower_bound >= float(gate["minimum_clean_herald_success_probability"])
            ),
            "physical_measurements_required": True,
            "independent_process_tomography_required": True,
            "architecture_integration_review_required": True,
            "fabrication_ready": False,
            "current_sin300_crow_demonstrated_as_quantum_gate": False,
        },
        "limitations": [
            "The visibility/multipair-to-depolarizing mapping is phenomenological and must be replaced or calibrated against a detector-resolved optical-network model.",
            "The two-fusion CZ-equivalent is not a demonstrated gate in the active passive SiN300 CROW architecture.",
            "The average-fidelity model is conditional on clean heralds; loss and erasure are reported separately and do not disappear from system-level performance.",
            "The 99% target is an engineering acceptance threshold, not a CORNERSTONE foundry specification.",
            "The numerical Kraus comparison validates implementation of the declared channel, not the physical validity of its assumptions.",
            "No fabrication approval, physical gate measurement, or final composite mask is implied.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--evidence-root", type=Path, help="Directory containing the raw datasets named in measurement_evidence.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("Fidelity-gate configuration must be a YAML mapping.")
    report = build_report(config, evidence_root=args.evidence_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Numerical reference: {report['numerical_model_verification']['status']}")
    print(
        "Numerical model agreement: "
        f"{report['numerical_model_verification']['agreement_fraction']:.12f}"
    )
    print(
        "Scenario conditional average CZ fidelity: "
        f"{report['scenario_only_screen']['metrics']['conditional_average_gate_fidelity']:.6%}"
    )
    print(f"99% physical gate acceptance: {report['status']}")
    print(f"Report: {args.output}")
    return 0 if report["numerical_model_verification"]["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
