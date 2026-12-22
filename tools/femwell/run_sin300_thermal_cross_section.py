#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""2-D FEMwell heater thermal cross-section for the CORNERSTONE SiN300 CROW.

A local SiN/SiO2/BOX/Si/TiN cross-section is solved with volumetric Joule
heating normalized to 1 W per metre of heater length. A full-vector
straight-guide mode perturbation uses the computed region-average thermal
rise and literature thermo-optic coefficients.

This is a local infinite-length cross-section study, not 3-D eight-ring
thermal crosstalk, foundry-qualified FEM, or an operating-point calculation.
"""

from __future__ import annotations

import json
import sys
from collections import OrderedDict
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from shapely.geometry import LineString, box
from skfem import Basis, ElementTriP0
from skfem.io import from_meshio

from femwell.mesh import mesh_from_OrderedDict
from femwell.thermal import solve_thermal

ROOT = Path(__file__).resolve().parents[2]
MATERIALS_PATH = ROOT / "config" / "sin300_material_properties.yaml"
HEATER_PATH = ROOT / "config" / "sin300_heater_model.yaml"
OPTICAL_REPORT_PATH = ROOT / "results" / "sin300_full_vector_fem_screen.json"
OUTPUT_PATH = ROOT / "results" / "sin300_femwell_thermal_cross_section.json"


def build_thermal_mesh() -> Any:
    """Build the thermal mesh with micrometre-valued coordinates.

    FEMwell's Gmsh geometry tracker uses an absolute coordinate tolerance, so
    this function must supply geometry in um (not SI metres) at this scale.
    """
    x_half_um = 10.0
    y_bottom_um = -20.0
    heater_bottom_um = 2.3
    heater_top_um = 2.52

    shapes: OrderedDict[str, Any] = OrderedDict()
    shapes["bottom"] = LineString([(-x_half_um, y_bottom_um), (x_half_um, y_bottom_um)])
    shapes["core"] = box(-0.6, 0.0, 0.6, 0.3)
    # Heater lies 3 um inward from the optical guide's centreline.
    shapes["heater"] = box(-4.0, heater_bottom_um, -2.0, heater_top_um)
    shapes["oxide_top"] = box(-x_half_um, 0.0, x_half_um, heater_bottom_um)
    shapes["oxide_box"] = box(-x_half_um, -3.0, x_half_um, 0.0)
    shapes["silicon_substrate"] = box(-x_half_um, y_bottom_um, x_half_um, -3.0)

    resolutions = {
        "core": {"resolution": 0.04, "distance": 1.0},
        "heater": {"resolution": 0.04, "distance": 1.0},
        "oxide_top": {"resolution": 0.25, "distance": 1.0},
        "oxide_box": {"resolution": 0.5, "distance": 1.0},
    }
    mesh_io = mesh_from_OrderedDict(
        shapes,
        resolutions,
        default_resolution_min=0.025,
        default_resolution_max=0.8,
        mesh_scaling_factor=1.0,
    )
    return from_meshio(mesh_io)

def mean_temperature_on_region(
    basis0: Any, temperature_p0: np.ndarray, region: str
) -> float:
    """Return mean piecewise-constant temperature for a named material region."""
    dofs = basis0.get_dofs(elements=region).all()
    if len(dofs) == 0:
        raise RuntimeError(f"Thermal mesh has no elements in region '{region}'.")
    return float(np.mean(temperature_p0[dofs]))


def solve_thermal_case(
    mesh: Any,
    *,
    oxide_k_w_mk: float,
    sin_k_w_mk: float,
    silicon_k_w_mk: float,
    tin_k_w_mk: float,
    tin_resistivity_ohm_m: float,
    power_per_length_w_m: float = 1.0,
) -> dict[str, Any]:
    """Solve one steady-state cross-section normalized to P' W/m heater length."""
    basis0 = Basis(mesh, ElementTriP0(), intorder=4)
    conductivity = basis0.zeros()
    for region, value in {
        "core": sin_k_w_mk,
        "oxide_top": oxide_k_w_mk,
        "oxide_box": oxide_k_w_mk,
        "silicon_substrate": silicon_k_w_mk,
        "heater": tin_k_w_mk,
    }.items():
        conductivity[basis0.get_dofs(elements=region)] = float(value)

    heater_cfg = yaml.safe_load(HEATER_PATH.read_text(encoding="utf-8"))["geometry"]
    area_m2 = (
        float(heater_cfg["heater_width_um"]) * 1.0e-6
        * float(heater_cfg["heater_thickness_um"]) * 1.0e-6
    )
    sigma_s_m = 1.0 / float(tin_resistivity_ohm_m)
    # For a uniform resistive strip, P' = J^2 rho A. This selects J for
    # a normalized 1 W/m source; it is not a voltage-driven operating point.
    current_density_a_m2 = np.sqrt(
        float(power_per_length_w_m)
        / (float(tin_resistivity_ohm_m) * area_m2)
    )
    # FEMwell's weak form uses micrometre coordinates: source scales by 1e-12.
    current_density_mesh_units = current_density_a_m2 * 1.0e-6

    basis, temperature = solve_thermal(
        basis0,
        conductivity,
        specific_conductivity={"heater": sigma_s_m},
        current_densities={"heater": current_density_mesh_units},
        fixed_boundaries={"bottom": 0.0},
        order=1,
    )
    temperature_p0 = basis0.project(basis.interpolate(temperature))
    core_k = mean_temperature_on_region(basis0, temperature_p0, "core")
    heater_k = mean_temperature_on_region(basis0, temperature_p0, "heater")
    oxide_top_k = mean_temperature_on_region(basis0, temperature_p0, "oxide_top")
    oxide_box_k = mean_temperature_on_region(basis0, temperature_p0, "oxide_box")

    radius_m = float(heater_cfg["heater_centerline_radius_um"]) * 1.0e-6
    arc_length_m = radius_m * np.deg2rad(float(heater_cfg["heater_arc_sweep_deg"]))
    arc_power_w = float(power_per_length_w_m) * arc_length_m
    return {
        "power_per_length_w_m_scenario": float(power_per_length_w_m),
        "current_a_scenario": float(current_density_a_m2 * area_m2),
        "current_density_a_m2_scenario": float(current_density_a_m2),
        "core_average_temperature_rise_k": core_k,
        "heater_average_temperature_rise_k": heater_k,
        "top_oxide_average_temperature_rise_k": oxide_top_k,
        "box_oxide_average_temperature_rise_k": oxide_box_k,
        "thermal_impedance_core_k_m_per_w": float(core_k / power_per_length_w_m),
        "modeled_heater_arc_length_m": float(arc_length_m),
        "heater_arc_power_w_for_unit_w_m_scenario": float(arc_power_w),
        "implied_arc_thermal_resistance_k_per_w_scenario": float(core_k / arc_power_w),
        "material_inputs_w_mk": {
            "oxide": float(oxide_k_w_mk),
            "sin": float(sin_k_w_mk),
            "silicon": float(silicon_k_w_mk),
            "tin": float(tin_k_w_mk),
        },
        "electrical_inputs": {
            "tin_resistivity_ohm_m_assumed": float(tin_resistivity_ohm_m),
            "tin_conductivity_s_m_assumed": float(sigma_s_m),
            "contacts_and_leads_included": False,
            "interpretation": "Normalized source only; no safe voltage/current/temperature can be inferred.",
        },
    }


