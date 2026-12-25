#!/usr/bin/env python3
"""Fit SiN300 waveguide cutback insertion-loss data.

This tool accepts user-supplied device measurement records. It never creates
synthetic measurements. The reported intercept contains both grating couplers
and fixed transitions; it is not a single-grating loss estimate.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

import yaml

ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "config" / "sin300_optical_characterization.yaml"
DEFAULT_OUTPUT = ROOT / "results" / "sin300_cutback_measurement_analysis.json"
GROUP_FIELDS = (
    "run_id",
    "wafer_or_lot_id",
    "die_id",
    "wavelength_nm",
    "polarization",
    "chip_temperature_c",
    "calibration_reference",
)
MIN_UNIQUE_LENGTHS_FOR_FIT = 4
LENGTH_MATCH_TOLERANCE_MM = 1e-6


def load_plan(path: Path = PLAN_PATH) -> dict[str, Any]:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or not isinstance(document.get("plan"), dict):
        raise ValueError(f"Invalid optical characterization plan: {path}")
    return document["plan"]


def _nonempty(row: dict[str, str], key: str, row_number: int) -> str:
    value = (row.get(key) or "").strip()
    if not value:
        raise ValueError(f"CSV row {row_number}: required field {key!r} is empty.")
    return value


def _finite_number(row: dict[str, str], key: str, row_number: int) -> float:
    raw = _nonempty(row, key, row_number)
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"CSV row {row_number}: field {key!r} is not numeric: {raw!r}.") from exc
    if not math.isfinite(value):
        raise ValueError(f"CSV row {row_number}: field {key!r} must be finite.")
    return value


def required_columns(plan: dict[str, Any]) -> set[str]:
    return set(plan["measurement_protocol"]["required_metadata"]) | {
        "structure_type",
        "insertion_loss_db",
        "waveguide_length_mm",
    }


def read_measurement_csv(path: Path, plan: dict[str, Any]) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(path)
    with path.open("r", newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        fields = set(reader.fieldnames or [])
        missing = sorted(required_columns(plan) - fields)
        if missing:
            raise ValueError("Measurement CSV is missing required columns: " + ", ".join(missing))
        return list(reader)


def _group_key(record: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(record[field] for field in GROUP_FIELDS)


def _fit_line(records: list[dict[str, Any]]) -> dict[str, Any]:
    # The specified fit uses centimetres so the slope is directly in dB/cm.
    x = [float(row["waveguide_length_mm"]) / 10.0 for row in records]
    y = [float(row["insertion_loss_db"]) for row in records]
    n = len(records)
    if n < MIN_UNIQUE_LENGTHS_FOR_FIT:
        raise ValueError("At least four distinct cutback lengths are required for a stable fit.")
    mean_x = statistics.mean(x)
    mean_y = statistics.mean(y)
    ss_xx = sum((value - mean_x) ** 2 for value in x)
    if ss_xx <= 0.0:
        raise ValueError("Cutback lengths have no variation; propagation loss cannot be fitted.")
    ss_xy = sum((xv - mean_x) * (yv - mean_y) for xv, yv in zip(x, y))
    slope = ss_xy / ss_xx
    intercept = mean_y - slope * mean_x
    residual_values = [yv - (intercept + slope * xv) for xv, yv in zip(x, y)]
    ss_res = sum(value * value for value in residual_values)
    ss_tot = sum((value - mean_y) ** 2 for value in y)
    r_squared = None if ss_tot <= 0.0 else 1.0 - ss_res / ss_tot
    slope_se = None
    if n > 2:
        residual_variance = ss_res / (n - 2)
        slope_se = math.sqrt(max(0.0, residual_variance / ss_xx))
    residuals = [
        {
            "device_id": str(row["device_id"]),
            "length_mm": float(row["waveguide_length_mm"]),
            "measured_insertion_loss_db": float(row["insertion_loss_db"]),
            "fitted_insertion_loss_db": intercept + slope * xv,
            "residual_db": residual,
        }
        for row, xv, residual in zip(records, x, residual_values)
    ]
    return {
        "propagation_loss_db_per_cm": slope,
        "fit_intercept_db": intercept,
        "r_squared": r_squared,
        "slope_standard_error_db_per_cm": slope_se,
        "sample_count": n,
        "residual_sum_squares_db2": ss_res,
        "residuals": residuals,
        "intercept_interpretation": (
            "Combined contribution from both grating couplers and fixed transitions. "
            "Do not divide by two to claim per-grating loss without symmetric structures "
            "and independent reference calibration."
        ),
    }


def analyze_rows(rows: Iterable[dict[str, str]], plan: dict[str, Any]) -> dict[str, Any]:
    expected_lengths = [float(v) for v in plan["structures"]["waveguide_cutback"]["straight_lengths_mm"]]
    minimum_repeats = int(plan["measurement_protocol"]["minimum_repeats_per_cutback_length"])
    if minimum_repeats < 1 or len(expected_lengths) < MIN_UNIQUE_LENGTHS_FOR_FIT:
        raise ValueError("Plan must specify at least four cutback lengths and a positive repeat count.")

    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    all_devices: set[tuple[str, str, str]] = set()
    source_row_count = 0

    for row_number, raw_row in enumerate(rows, start=2):
        if not any((value or "").strip() for value in raw_row.values()):
            continue
        source_row_count += 1
        structure_type = _nonempty(raw_row, "structure_type", row_number)
        if structure_type != "waveguide_cutback":
            continue

        parsed: dict[str, Any] = {
            "structure_type": structure_type,
            "device_id": _nonempty(raw_row, "device_id", row_number),
            "run_id": _nonempty(raw_row, "run_id", row_number),
            "wafer_or_lot_id": _nonempty(raw_row, "wafer_or_lot_id", row_number),
            "die_id": _nonempty(raw_row, "die_id", row_number),
            "measurement_date_utc": _nonempty(raw_row, "measurement_date_utc", row_number),
            "wavelength_nm": _finite_number(raw_row, "wavelength_nm", row_number),
            "polarization": _nonempty(raw_row, "polarization", row_number).upper(),
            "chip_temperature_c": _finite_number(raw_row, "chip_temperature_c", row_number),
            "input_power_dbm": _finite_number(raw_row, "input_power_dbm", row_number),
            "output_power_dbm": _finite_number(raw_row, "output_power_dbm", row_number),
            "fibre_alignment": _nonempty(raw_row, "fibre_alignment", row_number),
            "raw_spectrum_file": _nonempty(raw_row, "raw_spectrum_file", row_number),
            "calibration_reference": _nonempty(raw_row, "calibration_reference", row_number),
            "operator_notes": _nonempty(raw_row, "operator_notes", row_number),
            "waveguide_length_mm": _finite_number(raw_row, "waveguide_length_mm", row_number),
            "insertion_loss_db": _finite_number(raw_row, "insertion_loss_db", row_number),
        }
        wavelength_low, wavelength_high = (
            float(value) for value in plan["measurement_protocol"]["wavelength_band_nm"]
        )
        if not wavelength_low <= parsed["wavelength_nm"] <= wavelength_high:
            raise ValueError(
                f"CSV row {row_number}: wavelength {parsed['wavelength_nm']:g} nm is outside "
                f"the planned {wavelength_low:g}-{wavelength_high:g} nm measurement band."
            )
        expected_polarization = str(plan["measurement_protocol"]["polarization"]).upper()
        if parsed["polarization"].upper() != expected_polarization:
            raise ValueError(
                f"CSV row {row_number}: polarization {parsed['polarization']!r} does not match "
                f"the planned {expected_polarization} measurement."
            )
        if parsed["waveguide_length_mm"] <= 0.0:
            raise ValueError(f"CSV row {row_number}: waveguide_length_mm must be positive.")
        if not any(
            math.isclose(parsed["waveguide_length_mm"], expected, rel_tol=0.0, abs_tol=LENGTH_MATCH_TOLERANCE_MM)
            for expected in expected_lengths
        ):
            raise ValueError(
                f"CSV row {row_number}: length {parsed['waveguide_length_mm']} mm is not in the configured cutback set."
            )
        device_key = (parsed["run_id"], parsed["die_id"], parsed["device_id"])
        if device_key in all_devices:
            raise ValueError(f"CSV row {row_number}: duplicate cutback device_id {parsed['device_id']!r} in this run/die.")
        all_devices.add(device_key)
        groups[_group_key(parsed)].append(parsed)

    if not groups:
        raise ValueError("No waveguide_cutback measurement rows were found.")
    
    results = []
    for key, group_records in sorted(groups.items(), key=lambda item: tuple(str(v) for v in item[0])):
        by_length: dict[float, list[dict[str, Any]]] = defaultdict(list)
        for record in group_records:
            length = round(float(record["waveguide_length_mm"]), 6)
            by_length[length].append(record)
        measured_lengths = sorted(by_length)
        if len(measured_lengths) < MIN_UNIQUE_LENGTHS_FOR_FIT:
            results.append({
                "status": "INSUFFICIENT_LENGTH_POINTS",
                "context": dict(zip(GROUP_FIELDS, key)),
                "unique_length_count": len(measured_lengths),
                "sample_count": len(group_records),
                "flags": ["At least four unique cutback lengths are required for the regression."],
            })
            continue

        fit = _fit_line(group_records)
        repeatability = []
        flags: list[str] = []
        for expected in expected_lengths:
            match = next(
                (length for length in measured_lengths
                 if math.isclose(length, expected, rel_tol=0.0, abs_tol=LENGTH_MATCH_TOLERANCE_MM)),
                None,
            )
            samples = [] if match is None else by_length[match]
            values = [float(row["insertion_loss_db"]) for row in samples]
            repeatability.append({
                "length_mm": expected,
                "repeat_count": len(values),
                "mean_insertion_loss_db": None if not values else statistics.mean(values),
                "sample_std_insertion_loss_db": None if len(values) < 2 else statistics.stdev(values),
            })
            if len(values) < minimum_repeats:
                flags.append(
                    f"{expected:g} mm has {len(values)} repeats; {minimum_repeats} are specified."
                )

        status = "CUTBACK_FIT_COMPLETE" if not flags else "CUTBACK_FIT_WITH_REPEAT_GAPS"
        results.append({
            "status": status,
            "context": dict(zip(GROUP_FIELDS, key)),
            "sample_count": len(group_records),
            "unique_length_count": len(measured_lengths),
            "repeatability_by_length": repeatability,
            "fit": fit,
            "flags": flags,
        })

    if any(result["status"] == "INSUFFICIENT_LENGTH_POINTS" for result in results):
        overall_status = "CUTBACK_ANALYSIS_INCOMPLETE"
    elif any(result["status"] == "CUTBACK_FIT_WITH_REPEAT_GAPS" for result in results):
        overall_status = "CUTBACK_ANALYSIS_COMPLETE_WITH_REPLICATE_GAPS"
    else:
        overall_status = "CUTBACK_ANALYSIS_COMPLETE"

    return {
        "status": overall_status,
        "quality_assessment_reference_db_per_cm": float(
            plan["performance_reference"]["strip_waveguide_te_loss_target_db_per_cm"]
        ),
        "quality_assessment_reference_is_guarantee": False,
        "source_data_class": "USER_SUPPLIED_MEASUREMENT_CSV",
        "physical_measurement_provenance_verified": False,
        "source_row_count": source_row_count,
        "cutback_measurement_row_count": sum(int(r.get("sample_count", 0)) for r in results),
        "group_count": len(results),
        "results": results,
        "analysis_model": "IL_total_dB = fit_intercept_dB + propagation_loss_dB_per_cm * waveguide_length_cm",
        "limitations": [
            "The input CSV's physical measurement provenance is not independently authenticated.",
            "The fit intercept combines both grating couplers and fixed transitions.",
            "Do not report absolute single-grating loss from half the intercept without a symmetric calibrated reference.",
            "Only cutback rows are fitted; grating, bend, ring and directional-coupler rows are not analyzed by this tool.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="CSV populated with device measurement records.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="JSON analysis report path.")
    args = parser.parse_args()
    plan = load_plan()
    rows = read_measurement_csv(args.input, plan)
    report = analyze_rows(rows, plan)
    report["input_file"] = str(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "group_count": report["group_count"],
        "cutback_measurement_row_count": report["cutback_measurement_row_count"],
        "output": str(args.output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
