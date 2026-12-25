#!/usr/bin/env python3
"""Extract paired-bend excess loss using a matched SiN300 cutback regression."""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

try:
    from tools.analyze_sin300_cutback_measurements import (
        GROUP_FIELDS,
        analyze_rows as analyze_cutback_rows,
        load_plan,
        read_measurement_csv,
    )
except ModuleNotFoundError:
    from analyze_sin300_cutback_measurements import (
        GROUP_FIELDS,
        analyze_rows as analyze_cutback_rows,
        load_plan,
        read_measurement_csv,
    )

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "results" / "sin300_bend_measurement_analysis.json"
MANIFEST_PATH = ROOT / "gds" / "open_pdk_sin300" / "sin300_bend_loss_coupon_manifest.json"


def read_bend_csv(path: Path, plan: dict[str, Any]) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(path)
    with path.open("r", newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        fields = set(reader.fieldnames or [])
        required = set(plan["measurement_protocol"]["required_metadata"]) | {
            "structure_type", "insertion_loss_db", "waveguide_length_mm",
            "bend_radius_um", "bend_angle_deg", "bend_count", "bend_path_configuration",
        }
        missing = sorted(required - fields)
        if missing:
            raise ValueError("Bend measurement CSV is missing columns: " + ", ".join(missing))
        return list(reader)


def _required(row: dict[str, str], field: str, row_number: int) -> str:
    value = (row.get(field) or "").strip()
    if not value:
        raise ValueError(f"CSV row {row_number}: required field {field!r} is empty.")
    return value


def _number(row: dict[str, str], field: str, row_number: int) -> float:
    raw = _required(row, field, row_number)
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"CSV row {row_number}: field {field!r} is not numeric: {raw!r}.") from exc
    if not math.isfinite(value):
        raise ValueError(f"CSV row {row_number}: field {field!r} must be finite.")
    return value


def _context_key(context: dict[str, Any]) -> tuple[Any, ...]:
    return (
        str(context["run_id"]),
        str(context["wafer_or_lot_id"]),
        str(context["die_id"]),
        round(float(context["wavelength_nm"]), 6),
        str(context["polarization"]).upper(),
        round(float(context["chip_temperature_c"]), 6),
        str(context["calibration_reference"]),
    )


def _summary(values: list[float]) -> dict[str, Any]:
    return {
        "measurement_count": len(values),
        "mean_excess_loss_db_per_bend": statistics.mean(values),
        "sample_std_excess_loss_db_per_bend": None if len(values) < 2 else statistics.stdev(values),
        "minimum_excess_loss_db_per_bend": min(values),
        "maximum_excess_loss_db_per_bend": max(values),
    }