def run_full_vector_thermo_optic_perturbation(
    materials: dict[str, Any],
    optical_report: dict[str, Any],
    *,
    core_temperature_k: float,
    top_oxide_temperature_k: float,
    box_temperature_k: float,
) -> dict[str, Any]:
    """Re-solve the full-vector straight guide using region-average temperatures."""
    sys.path.insert(0, str(ROOT / "tools"))
    import solve_sin300_full_vector_modes as optical_solver  # noqa: E402

    optical = materials["optical"]
    basis, node_count = optical_solver._mesh_and_basis([0.0], optical)
    n_core = optical_solver._index_at(optical["sin_refractive_index"], 1550.0)
    n_oxide = optical_solver._index_at(optical["sio2_refractive_index"], 1550.0)
    thermo = optical["thermo_optic"]

    mean_oxide_temperature = 0.5 * (top_oxide_temperature_k + box_temperature_k)
    hot_n_core = n_core + float(thermo["sin_dn_dT_per_k"]) * core_temperature_k
    hot_n_oxide = n_oxide + float(thermo["sio2_dn_dT_per_k"]) * mean_oxide_temperature
    epsilon = basis.zeros()
    epsilon[basis.get_dofs(elements="oxide")] = hot_n_oxide**2
    epsilon[basis.get_dofs(elements="core")] = hot_n_core**2

    from femwell.maxwell.waveguide import compute_modes

    modes = compute_modes(
        basis,
        epsilon,
        wavelength=1.55,
        num_modes=3,
        order=2,
        solver="scipy",
    )
    selected = optical_solver._te_modes(modes, 1)[0]
    cold_neff = float(optical_report["single_guide"]["effective_index_1550"])
    hot_neff = float(np.real(selected.n_eff))
    group_index = float(optical_report["single_guide"]["group_index_1550"])
    delta_neff = hot_neff - cold_neff
    wavelength_shift_pm = 1550.0 * delta_neff / group_index * 1000.0
    return {
        "cold_neff": cold_neff,
        "hot_neff_piecewise_average_temperature": hot_neff,
        "delta_neff": float(delta_neff),
        "group_index_used": group_index,
        "resonance_wavelength_shift_pm_scenario": float(wavelength_shift_pm),
        "core_temperature_k": float(core_temperature_k),
        "mean_oxide_temperature_k": float(mean_oxide_temperature),
        "optical_mesh_node_count": int(node_count),
        "thermo_optic_coefficients_are_literature_scenarios": True,
        "scope": (
            "Full-vector straight-guide mode with material-average temperatures from "
            "a 2-D infinite-length thermal cross-section; not full ring thermal-optical "
            "feedback, metal-inclusive loss, or 8-ring crosstalk."
        ),
    }


