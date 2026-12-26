#!/usr/bin/env python3
"""Run and audit the SiN300 finite-3-D coupler mesh/PML/domain convergence plan.

The full study is expensive and is intended for a suitably provisioned Meep
runner. This script writes an incremental JSON checkpoint after every case.
It never changes the base FDTD model configuration and never sets
fabrication_ready to true.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import time
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
STUDY_PATH = ROOT / "config" / "sin300_3d_curved_coupler_convergence.yaml"
DEFAULT_OUTPUT = ROOT / "results" / "sin300_3d_curved_coupler_convergence.json"

if __package__:
    from .simulate_sin300_3d_curved_coupler import centerline_offset_um, load_inputs, run as run_fdtd
else:
    from simulate_sin300_3d_curved_coupler import centerline_offset_um, load_inputs, run as run_fdtd


def load_study() -> dict[str, Any]:
    doc = yaml.safe_load(STUDY_PATH.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not isinstance(doc.get("study"), dict):
        raise ValueError("Convergence YAML must contain a study mapping.")
    study = doc["study"]
    if study.get("fabrication_ready") is not False:
        raise ValueError("Convergence plan must explicitly keep fabrication_ready false.")
    return study


def _case_key(resolution: int, pml_um: float, cell_sizes: list[float]) -> tuple[Any, ...]:
    return (
        int(resolution),
        round(float(pml_um), 8),
        *(round(float(value), 8) for value in cell_sizes),
    )


def _validate_case_geometry(model: dict[str, Any], case: dict[str, Any]) -> None:
    simulation = model["simulation"]
    geometry = model["geometry"]
    cell_x, cell_y, cell_z = case["cell_sizes_um"]
    pml = float(case["pml_thickness_um"])
    source_x = float(simulation["source_x_um"])
    input_x = float(simulation["input_monitor_x_um"])
    output_x = float(simulation["output_monitor_x_um"])
    half_x = 0.5 * cell_x - pml
    half_y = 0.5 * cell_y - pml
    half_z = 0.5 * cell_z - pml
    monitor_y_half = 0.5 * float(simulation["mode_monitor_span_y_um"])
    monitor_z_half = 0.5 * float(simulation["mode_monitor_span_z_um"])
    ring_y = centerline_offset_um(output_x, geometry)
    bus_y = float(geometry["bus_center_y_um"])

    if pml <= 0.0 or min(cell_x, cell_y, cell_z) <= 2.0 * pml:
        raise ValueError(f"Invalid PML/cell dimensions for {case['case_id']}.")
    if max(abs(source_x), abs(input_x), abs(output_x)) >= half_x:
        raise ValueError(f"An x-directed source/monitor enters the PML in {case['case_id']}.")
    if abs(bus_y) + monitor_y_half >= half_y or ring_y + monitor_y_half >= half_y:
        raise ValueError(f"A transverse port monitor enters the y PML in {case['case_id']}.")
    if monitor_z_half >= half_z:
        raise ValueError(f"The modal monitor enters the z PML in {case['case_id']}.")


def build_plan(
    study: dict[str, Any],
    model: dict[str, Any],
    scope: str = "all",
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    if scope not in {"mesh", "pml", "domain", "all"}:
        raise ValueError(f"Unknown study scope: {scope}")

    simulation = model["simulation"]
    sweeps = study["sweeps"]
    base_cells = [
        float(simulation["cell_size_x_um"]),
        float(simulation["cell_size_y_um"]),
        float(simulation["cell_size_z_um"]),
    ]
    base_pml = float(simulation["pml_thickness_um"])
    cases_by_key: dict[tuple[Any, ...], dict[str, Any]] = {}
    cases: list[dict[str, Any]] = []

    def add_case(
        label: str,
        resolution: int,
        pml_um: float,
        cell_sizes: list[float],
    ) -> str:
        key = _case_key(resolution, pml_um, cell_sizes)
        if key in cases_by_key:
            existing = cases_by_key[key]
            existing["aliases"].append(label)
            return str(existing["case_id"])
        case = {
            "case_id": label,
            "aliases": [label],
            "resolution_pixels_per_um": int(resolution),
            "pml_thickness_um": float(pml_um),
            "cell_sizes_um": [float(v) for v in cell_sizes],
        }
        _validate_case_geometry(model, case)
        cases_by_key[key] = case
        cases.append(case)
        return label

    comparisons: list[dict[str, str]] = []

    if scope in {"mesh", "all"}:
        mesh_resolution = [int(v) for v in sweeps["mesh_resolution_pixels_per_um"]]
        minimum = int(model["qualification"]["minimum_resolution_for_qualification_pixels_per_um"])
        if mesh_resolution != sorted(set(mesh_resolution)) or len(mesh_resolution) < 2:
            raise ValueError("Mesh resolutions must be unique and strictly increasing.")
        if mesh_resolution[0] < 8 or minimum not in mesh_resolution:
            raise ValueError(
                "Mesh sweep must include the minimum qualification resolution and may not use a resolution below 8 px/um."
            )
        mesh_ids = [
            add_case(f"mesh_{resolution}", resolution, base_pml, base_cells)
            for resolution in mesh_resolution
        ]
        for left, right in zip(mesh_ids, mesh_ids[1:]):
            comparisons.append({
                "comparison_id": f"{left}_to_{right}",
                "group": "mesh",
                "reference_case_id": left,
                "candidate_case_id": right,
            })

    if scope in {"pml", "all"}:
        resolution = int(sweeps["pml_resolution_pixels_per_um"])
        pml_values = [float(v) for v in sweeps["pml_thickness_um"]]
        if not sweeps.get("pml_preserve_inner_domain", False):
            raise ValueError("PML sweep must preserve the physical non-PML inner domain.")
        if pml_values != sorted(set(pml_values)) or base_pml not in pml_values:
            raise ValueError("PML values must be unique, increasing, and include the base PML.")
        pml_ids: list[str] = []
        for pml_um in pml_values:
            delta = pml_um - base_pml
            cells = [value + 2.0 * delta for value in base_cells]
            label = "pml_" + str(pml_um).replace(".", "p")
            pml_ids.append(add_case(label, resolution, pml_um, cells))
        for left, right in zip(pml_ids, pml_ids[1:]):
            comparisons.append({
                "comparison_id": f"{left}_to_{right}",
                "group": "pml",
                "reference_case_id": left,
                "candidate_case_id": right,
            })

    if scope in {"domain", "all"}:
        resolution = int(sweeps["domain_resolution_pixels_per_um"])
        pml_um = float(sweeps["domain_pml_thickness_um"])
        if not math.isclose(pml_um, base_pml, abs_tol=1e-9):
            raise ValueError("Domain sweep must use the base PML thickness.")
        base_id = add_case("domain_base", resolution, pml_um, base_cells)
        variants = sweeps["domain_cell_sizes_um"]
        for label, cell_sizes in variants.items():
            cell_sizes = [float(v) for v in cell_sizes]
            if len(cell_sizes) != 3 or any(new < old for new, old in zip(cell_sizes, base_cells)):
                raise ValueError(f"Domain variant {label} must expand, not shrink, all specified cell dimensions.")
            variant_id = add_case(f"domain_{label}", resolution, pml_um, cell_sizes)
            comparisons.append({
                "comparison_id": f"{base_id}_to_{variant_id}",
                "group": "domain",
                "reference_case_id": base_id,
                "candidate_case_id": variant_id,
            })

    return cases, comparisons


def _read_complex(report: dict[str, Any], name: str) -> complex:
    value = report["ports"]["s_parameters"][name]
    return complex(float(value["real"]), float(value["imag"]))


def compare_reports(
    reference: dict[str, Any],
    candidate: dict[str, Any],
    tolerances: dict[str, float],
    metrics: dict[str, Any],
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    for name in metrics["complex_s_parameters"]:
        left = _read_complex(reference, name)
        right = _read_complex(candidate, name)
        absolute_delta = abs(right - left)
        scale = max(abs(left), abs(right))
        relative_delta = absolute_delta / max(scale, 1e-12)
        limit = float(tolerances["complex_absolute"]) + float(tolerances["complex_relative"]) * scale
        phase_applicable = min(abs(left), abs(right)) >= float(tolerances["phase_comparison_floor"])
        if phase_applicable:
            phase_difference = math.atan2(right.imag, right.real) - math.atan2(left.imag, left.real)
            phase_delta = abs(math.degrees(math.atan2(math.sin(phase_difference), math.cos(phase_difference))))
            phase_passed = phase_delta <= float(tolerances["phase_degrees"])
        else:
            phase_delta = None
            phase_passed = True
        checks.append({
            "metric": name,
            "kind": "complex_s_parameter",
            "absolute_delta": float(absolute_delta),
            "relative_delta": float(relative_delta),
            "allowed_absolute_delta": float(limit),
            "phase_delta_degrees": phase_delta,
            "phase_check_applicable": phase_applicable,
            "passed": bool(absolute_delta <= limit and phase_passed),
        })

    for name in metrics["power_fractions"]:
        left = float(reference["power_fractions"][name])
        right = float(candidate["power_fractions"][name])
        delta = abs(right - left)
        allowed = float(tolerances["power_absolute"])
        checks.append({
            "metric": name,
            "kind": "modal_or_flux_power",
            "absolute_delta": float(delta),
            "allowed_absolute_delta": allowed,
            "passed": bool(math.isfinite(left) and math.isfinite(right) and delta <= allowed),
        })

    return {
        "passed": bool(checks and all(item["passed"] for item in checks)),
        "checks": checks,
    }


def _write_checkpoint(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def assemble_study_report(
    study: dict[str, Any],
    scope: str,
    cases: list[dict[str, Any]],
    comparison_specs: list[dict[str, str]],
    case_results: dict[str, dict[str, Any]],
    errors: dict[str, str],
) -> dict[str, Any]:
    comparisons: list[dict[str, Any]] = []
    tolerances = study["tolerances"]
    metrics = study["metrics"]
    for spec in comparison_specs:
        reference_id = spec["reference_case_id"]
        candidate_id = spec["candidate_case_id"]
        if reference_id not in case_results or candidate_id not in case_results:
            comparisons.append({
                **spec,
                "passed": False,
                "status": "MISSING_CASE_RESULT",
            })
            continue
        result = compare_reports(
            case_results[reference_id],
            case_results[candidate_id],
            tolerances,
            metrics,
        )
        comparisons.append({**spec, **result})

    all_cases_completed = len(case_results) == len(cases) and not errors
    all_comparisons_passed = bool(comparisons) and all(item.get("passed") is True for item in comparisons)
    scope_complete = scope == "all"
    if all_cases_completed and all_comparisons_passed and scope_complete:
        status = "ALL_DECLARED_NUMERICAL_CONVERGENCE_CHECKS_PASSED"
    elif all_cases_completed and all_comparisons_passed:
        status = "PARTIAL_STUDY_PASSED_NOT_FULL_CONVERGENCE"
    else:
        status = "CONVERGENCE_NOT_ESTABLISHED"

    groups = {
        group: all(
            item.get("passed") is True
            for item in comparisons
            if item["group"] == group
        ) and any(item["group"] == group for item in comparisons)
        for group in ("mesh", "pml", "domain")
    }
    return {
        "schema_version": 1,
        "study_id": study["id"],
        "study_scope": scope,
        "status": status,
        "run_state": "COMPLETE" if all_cases_completed else "INCOMPLETE",
        "fabrication_ready": False,
        "promotion_to_circuit_model_allowed": False,
        "tolerances": tolerances,
        "planned_case_count": len(cases),
        "completed_case_count": len(case_results),
        "cases": [
            {
                **case,
                "status": "FAILED" if case["case_id"] in errors else (
                    "COMPLETED" if case["case_id"] in case_results else "NOT_RUN"
                ),
                "error": errors.get(case["case_id"]),
                "report": case_results.get(case["case_id"]),
            }
            for case in cases
        ],
        "comparisons": comparisons,
        "group_convergence": groups,
        "qualification": {
            "status": "NUMERICAL_SWEEP_ONLY_NOT_FULL_DEVICE_QUALIFICATION",
            "full_numerical_convergence_established": bool(
                scope_complete and all_cases_completed and all_comparisons_passed
            ),
            "mesh_converged": groups["mesh"],
            "pml_converged": groups["pml"],
            "domain_converged": groups["domain"],
            "material_dispersion_and_substrate_review_complete": False,
            "independent_solver_or_measurement_comparison_complete": False,
            "foundry_approval": False,
            "fabrication_ready": False,
        },
        "errors": errors,
        "limitations": [
            "This report compares a finite 3-D FDTD model only; it is not physical measurement.",
            "A passed numerical sweep does not validate the literature-sourced silicon substrate index or lossless, nondispersive material approximation.",
            "An independent solver comparison and foundry-supplied material data review remain mandatory.",
            "The reported S parameters remain a partial one-input/two-output modal extraction, not a complete multiport S matrix.",
            "No coupling parameter is authorized for promotion into the ring-circuit model by this report alone.",
        ],
    }


def run_study(scope: str, output: Path) -> dict[str, Any]:
    study = load_study()
    materials, base_model = load_inputs()
    cases, comparison_specs = build_plan(study, base_model, scope)
    case_results: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}

    checkpoint = assemble_study_report(
        study, scope, cases, comparison_specs, case_results, errors
    )
    checkpoint["run_state"] = "IN_PROGRESS"
    _write_checkpoint(output, checkpoint)

    for index, case in enumerate(cases, start=1):
        case_model = copy.deepcopy(base_model)
        simulation = case_model["simulation"]
        simulation["pml_thickness_um"] = case["pml_thickness_um"]
        simulation["cell_size_x_um"] = case["cell_sizes_um"][0]
        simulation["cell_size_y_um"] = case["cell_sizes_um"][1]
        simulation["cell_size_z_um"] = case["cell_sizes_um"][2]
        print(
            f"[{index}/{len(cases)}] {case['case_id']}: "
            f"resolution={case['resolution_pixels_per_um']} px/um, "
            f"PML={case['pml_thickness_um']} um, "
            f"cell={case['cell_sizes_um']} um",
            flush=True,
        )
        started = time.monotonic()
        try:
            report = run_fdtd(
                materials,
                case_model,
                resolution=case["resolution_pixels_per_um"],
            )
            if report.get("fabrication_ready") is not False:
                raise RuntimeError("Underlying FDTD report did not preserve fabrication_ready=false.")
            report["convergence_case"] = {
                "case_id": case["case_id"],
                "aliases": case["aliases"],
                "pml_thickness_um": case["pml_thickness_um"],
                "cell_sizes_um": case["cell_sizes_um"],
                "wall_clock_seconds": float(time.monotonic() - started),
            }
            case_results[case["case_id"]] = report
        except Exception as exc:
            errors[case["case_id"]] = f"{type(exc).__name__}: {exc}"
            checkpoint = assemble_study_report(
                study, scope, cases, comparison_specs, case_results, errors
            )
            checkpoint["run_state"] = "FAILED"
            _write_checkpoint(output, checkpoint)
            raise

        checkpoint = assemble_study_report(
            study, scope, cases, comparison_specs, case_results, errors
        )
        checkpoint["run_state"] = "IN_PROGRESS"
        _write_checkpoint(output, checkpoint)

    final_report = assemble_study_report(
        study, scope, cases, comparison_specs, case_results, errors
    )
    _write_checkpoint(output, final_report)
    print(json.dumps({
        "status": final_report["status"],
        "completed_case_count": final_report["completed_case_count"],
        "planned_case_count": final_report["planned_case_count"],
        "group_convergence": final_report["group_convergence"],
        "output": str(output),
    }, indent=2))
    return final_report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--study",
        choices=("mesh", "pml", "domain", "all"),
        default="all",
        help="Run the full study or one independently auditable sweep group.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Incremental and final JSON report path.",
    )
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="Print planned cases/comparisons without invoking Meep.",
    )
    args = parser.parse_args()

    study = load_study()
    _, model = load_inputs()
    cases, comparisons = build_plan(study, model, args.study)
    if args.plan_only:
        print(json.dumps({
            "study_id": study["id"],
            "scope": args.study,
            "cases": cases,
            "comparisons": comparisons,
            "tolerances": study["tolerances"],
            "execution_note": "PLAN ONLY; no Maxwell solve has been run.",
        }, indent=2))
        return 0

    report = run_study(args.study, args.output)
    return 0 if report["run_state"] == "COMPLETE" and report["status"] != "CONVERGENCE_NOT_ESTABLISHED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