def analyze_measurements(
    bend_rows: Iterable[dict[str, str]],
    cutback_rows: Iterable[dict[str, str]],
    plan: dict[str, Any],
    manifest: dict[str, Any],
) -> dict[str, Any]:
    cutback_report = analyze_cutback_rows(cutback_rows, plan)
    reference_fits: dict[tuple[Any, ...], dict[str, Any]] = {}
    for result in cutback_report["results"]:
        if result.get("status") in {"CUTBACK_FIT_COMPLETE", "CUTBACK_FIT_WITH_REPEAT_GAPS"}:
            reference_fits[_context_key(result["context"])] = result["fit"]

    bend_cfg = plan["structures"]["bend_loss"]
    expected_radii = [float(value) for value in bend_cfg["centerline_radii_um"]]
    expected_angles = [float(value) for value in bend_cfg["bend_angles_deg"]]
    repeats_required = int(bend_cfg["repeats_per_radius_angle"])
    path_configurations = bend_cfg["candidate_layout"]["path_configurations"]
    manifest_devices = {str(device["device_id"]): device for device in manifest["devices"]}
    seen_devices: set[tuple[str, str, str]] = set()
    analysed: list[dict[str, Any]] = []
    source_rows = 0

    wavelength_low, wavelength_high = (
        float(value) for value in plan["measurement_protocol"]["wavelength_band_nm"]
    )
    expected_polarization = str(plan["measurement_protocol"]["polarization"]).upper()

    for row_number, raw in enumerate(bend_rows, start=2):
        if not any((value or "").strip() for value in raw.values()):
            continue
        source_rows += 1
        if _required(raw, "structure_type", row_number) != "bend_loss":
            continue
        device_id = _required(raw, "device_id", row_number)
        if device_id not in manifest_devices:
            raise ValueError(f"CSV row {row_number}: unknown bend device_id {device_id!r}.")
        spec = manifest_devices[device_id]

        context = {
            "run_id": _required(raw, "run_id", row_number),
            "wafer_or_lot_id": _required(raw, "wafer_or_lot_id", row_number),
            "die_id": _required(raw, "die_id", row_number),
            "wavelength_nm": _number(raw, "wavelength_nm", row_number),
            "polarization": _required(raw, "polarization", row_number).upper(),
            "chip_temperature_c": _number(raw, "chip_temperature_c", row_number),
            "calibration_reference": _required(raw, "calibration_reference", row_number),
        }
        _required(raw, "measurement_date_utc", row_number)
        _number(raw, "input_power_dbm", row_number)
        _number(raw, "output_power_dbm", row_number)
        _required(raw, "fibre_alignment", row_number)
        _required(raw, "raw_spectrum_file", row_number)
        _required(raw, "operator_notes", row_number)
        if not wavelength_low <= context["wavelength_nm"] <= wavelength_high:
            raise ValueError(f"CSV row {row_number}: wavelength is outside the planned measurement band.")
        if context["polarization"] != expected_polarization:
            raise ValueError(f"CSV row {row_number}: polarization does not match the planned measurement.")
        radius = _number(raw, "bend_radius_um", row_number)
        angle = _number(raw, "bend_angle_deg", row_number)
        bend_count = _number(raw, "bend_count", row_number)
        length_mm = _number(raw, "waveguide_length_mm", row_number)
        measured_loss = _number(raw, "insertion_loss_db", row_number)
        if not any(math.isclose(radius, item, rel_tol=0, abs_tol=1e-9) for item in expected_radii):
            raise ValueError(f"CSV row {row_number}: radius {radius:g} um is not in the planned bend sweep.")
        if not any(math.isclose(angle, item, rel_tol=0, abs_tol=1e-9) for item in expected_angles):
            raise ValueError(f"CSV row {row_number}: bend angle {angle:g} degrees is not in the planned sweep.")
        angle_cfg = path_configurations[str(int(angle))]
        if not math.isclose(bend_count, float(angle_cfg["bend_count"]), rel_tol=0, abs_tol=1e-9):
            raise ValueError(f"CSV row {row_number}: bend_count does not match the coupon geometry.")
        if _required(raw, "bend_path_configuration", row_number) != angle_cfg["path_configuration"]:
            raise ValueError(f"CSV row {row_number}: bend path configuration does not match the coupon.")
        if (
            not math.isclose(float(spec["bend_radius_um"]), radius, rel_tol=0, abs_tol=1e-9)
            or not math.isclose(float(spec["bend_angle_deg"]), angle, rel_tol=0, abs_tol=1e-9)
            or int(spec["bend_count"]) != int(bend_count)
            or not math.isclose(float(spec["waveguide_centerline_length_mm"]), length_mm, rel_tol=0, abs_tol=1e-6)
        ):
            raise ValueError(f"CSV row {row_number}: radius, angle, bend count or path length differs from the audited GDS manifest.")

        duplicate_key = (context["run_id"], context["die_id"], device_id)
        if duplicate_key in seen_devices:
            raise ValueError(f"CSV row {row_number}: duplicate bend device_id {device_id!r}.")
        seen_devices.add(duplicate_key)

        ref_key = _context_key(context)
        if ref_key not in reference_fits:
            raise ValueError(
                f"CSV row {row_number}: no complete cutback regression matches run/die/wavelength/"
                "polarization/temperature/calibration reference."
            )
        fit = reference_fits[ref_key]
        fit_lengths_mm = [float(point["length_mm"]) for point in fit.get("residuals", [])]
        if not fit_lengths_mm or length_mm < min(fit_lengths_mm) - 1e-6 or length_mm > max(fit_lengths_mm) + 1e-6:
            raise ValueError(
                f"CSV row {row_number}: matched cutback lengths do not bracket the bend path "
                f"({length_mm:g} mm); refusing to extrapolate the straight-loss baseline."
            )
        baseline = (
            float(fit["fit_intercept_db"])
            + float(fit["propagation_loss_db_per_cm"]) * (length_mm / 10.0)
        )
        excess = measured_loss - baseline
        per_bend = excess / bend_count
        analysed.append({
            "device_id": device_id,
            "context": context,
            "bend_radius_um": radius,
            "bend_angle_deg": angle,
            "bend_count": int(bend_count),
            "bend_path_configuration": angle_cfg["path_configuration"],
            "waveguide_length_mm": length_mm,
            "measured_insertion_loss_db": measured_loss,
            "fitted_straight_baseline_db": baseline,
            "excess_loss_db_per_path": excess,
            "excess_loss_db_per_bend": per_bend,
            "cutback_propagation_loss_db_per_cm": float(fit["propagation_loss_db_per_cm"]),
            "cutback_fit_intercept_db": float(fit["fit_intercept_db"]),
        })

    if not analysed:
        raise ValueError("No bend_loss measurement rows were found.")

    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for item in analysed:
        key = (_context_key(item["context"]), item["bend_radius_um"], item["bend_angle_deg"])
        grouped[key].append(item)

    group_results = []
    missing_repeat_groups = []
    for (context_key, radius, angle), items in sorted(grouped.items(), key=lambda item: str(item[0])):
        values = [float(item["excess_loss_db_per_bend"]) for item in items]
        context = items[0]["context"]
        missing = repeats_required - len(items)
        flags = []
        if missing > 0:
            flags.append(f"{len(items)} repeats measured; {repeats_required} specified.")
            missing_repeat_groups.append({
                "context": context,
                "bend_radius_um": radius,
                "bend_angle_deg": angle,
                "measured_repeat_count": len(items),
                "required_repeat_count": repeats_required,
            })
        group_results.append({
            "context": context,
            "bend_radius_um": radius,
            "bend_angle_deg": angle,
            "path_configuration": items[0]["bend_path_configuration"],
            "bend_count_per_path": items[0]["bend_count"],
            "repeatability": _summary(values),
            "devices": [item["device_id"] for item in items],
            "flags": flags,
        })

    return {
        "status": "BEND_ANALYSIS_COMPLETE_WITH_REPLICATE_GAPS" if missing_repeat_groups else "BEND_ANALYSIS_COMPLETE",
        "source_data_class": "USER_SUPPLIED_MEASUREMENT_CSV",
        "physical_measurement_provenance_verified": False,
        "source_bend_row_count": source_rows,
        "analysed_bend_device_count": len(analysed),
        "group_count": len(group_results),
        "group_results": group_results,
        "device_results": analysed,
        "reference_analysis": {
            "source_data_class": cutback_report["source_data_class"],
            "status": cutback_report["status"],
            "fit_model": cutback_report["analysis_model"],
            "matched_group_fields": list(GROUP_FIELDS),
        },
        "calculation": (
            "excess_loss_db_per_bend = (measured_bend_insertion_loss_db - "
            "(cutback_fit_intercept_db + cutback_propagation_loss_db_per_cm * "
            "measured_bend_path_length_cm)) / bend_count"
        ),
        "replicate_gaps": missing_repeat_groups,
        "limitations": [
            "Cutback and bend records must share run, wafer/lot, die, wavelength, TE polarization, temperature and calibration reference.",
            "Both ends use the same 0-degree input / 180-degree output grating orientation as the cutback coupon.",
            "The cutback intercept includes both grating couplers and fixed transitions; it is not single-grating loss.",
            "Negative excess loss is retained rather than clipped; investigate calibration, device spread and fit residuals.",
            "The fit is only as reliable as the supplied cutback dataset and is not independently authenticated.",
            "A GDS geometry audit is not an optical measurement or foundry approval.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="CSV containing measured bend-loss rows.")
    parser.add_argument("--cutback-reference", type=Path, required=True, help="CSV containing matched measured cutback rows.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="JSON report output path.")
    args = parser.parse_args()
    plan = load_plan()
    bend_rows = read_bend_csv(args.input, plan)
    cutback_rows = read_measurement_csv(args.cutback_reference, plan)
    if not MANIFEST_PATH.is_file():
        raise FileNotFoundError(f"Generate and audit the bend coupon first: {MANIFEST_PATH}")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    report = analyze_measurements(bend_rows, cutback_rows, plan, manifest)
    report["input_bend_file"] = str(args.input)
    report["input_cutback_reference_file"] = str(args.cutback_reference)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "analysed_bend_device_count": report["analysed_bend_device_count"],
        "group_count": report["group_count"],
        "output": str(args.output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
