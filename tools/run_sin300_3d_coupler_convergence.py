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
        grid_dimensions = [
            int(round(float(size) * int(resolution)))
            for size in cell_sizes
        ]
        case = {
            "case_id": label,
            "aliases": [label],
            "resolution_pixels_per_um": int(resolution),
            "pml_thickness_um": float(pml_um),
            "cell_sizes_um": [float(v) for v in cell_sizes],
            # Approximate Yee-cell count from physical domain × resolution.
            # Meep's exact discretization and solver memory are implementation-dependent.
            "estimated_yee_grid_dimensions": grid_dimensions,
            "estimated_yee_grid_points": math.prod(grid_dimensions),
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
        reference_report = case_results[reference_id]
        candidate_report = case_results[candidate_id]
        design_check = _comparison_design_check(
            spec["group"], reference_report, candidate_report
        )
        result = compare_reports(
            reference_report,
            candidate_report,
            tolerances,
            metrics,
        )
        result["case_design_check"] = design_check
        result["passed"] = bool(result["passed"] and design_check["passed"])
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



def _plan_fingerprint(
    study: dict[str, Any],
    materials: dict[str, Any],
    model: dict[str, Any],
    scope: str,
    cases: list[dict[str, Any]],
    comparison_specs: list[dict[str, str]],
) -> str:
    """Hash every input that changes the planned physical cases or their audit."""
    import hashlib

    solver_path = Path(__file__).with_name("simulate_sin300_3d_curved_coupler.py")
    source_hashes = {
        "convergence_runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "fdtd_solver_sha256": hashlib.sha256(solver_path.read_bytes()).hexdigest(),
    }
    payload = {
        "study": study,
        "materials": materials,
        "model": model,
        "scope": scope,
        "cases": cases,
        "comparisons": comparison_specs,
        "solver_source_hashes": source_hashes,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _validate_saved_case_report(
    report: dict[str, Any],
    case: dict[str, Any],
    model: dict[str, Any],
    study: dict[str, Any],
) -> None:
    """Reject stale, partial, or mismatched reports before reusing a checkpoint."""
    if not isinstance(report, dict) or report.get("fabrication_ready") is not False:
        raise ValueError(f"Checkpoint case {case['case_id']} is not a valid non-fabrication-ready report.")
    if report.get("solver", {}).get("dimensions") != 3:
        raise ValueError(f"Checkpoint case {case['case_id']} is not a 3-D FDTD report.")
    if int(report.get("solver", {}).get("resolution_pixels_per_um", -1)) != int(case["resolution_pixels_per_um"]):
        raise ValueError(f"Checkpoint case {case['case_id']} has the wrong mesh resolution.")
    if report.get("material_model", {}).get("pdk_commit") != model["pdk_commit"]:
        raise ValueError(f"Checkpoint case {case['case_id']} uses a different PDK revision.")

    metadata = report.get("convergence_case")
    if not isinstance(metadata, dict):
        raise ValueError(f"Checkpoint case {case['case_id']} lacks convergence-case metadata.")
    if metadata.get("case_id") != case["case_id"]:
        raise ValueError(f"Checkpoint case ID mismatch for {case['case_id']}.")
    if not math.isclose(float(metadata.get("pml_thickness_um", float("nan"))), float(case["pml_thickness_um"]), abs_tol=1e-9):
        raise ValueError(f"Checkpoint case {case['case_id']} has a different PML thickness.")
    saved_cells = metadata.get("cell_sizes_um")
    if not isinstance(saved_cells, list) or len(saved_cells) != 3:
        raise ValueError(f"Checkpoint case {case['case_id']} has invalid cell-size metadata.")
    if any(not math.isclose(float(a), float(b), abs_tol=1e-9) for a, b in zip(saved_cells, case["cell_sizes_um"])):
        raise ValueError(f"Checkpoint case {case['case_id']} has different cell dimensions.")

    for name in study["metrics"]["complex_s_parameters"]:
        value = report.get("ports", {}).get("s_parameters", {}).get(name)
        if not isinstance(value, dict):
            raise ValueError(f"Checkpoint case {case['case_id']} is missing {name}.")
        real = float(value.get("real", float("nan")))
        imag = float(value.get("imag", float("nan")))
        if not math.isfinite(real) or not math.isfinite(imag):
            raise ValueError(f"Checkpoint case {case['case_id']} has non-finite {name}.")

    for name in study["metrics"]["power_fractions"]:
        value = float(report.get("power_fractions", {}).get(name, float("nan")))
        if not math.isfinite(value):
            raise ValueError(f"Checkpoint case {case['case_id']} has non-finite {name}.")


def _comparison_design_check(
    group: str,
    reference: dict[str, Any],
    candidate: dict[str, Any],
) -> dict[str, Any]:
    """Verify that a pair varies only the parameter named by the sweep group."""
    left = reference.get("convergence_case", {})
    right = candidate.get("convergence_case", {})
    left_resolution = int(reference.get("solver", {}).get("resolution_pixels_per_um", -1))
    right_resolution = int(candidate.get("solver", {}).get("resolution_pixels_per_um", -1))
    left_pml = float(left.get("pml_thickness_um", float("nan")))
    right_pml = float(right.get("pml_thickness_um", float("nan")))
    left_cells = left.get("cell_sizes_um", [])
    right_cells = right.get("cell_sizes_um", [])
    reason = "ok"

    if len(left_cells) != 3 or len(right_cells) != 3:
        passed = False
        reason = "missing_cell_dimensions"
    elif group == "mesh":
        passed = (
            left_resolution > 0
            and right_resolution > left_resolution
            and math.isclose(left_pml, right_pml, abs_tol=1e-9)
            and all(math.isclose(float(a), float(b), abs_tol=1e-9) for a, b in zip(left_cells, right_cells))
        )
        if not passed:
            reason = "mesh_pair_must_refine_resolution_only"
    elif group == "pml":
        left_inner = [float(size) / 2.0 - left_pml for size in left_cells]
        right_inner = [float(size) / 2.0 - right_pml for size in right_cells]
        passed = (
            left_resolution == right_resolution
            and right_pml > left_pml
            and all(math.isclose(a, b, abs_tol=1e-8) for a, b in zip(left_inner, right_inner))
        )
        if not passed:
            reason = "pml_pair_must_increase_pml_and_preserve_inner_domain"
    elif group == "domain":
        passed = (
            left_resolution == right_resolution
            and math.isclose(left_pml, right_pml, abs_tol=1e-9)
            and all(float(b) >= float(a) for a, b in zip(left_cells, right_cells))
            and any(float(b) > float(a) for a, b in zip(left_cells, right_cells))
        )
        if not passed:
            reason = "domain_pair_must_expand_cell_only"
    else:
        passed = False
        reason = "unknown_comparison_group"

    return {"passed": bool(passed), "reason": reason}


def run_study(scope: str, output: Path, *, resume: bool = False) -> dict[str, Any]:
    study = load_study()
    materials, base_model = load_inputs()
    cases, comparison_specs = build_plan(study, base_model, scope)
    fingerprint = _plan_fingerprint(study, materials, base_model, scope, cases, comparison_specs)
    case_results: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}
    resume_history: list[dict[str, Any]] = []
    restored_case_count = 0

    if resume:
        if not output.is_file():
            raise FileNotFoundError(f"Cannot resume: checkpoint does not exist: {output}")
        saved = json.loads(output.read_text(encoding="utf-8"))
        prior_history = saved.get("resume_history", [])
        if not isinstance(prior_history, list):
            raise ValueError("Checkpoint resume_history must be a list.")
        resume_history.extend(prior_history)
        if saved.get("plan_fingerprint") != fingerprint:
            raise ValueError(
                "Checkpoint does not match the current study/model inputs. "
                "Use a fresh output path or rerun without --resume."
            )
        if saved.get("study_scope") != scope:
            raise ValueError("Checkpoint study scope does not match the requested scope.")
        saved_cases = saved.get("cases")
        if not isinstance(saved_cases, list):
            raise ValueError("Checkpoint does not contain a valid cases list.")
        saved_by_id = {item.get("case_id"): item for item in saved_cases if isinstance(item, dict)}
        if len(saved_by_id) != len(saved_cases):
            raise ValueError("Checkpoint contains duplicate or malformed case records.")
        if set(saved_by_id) != {case["case_id"] for case in cases}:
            raise ValueError("Checkpoint case inventory does not match the current plan.")
        for case in cases:
            saved_case = saved_by_id[case["case_id"]]
            state = saved_case.get("status")
            if state == "COMPLETED":
                report = saved_case.get("report")
                _validate_saved_case_report(report, case, base_model, study)
                case_results[case["case_id"]] = report
            elif state == "FAILED":
                resume_history.append({
                    "case_id": case["case_id"],
                    "previous_error": saved_case.get("error"),
                    "action": "retry_on_resume",
                })
            elif state not in {"NOT_RUN", None}:
                raise ValueError(f"Unsupported checkpoint state for {case['case_id']}: {state}")
        restored_case_count = len(case_results)

    def save(state: str) -> dict[str, Any]:
        payload = assemble_study_report(
            study, scope, cases, comparison_specs, case_results, errors
        )
        payload["plan_fingerprint"] = fingerprint
        payload["resume_history"] = resume_history
        payload["run_state"] = state
        _write_checkpoint(output, payload)
        return payload

    save("IN_PROGRESS")
    for index, case in enumerate(cases, start=1):
        case_id = case["case_id"]
        if case_id in case_results:
            print(f"[{index}/{len(cases)}] {case_id}: restored from checkpoint; skipping FDTD solve.", flush=True)
            continue

        case_model = copy.deepcopy(base_model)
        simulation = case_model["simulation"]
        simulation["pml_thickness_um"] = case["pml_thickness_um"]
        simulation["cell_size_x_um"] = case["cell_sizes_um"][0]
        simulation["cell_size_y_um"] = case["cell_sizes_um"][1]
        simulation["cell_size_z_um"] = case["cell_sizes_um"][2]
        print(
            f"[{index}/{len(cases)}] {case_id}: "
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
                "case_id": case_id,
                "aliases": case["aliases"],
                "resolution_pixels_per_um": case["resolution_pixels_per_um"],
                "pml_thickness_um": case["pml_thickness_um"],
                "cell_sizes_um": case["cell_sizes_um"],
                "wall_clock_seconds": float(time.monotonic() - started),
            }
            _validate_saved_case_report(report, case, base_model, study)
            case_results[case_id] = report
            errors.pop(case_id, None)
        except Exception as exc:
            errors[case_id] = f"{type(exc).__name__}: {exc}"
            save("FAILED")
            raise

        save("IN_PROGRESS")

    final_report = save("COMPLETE" if len(case_results) == len(cases) and not errors else "INCOMPLETE")
    print(json.dumps({
        "status": final_report["status"],
        "completed_case_count": final_report["completed_case_count"],
        "planned_case_count": final_report["planned_case_count"],
        "group_convergence": final_report["group_convergence"],
        "restored_case_count": restored_case_count,
        "previous_failed_case_count": len(resume_history),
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
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume completed cases from a matching checkpoint at --output.",
    )
    args = parser.parse_args()

    if args.resume and args.plan_only:
        parser.error("--resume cannot be combined with --plan-only.")

    study = load_study()
    _, model = load_inputs()
    cases, comparisons = build_plan(study, model, args.study)
    if args.plan_only:
        total_grid_points = sum(case["estimated_yee_grid_points"] for case in cases)
        print(json.dumps({
            "study_id": study["id"],
            "scope": args.study,
            "cases": cases,
            "comparisons": comparisons,
            "total_estimated_yee_grid_points_across_cases": total_grid_points,
            "tolerances": study["tolerances"],
            "execution_note": (
                "PLAN ONLY; no Maxwell solve has been run. Grid-point counts are geometric "
                "estimates, not measured RAM requirements or Meep memory predictions."
            ),
        }, indent=2))
        return 0

    report = run_study(args.study, args.output, resume=args.resume)
    return 0 if report["run_state"] == "COMPLETE" and report["status"] != "CONVERGENCE_NOT_ESTABLISHED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