def build_report() -> dict[str, Any]:
    materials = yaml.safe_load(MATERIALS_PATH.read_text(encoding="utf-8"))
    heater = yaml.safe_load(HEATER_PATH.read_text(encoding="utf-8"))
    optical_report = json.loads(OPTICAL_REPORT_PATH.read_text(encoding="utf-8"))
    mesh = build_thermal_mesh()
    thermal_cfg = materials["thermal"]
    electrical_cfg = heater["electrical"]

    nominal = solve_thermal_case(
        mesh,
        oxide_k_w_mk=float(thermal_cfg["oxide_k_w_mk_nominal"]),
        sin_k_w_mk=float(thermal_cfg["sin_k_w_mk_nominal"]),
        silicon_k_w_mk=float(thermal_cfg["silicon_k_w_mk_nominal"]),
        tin_k_w_mk=float(thermal_cfg["tin_k_w_mk_nominal"]),
        tin_resistivity_ohm_m=float(electrical_cfg["tin_resistivity_ohm_m"]),
    )
    corners = []
    for label, index in (("low_conductivity_corner", 0), ("high_conductivity_corner", 1)):
        corners.append(
            {
                "label": label,
                **solve_thermal_case(
                    mesh,
                    oxide_k_w_mk=float(thermal_cfg["oxide_k_w_mk_range"][index]),
                    sin_k_w_mk=float(thermal_cfg["sin_k_w_mk_range"][index]),
                    silicon_k_w_mk=float(thermal_cfg["silicon_k_w_mk_range"][index]),
                    tin_k_w_mk=float(thermal_cfg["tin_k_w_mk_range"][index]),
                    tin_resistivity_ohm_m=float(electrical_cfg["tin_resistivity_ohm_m"]),
                ),
            }
        )

    thermo_optic = run_full_vector_thermo_optic_perturbation(
        materials,
        optical_report,
        core_temperature_k=nominal["core_average_temperature_rise_k"],
        top_oxide_temperature_k=nominal["top_oxide_average_temperature_rise_k"],
        box_temperature_k=nominal["box_oxide_average_temperature_rise_k"],
    )

    # Scenario-only half-FSR (pi-equivalent) tuning estimate. The local 2-D
    # thermal solve is used to estimate core dT per heater W/m. We show both
    # arc-only power and uniform full-filament path power; neither includes
    # contacts, nor predicts the thermal effect of the leads.
    optical = materials["optical"]
    wavelength_m = float(optical["wavelength_nm"]) * 1.0e-9
    fsr_hz = float(optical_report["single_guide"]["ring_fsr_ghz"]) * 1.0e9
    fsr_nm = wavelength_m**2 * fsr_hz / 299_792_458.0 * 1.0e9
    resonance_sensitivity_pm_k = (
        thermo_optic["resonance_wavelength_shift_pm_scenario"]
        / thermo_optic["core_temperature_k"]
    )
    pi_target_shift_pm = fsr_nm * 500.0
    required_core_temperature_k = pi_target_shift_pm / resonance_sensitivity_pm_k
    required_power_per_length_w_m = (
        required_core_temperature_k / nominal["thermal_impedance_core_k_m_per_w"]
    )
    heater_geometry = heater["geometry"]
    arc_length_m = nominal["modeled_heater_arc_length_m"]
    full_path_length_m = (
        float(heater_geometry["heater_centerline_radius_um"]) * 1.0e-6
        * np.deg2rad(float(heater_geometry["heater_arc_sweep_deg"]))
        + 2.0 * float(heater_geometry["radial_lead_length_um"]) * 1.0e-6
    )
    current_scale_for_pi = float(np.sqrt(required_power_per_length_w_m))
    pi_current_a_scenario = nominal["current_a_scenario"] * current_scale_for_pi
    pi_current_density_a_m2_scenario = (
        nominal["current_density_a_m2_scenario"] * current_scale_for_pi
    )
    pi_equivalent_tuning_screen = {
        "status": "LINEARIZED_LOCAL_CROSS_SECTION_SCENARIO_NOT_VALIDATED_RING_TUNING",
        "ring_fsr_nm_from_full_vector_group_index": float(fsr_nm),
        "half_fsr_resonance_shift_pm_pi_equivalent": float(pi_target_shift_pm),
        "thermo_optic_resonance_sensitivity_pm_per_k": float(resonance_sensitivity_pm_k),
        "required_core_temperature_rise_k_scenario": float(required_core_temperature_k),
        "required_power_per_length_w_m_scenario": float(required_power_per_length_w_m),
        "arc_only_heater_power_mw_scenario": float(required_power_per_length_w_m * arc_length_m * 1.0e3),
        "full_filament_path_length_um_including_leads": float(full_path_length_m * 1.0e6),
        "uniform_full_filament_electrical_power_mw_scenario": float(
            required_power_per_length_w_m * full_path_length_m * 1.0e3
        ),
        "uniform_full_filament_current_ma_scenario": float(pi_current_a_scenario * 1.0e3),
        "uniform_full_filament_current_density_a_m2_scenario": float(
            pi_current_density_a_m2_scenario
        ),
        "scope": (
            "Derived from a local infinite-length thermal slice and a piecewise-average "
            "thermo-optic perturbation. Full path power assumes the same linear Joule "
            "power per length through leads; it omits their distinct thermal coupling, "
            "contact heating, other rings, and nonlinear/temperature-dependent effects."
        ),
        "not_an_operating_recommendation": True,
    }
    return {
        "status": "FEMWELL_2D_THERMAL_HEATER_CROSS_SECTION_NOT_3D_ARRAY_QUALIFICATION",
        "fabrication_ready": False,
        "solver": {
            "name": "FEMwell solve_thermal",
            "repository": "https://github.com/HelgeGehring/femwell",
            "commit": "be2c54763f6215757fd2dac543c9385a82ca5b26",
            "license": "GPL-3.0-or-later",
            "mesh_scaling": "SI geometry scaled 1e6 to micrometre coordinates",
            "source_normalization": "1 W/m heater length; not a drive point",
        },
        "geometry": {
            "heater_width_um": float(heater["geometry"]["heater_width_um"]),
            "heater_thickness_um": float(heater["geometry"]["heater_thickness_um"]),
            "heater_inner_offset_um": 3.0,
            "top_cladding_um": 2.0,
            "box_um": 3.0,
            "finite_silicon_substrate_depth_um": 17.0,
            "boundary_conditions": "bottom of finite Si substrate fixed at zero rise; sides/top insulated",
            "heater_arc_degrees": 300.0,
            "heater_centerline_radius_um": 77.0,
            "omitted": [
                "full 3-D curved heater arc and the other seven heaters",
                "radial leads and Al pads as separate thermal/electrical heat sources",
                "film-interface thermal boundary resistance",
                "wafer chuck, die attach, package and transient response",
            ],
        },
        "nominal": nominal,
        "conductivity_corner_sensitivity": corners,
        "full_vector_thermo_optic_perturbation": thermo_optic,
        "pi_equivalent_tuning_screen": pi_equivalent_tuning_screen,
        "qualification_blockers": [
            "2-D infinite-length cross-section is not a 3-D eight-ring thermal/crosstalk model.",
            "TiN thermal/electrical properties and thermo-optic coefficients are literature scenarios, not CORNERSTONE specifications.",
            "Contacts, radial leads, interface resistances and actual wafer/package boundaries are omitted.",
            "No full 8x8 thermal impedance matrix is produced by this cross-section solver.",
            "No safe voltage, current-density, temperature or lifetime limit is declared.",
        ],
    }


def main() -> int:
    report = build_report()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
