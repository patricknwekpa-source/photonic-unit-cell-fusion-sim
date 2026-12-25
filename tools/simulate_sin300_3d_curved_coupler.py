#!/usr/bin/env python3
"""Finite 3-D Maxwell FDTD prototype for a SiN300 bus-to-curved-guide coupler.

Meep solves the 3-D Yee-grid time-domain Maxwell equations. The model contains
a finite straight bus and a curved SiN guide whose central curvature matches
the requested ring radius. A C2 transition makes both output ports straight
and parallel so MPB/Meep can extract complex guided-mode coefficients.

This is a single-resolution prototype. It is not yet a converged or
foundry-qualified coupler model.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
MATERIALS_PATH = ROOT / "config" / "sin300_material_properties.yaml"
MODEL_PATH = ROOT / "config" / "sin300_3d_curved_coupler_fdtd.yaml"
OUTPUT_PATH = ROOT / "results" / "sin300_3d_curved_coupler_fdtd.json"


def load_inputs() -> tuple[dict[str, Any], dict[str, Any]]:
    materials_doc = yaml.safe_load(MATERIALS_PATH.read_text(encoding="utf-8"))
    model_doc = yaml.safe_load(MODEL_PATH.read_text(encoding="utf-8"))
    if not isinstance(materials_doc, dict) or not isinstance(model_doc, dict):
        raise ValueError("Material and 3-D model YAML files must be mappings.")
    if not isinstance(materials_doc.get("optical"), dict):
        raise ValueError("Material YAML must contain an optical mapping.")
    if not isinstance(model_doc.get("model"), dict):
        raise ValueError("3-D model YAML must contain a model mapping.")
    return materials_doc, model_doc["model"]


def _transition_coefficients(q: float) -> tuple[float, float, float]:
    """Return quintic coefficients that match arc slope/curvature and flatten C2."""
    # p(t)=t+(q/2)t^2+a3*t^3+a4*t^4+a5*t^5
    # p(1)=1/2, p'(1)=0, p''(1)=0.
    matrix = np.array(
        [[1.0, 1.0, 1.0], [3.0, 4.0, 5.0], [6.0, 12.0, 20.0]],
        dtype=float,
    )
    rhs = np.array(
        [0.5 - 1.0 - q / 2.0, -1.0 - q, -q],
        dtype=float,
    )
    a3, a4, a5 = np.linalg.solve(matrix, rhs)
    return float(a3), float(a4), float(a5)


def _profile_parameters(geometry: dict[str, Any]) -> dict[str, float]:
    radius = float(geometry["ring_radius_um"])
    arc_half = float(geometry["arc_half_length_um"])
    transition = float(geometry["tangent_transition_length_um"])
    if radius <= arc_half or arc_half <= 0.0 or transition <= 0.0:
        raise ValueError("Require radius > positive arc half-length and positive transition length.")
    root = math.sqrt(radius**2 - arc_half**2)
    slope = arc_half / root
    second_derivative = radius**2 / root**3
    q = second_derivative * transition / slope
    a3, a4, a5 = _transition_coefficients(q)
    return {
        "radius": radius,
        "arc_half": arc_half,
        "transition": transition,
        "slope_at_arc_end": slope,
        "sagitta_at_arc_end": radius - root,
        "q": q,
        "a3": a3,
        "a4": a4,
        "a5": a5,
    }


def centerline_offset_um(x_um: float, geometry: dict[str, Any]) -> float:
    """Return the symmetric bus-to-ring centreline offset from the bus centre."""
    p = _profile_parameters(geometry)
    x = abs(float(x_um))
    arc_half = p["arc_half"]
    transition = p["transition"]
    radius = p["radius"]
    base = (
        float(geometry["bus_center_y_um"])
        + float(geometry["core_width_um"])
        + float(geometry["bus_ring_edge_gap_um"])
    )
    if x <= arc_half:
        return base + radius - math.sqrt(radius**2 - x**2)
    if x < arc_half + transition:
        t = (x - arc_half) / transition
        a3, a4, a5 = p["a3"], p["a4"], p["a5"]
        polynomial = (
            t
            + 0.5 * p["q"] * t**2
            + a3 * t**3
            + a4 * t**4
            + a5 * t**5
        )
        return base + p["sagitta_at_arc_end"] + p["slope_at_arc_end"] * transition * polynomial
    end_offset = (
        p["sagitta_at_arc_end"]
        + p["slope_at_arc_end"] * transition * 0.5
    )
    return base + end_offset


def centerline_slope(x_um: float, geometry: dict[str, Any]) -> float:
    """Return dy/dx; the profile is exactly flat at the straight port extensions."""
    p = _profile_parameters(geometry)
    signed_x = float(x_um)
    x = abs(signed_x)
    if x == 0.0:
        return 0.0
    if x <= p["arc_half"]:
        magnitude = x / math.sqrt(p["radius"] ** 2 - x**2)
    elif x < p["arc_half"] + p["transition"]:
        t = (x - p["arc_half"]) / p["transition"]
        a3, a4, a5 = p["a3"], p["a4"], p["a5"]
        derivative = (
            1.0
            + p["q"] * t
            + 3.0 * a3 * t**2
            + 4.0 * a4 * t**3
            + 5.0 * a5 * t**4
        )
        magnitude = p["slope_at_arc_end"] * derivative
    else:
        magnitude = 0.0
    return math.copysign(magnitude, signed_x)


def validate_inputs(materials: dict[str, Any], model: dict[str, Any]) -> None:
    optical = materials["optical"]
    provenance = materials["provenance"]
    geometry = model["geometry"]
    simulation = model["simulation"]
    mode_z_min = float(geometry["core_center_z_um"]) - 0.5 * float(simulation["mode_monitor_span_z_um"])
    mode_z_max = float(geometry["core_center_z_um"]) + 0.5 * float(simulation["mode_monitor_span_z_um"])
    silicon_substrate_top = float(geometry["core_center_z_um"]) - 0.5 * float(geometry["core_thickness_um"]) - float(geometry["box_thickness_um"])
    oxide_top = float(geometry["core_center_z_um"]) + 0.5 * float(geometry["core_thickness_um"]) + float(geometry["top_cladding_thickness_um"])
    if mode_z_min <= silicon_substrate_top or mode_z_max <= oxide_top:
        raise ValueError("MPB port supercell must exclude the high-index silicon substrate and extend above the top oxide.")
    checks = (
        model["pdk_commit"] == provenance["pdk_commit"],
        math.isclose(float(geometry["ring_radius_um"]), float(optical["cross_section"]["ring_radius_um"]), abs_tol=1e-9),
        math.isclose(float(geometry["core_width_um"]), float(optical["cross_section"]["core_width_um"]), abs_tol=1e-9),
        math.isclose(float(geometry["core_thickness_um"]), float(optical["cross_section"]["core_height_um"]), abs_tol=1e-9),
        math.isclose(float(geometry["bus_ring_edge_gap_um"]), float(optical["cross_section"]["edge_gap_um"]), abs_tol=1e-9),
        float(model["substrate"]["refractive_index_1550"]) > float(optical["sin_refractive_index"]["n_1550"]),
        float(simulation["resolution_pixels_per_um"]) >= 8,
        model["substrate"]["pdk_supplied"] is False,
    )
    if not all(checks):
        raise ValueError("3-D model does not match the pinned SiN300 geometry/material contract.")


def _profile_vertices(geometry: dict[str, Any], x_limit: float, samples: int, meep: Any, z_bottom_um: float) -> list[Any]:
    """Build the extruded curved guide polygon with offsets along its local normal."""
    width = float(geometry["core_width_um"])
    x_values = np.linspace(-x_limit, x_limit, int(samples))
    upper: list[Any] = []
    lower: list[Any] = []
    for x_value in x_values:
        x = float(x_value)
        y = centerline_offset_um(x, geometry)
        slope = centerline_slope(x, geometry)
        norm = math.sqrt(1.0 + slope**2)
        normal_x = -slope / norm
        normal_y = 1.0 / norm
        upper.append(meep.Vector3(x + 0.5 * width * normal_x, y + 0.5 * width * normal_y, z_bottom_um))
        lower.append(meep.Vector3(x - 0.5 * width * normal_x, y - 0.5 * width * normal_y, z_bottom_um))
    # Counter-clockwise winding is required for a consistently oriented prism.
    return lower + list(reversed(upper))


def _complex_pair(value: complex) -> dict[str, float]:
    return {"real": float(value.real), "imag": float(value.imag)}


def _mode_coefficients(simulation: Any, monitor: Any) -> tuple[complex, complex]:
    """Return forward/backward unit-power-normalized coefficients of mode band 1."""
    result = simulation.get_eigenmode_coefficients(monitor, [1])
    alpha = np.asarray(result.alpha)
    if alpha.ndim != 3 or alpha.shape[0] < 1 or alpha.shape[1] < 1 or alpha.shape[2] != 2:
        raise RuntimeError(f"Unexpected Meep eigenmode coefficient array shape: {alpha.shape}")
    return complex(alpha[0, 0, 0]), complex(alpha[0, 0, 1])


def _run_case(
    meep: Any,
    *,
    materials: dict[str, Any],
    model: dict[str, Any],
    include_curved_guide: bool,
    resolution: int,
) -> dict[str, Any]:
    geometry_cfg = model["geometry"]
    sim_cfg = model["simulation"]
    substrate_cfg = model["substrate"]
    optical = materials["optical"]

    width = float(geometry_cfg["core_width_um"])
    core_height = float(geometry_cfg["core_thickness_um"])
    core_z = float(geometry_cfg["core_center_z_um"])
    box = float(geometry_cfg["box_thickness_um"])
    radius = float(geometry_cfg["ring_radius_um"])
    arc_half = float(geometry_cfg["arc_half_length_um"])
    transition = float(geometry_cfg["tangent_transition_length_um"])
    pml = float(sim_cfg["pml_thickness_um"])
    cell_x = float(sim_cfg["cell_size_x_um"])
    cell_y = float(sim_cfg["cell_size_y_um"])
    cell_z = float(sim_cfg["cell_size_z_um"])
    x_source = float(sim_cfg["source_x_um"])
    x_input = float(sim_cfg["input_monitor_x_um"])
    x_output = float(sim_cfg["output_monitor_x_um"])
    monitor_y = float(sim_cfg["mode_monitor_span_y_um"])
    monitor_z = float(sim_cfg["mode_monitor_span_z_um"])
    wavelength_um = float(sim_cfg["wavelength_nm"]) / 1000.0
    frequency = 1.0 / wavelength_um
    bandwidth = float(sim_cfg["source_bandwidth_fraction"]) * frequency

    n_sin = float(optical["sin_refractive_index"]["n_1550"])
    n_oxide = float(optical["sio2_refractive_index"]["n_1550"])
    n_si = float(substrate_cfg["refractive_index_1550"])
    sin_medium = meep.Medium(index=n_sin)
    oxide_medium = meep.Medium(index=n_oxide)
    si_medium = meep.Medium(index=n_si)

    z_bottom = -0.5 * cell_z
    substrate_top = core_z - 0.5 * core_height - box
    substrate_depth = substrate_top - z_bottom
    if substrate_depth <= 0.0:
        raise ValueError("Simulation cell is not deep enough to contain the BOX and substrate.")
    substrate = meep.Block(
        size=meep.Vector3(meep.inf, meep.inf, substrate_depth),
        center=meep.Vector3(0, 0, z_bottom + 0.5 * substrate_depth),
        material=si_medium,
    )
    bus = meep.Block(
        size=meep.Vector3(meep.inf, width, core_height),
        center=meep.Vector3(0, float(geometry_cfg["bus_center_y_um"]), core_z),
        material=sin_medium,
    )

    box_oxide = meep.Block(
        size=meep.Vector3(meep.inf, meep.inf, box),
        center=meep.Vector3(0, 0, substrate_top + 0.5 * box),
        material=oxide_medium,
    )
    top_cladding = float(geometry_cfg["top_cladding_thickness_um"])
    top_oxide = meep.Block(
        size=meep.Vector3(meep.inf, meep.inf, top_cladding),
        center=meep.Vector3(0, 0, core_z + 0.5 * core_height + 0.5 * top_cladding),
        material=oxide_medium,
    )

    geometry = [substrate, box_oxide, top_oxide, bus]
    if include_curved_guide:
        vertices = _profile_vertices(
            geometry_cfg,
            0.5 * cell_x,
            int(geometry_cfg["boundary_sampling_points"]),
            meep,
            core_z - 0.5 * core_height,
        )
        curved_guide = meep.Prism(
            vertices=vertices,
            height=core_height,
            axis=meep.Vector3(0, 0, 1),
            material=sin_medium,
        )
        geometry.append(curved_guide)

    source = meep.EigenModeSource(
        src=meep.GaussianSource(frequency=frequency, fwidth=bandwidth),
        center=meep.Vector3(x_source, 0, core_z),
        size=meep.Vector3(0, monitor_y, monitor_z),
        direction=meep.X,
        eig_band=int(sim_cfg["source_mode_band"]),
        eig_match_freq=True,
        eig_resolution=resolution,
    )
    simulation = meep.Simulation(
        cell_size=meep.Vector3(cell_x, cell_y, cell_z),
        boundary_layers=[meep.PML(pml)],
        geometry=geometry,
        sources=[source],
        default_material=meep.air,
        resolution=resolution,
        Courant=float(sim_cfg["courant_factor"]),
        dimensions=3,
    )
    input_monitor = simulation.add_flux(
        frequency, 0, 1,
        meep.FluxRegion(
            center=meep.Vector3(x_input, 0, core_z),
            size=meep.Vector3(0, monitor_y, monitor_z),
        ),
    )
    bus_output_monitor = simulation.add_flux(
        frequency, 0, 1,
        meep.FluxRegion(
            center=meep.Vector3(x_output, 0, core_z),
            size=meep.Vector3(0, monitor_y, monitor_z),
        ),
    )
    ring_output_monitor = None
    if include_curved_guide:
        ring_port_y = centerline_offset_um(x_output, geometry_cfg)
        ring_output_monitor = simulation.add_flux(
            frequency, 0, 1,
            meep.FluxRegion(
                center=meep.Vector3(x_output, ring_port_y, core_z),
                size=meep.Vector3(0, monitor_y, monitor_z),
            ),
        )

    started = time.monotonic()
    try:
        stop_condition = meep.stop_when_fields_decayed(
            float(sim_cfg["decay_interval_time_units"]),
            meep.Ey,
            meep.Vector3(x_output, 0, core_z),
            float(sim_cfg["decay_threshold"]),
        )
        simulation.run(until_after_sources=stop_condition)
        input_coeff = _mode_coefficients(simulation, input_monitor)
        bus_coeff = _mode_coefficients(simulation, bus_output_monitor)
        ring_coeff = (
            _mode_coefficients(simulation, ring_output_monitor)
            if ring_output_monitor is not None
            else None
        )
        flux_report = {
            "input_net_flux": float(meep.get_fluxes(input_monitor)[0]),
            "bus_output_net_flux": float(meep.get_fluxes(bus_output_monitor)[0]),
            "ring_output_net_flux": (
                float(meep.get_fluxes(ring_output_monitor)[0])
                if ring_output_monitor is not None
                else None
            ),
        }
        elapsed = time.monotonic() - started
    finally:
        simulation.reset_meep()

    return {
        "input_forward": input_coeff[0],
        "input_backward": input_coeff[1],
        "bus_output_forward": bus_coeff[0],
        "bus_output_backward": bus_coeff[1],
        "ring_output_forward": ring_coeff[0] if ring_coeff else None,
        "ring_output_backward": ring_coeff[1] if ring_coeff else None,
        "flux": flux_report,
        "elapsed_seconds": float(elapsed),
    }


def run(
    materials: dict[str, Any],
    model: dict[str, Any],
    *,
    resolution: int | None = None,
) -> dict[str, Any]:
    validate_inputs(materials, model)
    try:
        import meep as mp
    except ImportError as exc:
        raise RuntimeError(
            "Meep is required. On Ubuntu 22.04 install the python3-meep package "
            "and run this script with /usr/bin/python3."
        ) from exc

    sim_cfg = model["simulation"]
    geometry_cfg = model["geometry"]
    monitor_z = float(sim_cfg["mode_monitor_span_z_um"])
    core_height = float(geometry_cfg["core_thickness_um"])
    box = float(geometry_cfg["box_thickness_um"])
    actual_resolution = int(resolution or sim_cfg["resolution_pixels_per_um"])
    if actual_resolution < 8:
        raise ValueError("Resolution must be at least 8 pixels per micrometre for the prototype.")
    mp.verbosity(0)

    reference = _run_case(
        mp, materials=materials, model=model,
        include_curved_guide=False, resolution=actual_resolution,
    )
    device = _run_case(
        mp, materials=materials, model=model,
        include_curved_guide=True, resolution=actual_resolution,
    )
    incident = reference["input_forward"]
    if abs(incident) < 1e-12:
        raise RuntimeError("Reference input mode coefficient is too small to normalize the FDTD result.")

    reference_input_flux = float(reference["flux"]["input_net_flux"])
    reference_output_flux = float(reference["flux"]["bus_output_net_flux"])
    reference_flux_transmission = (
        reference_output_flux / reference_input_flux
        if abs(reference_input_flux) > 1e-15
        else float("nan")
    )

    s11 = device["input_backward"] / incident
    s21_bus = device["bus_output_forward"] / incident
    s21_ring = device["ring_output_forward"] / incident
    reference_bus = reference["bus_output_forward"] / incident
    reflection_power = abs(s11) ** 2
    through_power = abs(s21_bus) ** 2
    cross_power = abs(s21_ring) ** 2
    unaccounted = 1.0 - reflection_power - through_power - cross_power

    checks = {
        "reference_input_mode_nonzero": bool(abs(incident) >= 1e-12),
        "reference_straight_bus_guided_power_finite": bool(math.isfinite(abs(reference_bus) ** 2)),
        "reference_straight_bus_flux_ratio_finite": bool(math.isfinite(reference_flux_transmission)),
        "complex_coefficients_finite": all(
            math.isfinite(v)
            for value in (s11, s21_bus, s21_ring)
            for v in (value.real, value.imag)
        ),
    }
    if not all(checks.values()):
        raise RuntimeError("The 3-D FDTD prototype produced non-finite or invalid mode coefficients.")

    return {
        "schema_version": 1,
        "model_id": model["id"],
        "status": "FINITE_3D_CURVED_COUPLER_FDTD_PROTOTYPE_NOT_QUALIFIED",
        "fabrication_ready": False,
        "solver": {
            "package": "Meep",
            "package_version": str(getattr(mp, "__version__", "version_not_exposed_by_package")),
            "formulation": "Three-dimensional Yee-lattice finite-difference time-domain Maxwell solver",
            "dimensions": 3,
            "mode_solver": "MPB-backed eigenmode source and modal decomposition",
            "resolution_pixels_per_um": actual_resolution,
            "courant_factor": float(sim_cfg["courant_factor"]),
            "mesh_convergence_status": "NOT_RUN_SINGLE_RESOLUTION",
            "pml_convergence_status": "NOT_RUN_SINGLE_PML_CONFIGURATION",
        },
        "material_model": {
            "sin_refractive_index_1550": float(optical_index(materials, "sin")),
            "sio2_refractive_index_1550": float(optical_index(materials, "sio2")),
            "silicon_substrate_refractive_index_1550": float(model["substrate"]["refractive_index_1550"]),
            "silicon_substrate_source": model["substrate"]["source"],
            "silicon_substrate_source_doi": model["substrate"]["source_doi"],
            "silicon_substrate_is_pdk_supplied": False,
            "assumption": "Real, lossless, wavelength-independent epsilon at 1550 nm; no material absorption or dispersion.",
            "pdk_commit": model["pdk_commit"],
        },
        "geometry": {
            "type": "finite_straight_bus_and_finite_curved_ring_segment_with_C2_straight_port_transitions",
            "bus_ring_edge_gap_um": float(model["geometry"]["bus_ring_edge_gap_um"]),
            "ring_radius_um": float(model["geometry"]["ring_radius_um"]),
            "core_width_um": float(model["geometry"]["core_width_um"]),
            "core_thickness_um": float(model["geometry"]["core_thickness_um"]),
            "arc_half_length_um": float(model["geometry"]["arc_half_length_um"]),
            "tangent_transition_length_um": float(model["geometry"]["tangent_transition_length_um"]),
            "ring_output_port_y_um": float(centerline_offset_um(float(sim_cfg["output_monitor_x_um"]), model["geometry"])),
            "output_ports_parallel": True,
            "output_ports_straight_for_modal_decomposition": True,
        },
        "ports": {
            "excitation": "fundamental guided mode band 1 launched from the straight bus input",
            "output_modes": "fundamental guided mode band 1 at the straight bus and curved-guide output ports",
            "normalization": "forward bus input coefficient from a separate straight-bus reference run",
            "reference_normalization": {
                "method": "same-resolution straight-bus reference; forward fundamental-mode coefficient at the input plane",
                "source_to_input_monitor_distance_um": float(abs(float(sim_cfg["input_monitor_x_um"]) - float(sim_cfg["source_x_um"]))),
                "input_to_output_monitor_distance_um": float(float(sim_cfg["output_monitor_x_um"]) - float(sim_cfg["input_monitor_x_um"])),
                "raw_flux_transmission": float(reference_flux_transmission),
                "fundamental_mode_power_transmission": float(abs(reference_bus) ** 2),
                "fundamental_mode_capture_fraction_of_flux": float((abs(reference_bus) ** 2) / reference_flux_transmission) if reference_flux_transmission > 1e-15 else None,
                "modal_cross_section_z_min_um": float(float(geometry_cfg["core_center_z_um"]) - 0.5 * monitor_z),
                "modal_cross_section_z_max_um": float(float(geometry_cfg["core_center_z_um"]) + 0.5 * monitor_z),
                "mpb_mode_cross_section_excludes_silicon_substrate": bool(float(geometry_cfg["core_center_z_um"]) - 0.5 * monitor_z > float(geometry_cfg["core_center_z_um"]) - 0.5 * core_height - box),
                "full_fdtd_geometry_includes_silicon_substrate": True,
            },
            "complex_s_parameters_complete": False,
            "s_parameters": {
                "S11_bus_reflection": _complex_pair(s11),
                "S21_bus_through": _complex_pair(s21_bus),
                "S21_curved_guide_cross": _complex_pair(s21_ring),
                "S21_straight_reference": _complex_pair(reference_bus),
            },
            "phase_rad": {
                "S11_bus_reflection": float(math.atan2(s11.imag, s11.real)),
                "S21_bus_through": float(math.atan2(s21_bus.imag, s21_bus.real)),
                "S21_curved_guide_cross": float(math.atan2(s21_ring.imag, s21_ring.real)),
            },
        },
        "power_fractions": {
            "bus_reflection": float(reflection_power),
            "bus_through": float(through_power),
            "curved_guide_cross": float(cross_power),
            "unaccounted_modal_power": float(unaccounted),
            "straight_reference_bus_through": float(abs(reference_bus) ** 2),
            "straight_reference_flux_transmission": float(reference_flux_transmission),
            "interpretation": (
                "Modal power in the monitored fundamental modes only. The residual includes radiation, "
                "higher-order modes, substrate leakage and numerical imbalance; it is not a measured loss."
            ),
        },
        "raw_flux": {
            "reference_run": reference["flux"],
            "coupler_run": device["flux"],
        },
        "runtime_seconds": {
            "straight_reference": reference["elapsed_seconds"],
            "curved_coupler": device["elapsed_seconds"],
        },
        "numerical_checks": checks,
        "qualification": {
            "status": "NOT_QUALIFIED_SINGLE_MESH_PROTOTYPE",
            "minimum_resolution_for_qualification_pixels_per_um": int(model["qualification"]["minimum_resolution_for_qualification_pixels_per_um"]),
            "required_resolution_sweep_pixels_per_um": model["qualification"]["required_resolution_sweep_pixels_per_um"],
            "required_convergence_checks": model["qualification"]["required_convergence_checks"],
        },
        "limitations": [
            "This run uses one mesh resolution and one PML/domain configuration; no convergence pass is claimed.",
            "The 1550 nm material constants are real and non-dispersive; substrate index is literature-sourced and not foundry-supplied.",
            "No roughness, fabrication bias, metal heater/contact absorption, or temperature-dependent material response is included.",
            "The reported S coefficients cover one bus input and the fundamental modes at two output ports; the full multiport scattering matrix is not computed.",
            "The curved guide is a local ring segment with C2 transitions to straight output ports, not a complete ring resonator.",
            "No foundry review, physical measurements, or fabrication qualification is implied.",
        ],
    }


def optical_index(materials: dict[str, Any], name: str) -> float:
    if name == "sin":
        return float(materials["optical"]["sin_refractive_index"]["n_1550"])
    if name == "sio2":
        return float(materials["optical"]["sio2_refractive_index"]["n_1550"])
    raise ValueError(f"Unknown optical material: {name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resolution", type=int, default=None, help="Override the configured FDTD pixels per micrometre.")
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH, help="Output JSON report path.")
    args = parser.parse_args()

    materials, model = load_inputs()
    report = run(materials, model, resolution=args.resolution)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
