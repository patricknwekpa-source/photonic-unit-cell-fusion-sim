#!/usr/bin/env python3
"""Validate the SiN300 optical characterization specification.

This audits a measurement/test-structure plan only. It intentionally does not
generate or approve GDS geometry.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import yaml


class UniqueKeySafeLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects duplicate mapping keys."""


def _construct_unique_mapping(loader: UniqueKeySafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict[str, Any]:
    mapping: dict[str, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in mapping
        except TypeError as exc:
            raise ValueError("YAML mapping keys must be hashable.") from exc
        if duplicate:
            raise ValueError(f"Duplicate YAML key: {key!r}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def load_yaml_text(contents: str) -> Any:
    """Load YAML while rejecting duplicate keys instead of silently overriding them."""
    return yaml.load(contents, Loader=UniqueKeySafeLoader)

ROOT = Path(__file__).resolve().parents[1]
PROCESS_PATH = ROOT / "config" / "open_pdk_target.yaml"
PLAN_PATH = ROOT / "config" / "sin300_optical_characterization.yaml"
TEMPLATE_PATH = ROOT / "experiments" / "optical_test_structures" / "measurement_template.csv"
REPORT_PATH = ROOT / "results" / "sin300_optical_characterization_plan_audit.json"

REQUIRED_STRUCTURES = {
    "waveguide_cutback",
    "grating_coupler_repeatability",
    "bend_loss",
    "ring_resonator",
    "directional_coupler",
}


def load_inputs() -> tuple[dict[str, Any], dict[str, Any]]:
    process = load_yaml_text(PROCESS_PATH.read_text(encoding="utf-8"))
    plan_doc = load_yaml_text(PLAN_PATH.read_text(encoding="utf-8"))
    if not isinstance(process, dict) or not isinstance(plan_doc, dict):
        raise ValueError("Process and characterization configuration must be YAML mappings.")
    if not isinstance(plan_doc.get("plan"), dict):
        raise ValueError("Characterization YAML must contain a plan mapping.")
    return process, plan_doc["plan"]


def validate_plan(process_doc: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    process = process_doc["process"]
    optical = process_doc["optical_reference"]
    mpw14 = process_doc["mpw14"]
    reference = plan["process_reference"]

    checks: list[dict[str, str]] = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({
            "name": name,
            "status": "PASS" if ok else "FAIL",
            "detail": detail,
        })
        if not ok:
            raise ValueError(f"{name}: {detail}")

    check(
        "pdk_revision_pin",
        reference["pdk_commit"] == process["pdk_commit"],
        "The measurement plan and process profile must use the same pinned PDK commit.",
    )
    check(
        "optical_cross_section",
        reference["cross_section"] == optical["cross_section_name"]
        and float(reference["waveguide_width_um"]) == float(optical["nominal_waveguide_width_um"])
        and float(reference["wavelength_nm"]) == float(process_doc["stack"]["nominal_reference_wavelength_nm"]),
        "Wavelength, waveguide width and cross-section must match the pinned process profile.",
    )
    check(
        "layer_contract",
        reference["layers"]["waveguide"] == [203, 0]
        and reference["layers"]["grating_features"] == [204, 0]
        and int(reference["manufacturing_grid_nm"]) == int(mpw14["design_guidelines"]["design_grid_nm"]),
        "Waveguide/grating layers and grid must match MPW #14.",
    )
    target = float(mpw14["optical_performance_reference"]["strip_waveguide_te_loss_target_db_per_cm"])
    check(
        "performance_target",
        float(plan["performance_reference"]["strip_waveguide_te_loss_target_db_per_cm"]) == target
        and plan["performance_reference"]["target_is_guarantee"] is False,
        "The public MPW target must match the process profile and remain explicitly non-guaranteed.",
    )

    structures = plan.get("structures", {})
    check(
        "structure_coverage",
        set(structures) == REQUIRED_STRUCTURES,
        f"Expected exactly {sorted(REQUIRED_STRUCTURES)}.",
    )
    for name, structure in structures.items():
        check(
            f"{name}_not_masked",
            structure.get("status") in {
                "SPECIFICATION_ONLY_NOT_MASKED",
                "DESIGN_SWEEP_ONLY_FULL_WAVE_COUPLER_INPUT_REQUIRED",
                "CANDIDATE_LAYOUT_GENERATED_REVIEW_PENDING",
            },
            "Every structure must remain a plan/design sweep until its geometry is separately reviewed.",
        )

    cutback = structures["waveguide_cutback"]
    lengths = [float(x) for x in cutback["straight_lengths_mm"]]
    check(
        "cutback_lengths",
        len(lengths) >= 4 and all(x > 0 for x in lengths) and lengths == sorted(set(lengths)),
        "Cutback lengths must be positive, unique and strictly increasing.",
    )
    check(
        "cutback_repeats",
        int(cutback["repeats_per_length"]) >= 3
        and int(cutback["grating_couplers_per_path"]) == 2,
        "Use at least three intended repeats per length and two grating couplers per path.",
    )
    check(
        "cutback_fit_observables",
        {"propagation_loss_db_per_cm", "fit_intercept_db", "fit_r_squared", "fit_residuals_db"}
        <= set(cutback["measurement"]["primary_outputs"]),
        "Cutback plan must specify slope, intercept, fit quality and residual outputs.",
    )

    bends = structures["bend_loss"]
    radii = [float(x) for x in bends["centerline_radii_um"]]
    check(
        "bend_radius_range",
        bool(radii)
        and all(x >= float(optical["minimum_bend_radius_um"]) for x in radii)
        and float(optical["recommended_bend_radius_um"]) in radii,
        "Bend test radii must respect the PDK minimum reference and include its recommended radius.",
    )

    bend_layout = bends.get("candidate_layout", {})
    bend_generator = ROOT / str(bend_layout.get("generator", ""))
    bend_auditor = ROOT / str(bend_layout.get("auditor", ""))
    bend_tests = ROOT / str(bend_layout.get("tests", ""))
    bend_configs = bend_layout.get("path_configurations", {})
    check(
        "bend_coupon_candidate_contract",
        bend_layout.get("status") == "CANDIDATE_GDS_NOT_PACKAGE_ALIGNED_OR_FOUNDRY_APPROVED"
        and int(bend_layout.get("planned_device_count", 0)) == len(radii) * len(bends["bend_angles_deg"]) * int(bends["repeats_per_radius_angle"])
        and int(bend_layout.get("planned_grating_coupler_count", 0)) == 2 * int(bend_layout.get("planned_device_count", 0))
        and bend_layout.get("package_aligned") is False
        and bend_layout.get("fabrication_ready") is False
        and bend_layout.get("device_row_pitch_is_fibre_array_pitch") is False
        and bend_layout.get("fibre_array_pitch_assumed") is False
        and bend_layout.get("external_fibre_stage_angle_deg") is None
        and math.isclose(float(bend_layout.get("grating_core_overlap_um", 0.0)), 1.0, rel_tol=0, abs_tol=1e-9)
        and bend_configs.get("90", {}).get("bend_count") == 2
        and bend_configs.get("180", {}).get("bend_count") == 2
        and bend_configs.get("90", {}).get("output_gc_rotation_deg") == 180.0
        and bend_configs.get("180", {}).get("output_gc_rotation_deg") == 180.0
        and bend_generator.is_file() and bend_auditor.is_file() and bend_tests.is_file(),
        "The paired-bend candidate must have a three-repeat radius/angle matrix, matched cutback grating orientations, scripts/tests and unset packaging parameters.",
    )
    bend_analysis = plan.get("bend_measurement_analysis", {})
    bend_analysis_script = ROOT / str(bend_analysis.get("analyzer", ""))
    bend_analysis_tests = ROOT / str(bend_analysis.get("tests", ""))
    check(
        "bend_measurement_analysis_contract",
        bend_analysis.get("status") == "ANALYZER_IMPLEMENTED_AWAITS_PHYSICAL_BEND_AND_CUTBACK_DATA"
        and bend_analysis.get("accepted_data_class") == "USER_SUPPLIED_MEASUREMENT_CSV"
        and bend_analysis.get("requires_matched_cutback_reference") is True
        and bend_analysis.get("physical_measurement_provenance_independently_verified") is False
        and bend_analysis.get("fabricated_or_measured_data_committed") is False
        and bend_analysis_script.is_file() and bend_analysis_tests.is_file(),
        "Bend-loss analysis must require matched user-supplied cutback data and remain unauthenticated/unmeasured.",
    )

    gc = plan["official_grating_coupler"]
    check(
        "grating_source_pin",
        gc["gds_git_blob_sha"] == "0be67914a4907d61f5765d9fce91ec383782cd35"
        and gc["yaml_git_blob_sha"] == "1670da633f32c875691099163861a6dc0067bc3a",
        "Official grating GDS and YAML source hashes must remain pinned.",
    )
    check(
        "grating_port_contract",
        gc["optical_port"] == "o1"
        and gc["optical_mode"] == "TE00"
        and gc["optical_port_cross_section"] == "strip_1550nm"
        and gc["fibre_port"] == "vertical_1"
        and float(gc["coupling_angle_cladding_deg"]) == 13.7,
        "Use the official 1550 nm TE00 / SMF-28 port contract and preserve its cladding-angle definition.",
    )
    check(
        "grating_repeat_count",
        int(structures["grating_coupler_repeatability"]["repeated_devices"]) >= 3,
        "The grating repeatability plan must include multiple identical reference devices.",
    )

    ring = structures["ring_resonator"]
    ring_gaps = [float(value) for value in ring.get("candidate_bus_gap_sweep_um", [])]
    check(
        "ring_resonator_sweep_contract",
        ring.get("status") == "DESIGN_SWEEP_ONLY_FULL_WAVE_COUPLER_INPUT_REQUIRED"
        and math.isclose(float(ring.get("radius_um", 0.0)), float(optical["recommended_bend_radius_um"]), rel_tol=0, abs_tol=1e-9)
        and math.isclose(float(ring.get("waveguide_width_um", 0.0)), float(optical["nominal_waveguide_width_um"]), rel_tol=0, abs_tol=1e-9)
        and len(ring_gaps) >= 4
        and all(value > 0 for value in ring_gaps)
        and ring_gaps == sorted(set(ring_gaps))
        and {"loaded_quality_factor", "intrinsic_quality_factor", "external_quality_factor", "free_spectral_range_ghz"} <= set(ring.get("measure", []))
        and "full-wave" in ring.get("mask_gate", "").lower(),
        "Ring DOE must use the pinned cross-section/reference radius, a positive increasing gap sweep, required observables, and remain unmasked pending full-wave modelling.",
    )

    couplers = structures["directional_coupler"]
    coupler_gaps = [float(value) for value in couplers.get("candidate_edge_gap_sweep_um", [])]
    check(
        "directional_coupler_sweep_contract",
        couplers.get("status") == "DESIGN_SWEEP_ONLY_FULL_WAVE_COUPLER_INPUT_REQUIRED"
        and math.isclose(float(couplers.get("waveguide_width_um", 0.0)), float(optical["nominal_waveguide_width_um"]), rel_tol=0, abs_tol=1e-9)
        and couplers.get("cross_section") == optical["cross_section_name"]
        and len(coupler_gaps) >= 4
        and all(value > 0 for value in coupler_gaps)
        and coupler_gaps == sorted(set(coupler_gaps))
        and {"through_power_fraction", "cross_power_fraction", "phase_response", "excess_loss_db"} <= set(couplers.get("measure", [])),
        "Directional-coupler DOE must use the pinned cross-section, a positive increasing edge-gap sweep and required observables.",
    )
    full_wave = couplers.get("full_wave_model", {})
    implementation = full_wave.get("implementation", {})
    implementation_script = ROOT / str(implementation.get("script", ""))
    implementation_config = ROOT / str(implementation.get("configuration", ""))
    check(
        "coupler_full_wave_model_specification",
        full_wave.get("status") == "PROTOTYPE_IMPLEMENTED_NOT_QUALIFIED"
        and full_wave.get("solver_class") == "3D_FULL_VECTOR_MAXWELL"
        and int(full_wave.get("model_dimension", 0)) == 3
        and "finite" in full_wave.get("geometry", "").lower()
        and "curved" in full_wave.get("geometry", "").lower()
        and "PINNED_PDK_AT_1550" in full_wave.get("material_dispersion_source", "")
        and {"complex_scattering_parameters", "through_power_fraction", "cross_power_fraction", "phase_response", "excess_loss_db"} <= set(full_wave.get("required_outputs", []))
        and {"mesh_refinement", "open_boundary_domain_convergence", "port_mode_normalization", "power_balance"} <= set(full_wave.get("required_convergence_checks", []))
        and implementation.get("status") == "FINITE_3D_FDTD_SINGLE_MESH_PROTOTYPE_NOT_QUALIFIED"
        and implementation.get("solver") == "MEEP"
        and implementation.get("formulation") == "3D_YEE_FDTD"
        and implementation_script.is_file()
        and implementation_config.is_file()
        and implementation.get("complete_multiport_s_matrix") is False
        and implementation.get("mesh_converged") is False
        and implementation.get("pml_and_domain_converged") is False,
        "A real 3-D FDTD prototype must be present but remain explicitly unqualified until full convergence and material review.",
    )
    check(
        "coupler_blocked_until_full_wave",
        couplers.get("interaction_lengths_um") is None
        and "full-wave" in couplers.get("interaction_length_selection", "").lower()
        and "full-wave" in couplers.get("mask_gate", "").lower()
        and full_wave.get("status") == "PROTOTYPE_IMPLEMENTED_NOT_QUALIFIED"
        and implementation.get("mesh_converged") is False
        and implementation.get("pml_and_domain_converged") is False,
        "Coupler interaction lengths and mask generation must remain blocked until the finite 3-D model is qualified and reviewed.",
    )

    measurement = plan["measurement_protocol"]
    check(
        "measurement_reference",
        float(measurement["nominal_wavelength_nm"]) == 1550.0
        and measurement["polarization"] == "TE"
        and measurement["save_raw_spectra"] is True,
        "Measurement protocol must define the nominal TE reference and preserve raw spectra.",
    )
    if not TEMPLATE_PATH.is_file():
        raise FileNotFoundError(f"Measurement template missing: {TEMPLATE_PATH}")
    with TEMPLATE_PATH.open("r", newline="", encoding="utf-8") as stream:
        template_headers = set(next(csv.reader(stream), []))
    required_headers = set(measurement["required_metadata"])
    check(
        "measurement_template_metadata",
        required_headers <= template_headers,
        "The CSV template must contain all required device, environment, power, alignment and provenance fields.",
    )

    layout = plan.get("candidate_layout", {})
    check(
        "test_coupon_candidate_contract",
        layout.get("status") == "CANDIDATE_LAYOUT_NOT_PACKAGE_ALIGNED"
        and int(layout.get("planned_device_count", 0)) == 20
        and int(layout.get("planned_grating_coupler_count", 0)) == 40
        and float(layout.get("grating_reference_path_length_mm", -1)) == 0.5
        and float(layout.get("device_row_pitch_um", 0)) >= 10.0
        and layout.get("device_row_pitch_is_fibre_array_pitch") is False
        and layout.get("fibre_array_pitch_assumed") is False
        and layout.get("external_fibre_stage_angle_deg") is None
        and layout.get("package_aligned") is False,
        "The coupon must preserve 20 individually probed paths and leave unconfirmed package parameters unset.",
    )

    analysis = plan.get("measurement_analysis", {})
    analysis_script = ROOT / str(analysis.get("analyzer", ""))
    analysis_tests = ROOT / str(analysis.get("tests", ""))
    check(
        "measurement_analysis_contract",
        analysis.get("status") == "ANALYZER_IMPLEMENTED_AWAITS_PHYSICAL_MEASUREMENT_DATA"
        and analysis.get("accepted_data_class") == "USER_SUPPLIED_MEASUREMENT_CSV"
        and analysis.get("fabricated_or_measured_data_committed") is False
        and float(analysis.get("reference_target_db_per_cm", -1)) == target
        and analysis.get("reference_target_is_guarantee") is False
        and analysis_script.is_file()
        and analysis_tests.is_file(),
        "Cutback analysis must use supplied measurement data, preserve the non-guaranteed target, and have implementation/tests.",
    )

    check(
        "fabrication_gate_closed",
        plan["fabrication_ready"] is False
        and plan["mask_geometry_generated"] is True
        and plan["final_composite_mask_generated"] is False
        and plan["status"] == "SPECIFICATION_WITH_TEST_COUPON_GDS_CANDIDATE",
        "This audit must never promote the specification to a mask or fabrication pass.",
    )

    return {
        "schema_version": int(plan["schema_version"]),
        "plan_id": plan["id"],
        "status": "OPTICAL_CHARACTERIZATION_PLAN_CONTRACT_PASS",
        "fabrication_ready": False,
        "mask_geometry_generated": True,
        "final_composite_mask_generated": False,
        "pdk_commit": process["pdk_commit"],
        "reference_wavelength_nm": float(reference["wavelength_nm"]),
        "waveguide_cutback_lengths_mm": lengths,
        "cutback_repeats_per_length": int(cutback["repeats_per_length"]),
        "bend_test_radii_um": radii,
        "bend_coupon_candidate_master": bend_layout.get("master"),
        "bend_coupon_candidate_planned_devices": int(bend_layout.get("planned_device_count", 0)),
        "bend_coupon_grating_core_overlap_um": float(bend_layout.get("grating_core_overlap_um", 0.0)),
        "bend_measurement_analyzer": bend_analysis.get("analyzer"),
        "bend_measurement_data_available": False,
        "structure_count": len(structures),
        "directional_coupler_candidate_edge_gaps_um": coupler_gaps,
        "finite_3d_coupler_model_status": full_wave.get("status"),
        "finite_3d_coupler_prototype_script": implementation.get("script"),
        "finite_3d_coupler_prototype_converged": implementation.get("mesh_converged"),
        "directional_coupler_interaction_lengths_um": couplers.get("interaction_lengths_um"),
        "measurement_template": str(TEMPLATE_PATH.relative_to(ROOT)),
        "test_coupon_candidate_master": layout.get("master"),
        "test_coupon_candidate_planned": True,
        "test_coupon_package_aligned": False,
        "cutback_measurement_analyzer": analysis.get("analyzer"),
        "cutback_measurement_data_available": False,
        "checks": checks,
        "open_geometry_gates": [
            "Review the generated cutback coupon geometry, optical port placement and probing access.",
            "Confirm the external fibre-stage angle and intended fibre-array/package configuration before packaging.",
            "Complete full-wave finite curved-coupler modelling before selecting ring/coupler gaps and interaction lengths.",
            "Run public pre-DRC and obtain foundry review for the generated cutback and paired-bend coupons.",
            "Collect matched cutback and paired-bend spectra before extracting excess bend loss.",
        ],
        "interpretation": (
            "Specification contract only. A separate optical test-coupon GDS candidate exists, "
            "but no device has been fabricated or measured and no final composite mask or "
            "fabrication approval is implied."
        ),
    }


def audit() -> dict[str, Any]:
    process, plan = load_inputs()
    report = validate_plan(process, plan)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    report = audit()
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
