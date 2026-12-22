#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Run full-vector 2-D FEM optical modes and a 2-D thermal heater cross-section.

The optical eigenmode solve uses FEMwell's full-vector Maxwell formulation
for the SiN300 straight strip and a parallel two-guide diagnostic. A separate
bent single-guide solve uses FEMwell's radius-aware formulation. The thermal
solve uses a 2-D cross-section with a volumetric Joule source representing
one watt per metre of heater length.

This is not a 3-D ring-array simulation, full 3-D thermal model, metal-loss
calculation, process measurement, or foundry qualification. All missing
material data remain explicit assumptions.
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

from femwell.maxwell.waveguide import compute_modes
from femwell.mesh import mesh_from_OrderedDict
from femwell.thermal import solve_thermal

ROOT = Path(__file__).resolve().parents[2]
MATERIALS_PATH = ROOT / "config" / "sin300_material_properties.yaml"
HEATER_PATH = ROOT / "config" / "sin300_heater_model.yaml"
OUTPUT_PATH = ROOT / "results" / "sin300_femwell_full_vector_thermal.json"
FEMWELL_COMMIT = "be2c54763f6215757fd2dac543c9385a82ca5b26"
FEMWELL_REPOSITORY = "https://github.com/HelgeGehring/femwell"
C0 = 299_792_458.0


def pdk_index(material: dict[str, float], wavelength_nm: float) -> float:
    samples = np.array(
        [
            [1545.0, float(material["n_1545"])],
            [1550.0, float(material["n_1550"])],
            [1555.0, float(material["n_1555"])],
        ],
        dtype=float,
    )
    if wavelength_nm < samples[0, 0] or wavelength_nm > samples[-1, 0]:
        raise ValueError("Wavelength is outside the pinned PDK interpolation samples.")
    return float(np.interp(wavelength_nm, samples[:, 0], samples[:, 1]))


def make_optical_mesh(centres_um: list[float]) -> tuple[Any, Any, list[str]]:
    """Build a 2-D cross-section using SI geometry; return mesh in micrometres."""
    half_width_m = 8.0e-6
    core_h_m = 0.3e-6
    core_w_m = 1.2e-6
    core_labels = [f"core_{i}" for i in range(len(centres_um))]
    shapes: OrderedDict[str, Any] = OrderedDict()

    # Higher-priority cores are inserted before the oxide background regions.
    for label, centre_um in zip(core_labels, centres_um):
        xc = float(centre_um) * 1e-6
        shapes[label] = box(
            xc - core_w_m / 2,
            0.0,
            xc + core_w_m / 2,
            core_h_m,
        )

    # Actual nominal top oxide (2 um above the core top), plus a 3 um
    # numerical oxide buffer to keep artificial boundaries away from the mode.
    shapes["oxide_top"] = box(-half_width_m, 0.0, half_width_m, 2.3e-6)
    shapes["oxide_top_buffer"] = box(-half_width_m, 2.3e-6, half_width_m, 5.3e-6)
    # Actual 3 um BOX plus a further 5 um oxide numerical buffer underneath.
    shapes["oxide_box"] = box(-half_width_m, -3.0e-6, half_width_m, 0.0)
    shapes["oxide_bottom_buffer"] = box(-half_width_m, -8.0e-6, half_width_m, -3.0e-6)

    resolutions = {
        label: {"resolution": 0.04e-6, "distance": 1.5e-6}
        for label in core_labels
    }
    mesh_io = mesh_from_OrderedDict(
        shapes,
        resolutions,
        default_resolution_min=0.025e-6,
        default_resolution_max=0.6e-6,
        mesh_scaling_factor=1e6,
    )
    mesh = from_meshio(mesh_io)
    basis0 = Basis(mesh, ElementTriP0(), intorder=4)
    return mesh, basis0, core_labels


def optical_epsilon(
    basis0: Any,
    core_labels: list[str],
    n_core: float,
    n_oxide: float,
    oxide_temperatures_k: dict[str, float] | None = None,
    core_temperature_k: float = 0.0,
    thermo: dict[str, float] | None = None,
) -> np.ndarray:
    epsilon = basis0.zeros(dtype=complex)
    oxide_names = [
        "oxide_top",
        "oxide_top_buffer",
        "oxide_box",
        "oxide_bottom_buffer",
    ]
    if thermo is not None:
        n_core = n_core + float(thermo["sin_dn_dT_per_k"]) * core_temperature_k
    for label in core_labels:
        epsilon[basis0.get_dofs(elements=label)] = n_core**2
    for label in oxide_names:
        temp = 0.0 if oxide_temperatures_k is None else float(
            oxide_temperatures_k.get(label, 0.0)
        )
        n_local = n_oxide
        if thermo is not None:
            n_local += float(thermo["sio2_dn_dT_per_k"]) * temp
        epsilon[basis0.get_dofs(elements=label)] = n_local**2
    return epsilon


def choose_te_modes(modes: list[Any], count: int) -> list[Any]:
    scored = [(float(np.real(mode.te_fraction)), float(np.real(mode.n_eff)), mode) for mode in modes]
    te_like = [item for item in scored if item[0] >= 0.5]
    if len(te_like) < count:
        raise RuntimeError(
            f"Full-vector solver returned only {len(te_like)} TE-like modes; "
            f"{count} were required. TE fractions: {[round(x[0], 4) for x in scored]}"
        )
    te_like.sort(key=lambda item: item[1], reverse=True)
    return [item[2] for item in te_like[:count]]


def solve_modes(
    basis0: Any,
    core_labels: list[str],
    wavelength_nm: float,
    n_core: float,
    n_oxide: float,
    mode_count: int,
    radius_um: float | None = None,
) -> list[Any]:
    epsilon = optical_epsilon(basis0, core_labels, n_core, n_oxide)
    kwargs: dict[str, Any] = {}
    if radius_um is not None:
        kwargs["radius"] = float(radius_um)
    return compute_modes(
        basis0,
        epsilon,
        wavelength=float(wavelength_nm) / 1000.0,
        mu_r=1,
        num_modes=mode_count,
        order=2,
        solver="scipy",
        **kwargs,
    )


def run_full_vector_optics(materials: dict[str, Any]) -> dict[str, Any]:
    optical = materials["optical"]
    n_core = optical["sin_refractive_index"]
    n_oxide = optical["sio2_refractive_index"]

    single_mesh, single_basis, single_cores = make_optical_mesh([0.0])
    single_spectra: list[dict[str, float]] = []
    selected_modes: dict[float, Any] = {}
    for wavelength in (1545.0, 1550.0, 1555.0):
        n_si = pdk_index(n_core, wavelength)
        n_ox = pdk_index(n_oxide, wavelength)
        raw_modes = compute_modes(
            single_basis,
            optical_epsilon(single_basis, single_cores, n_si, n_ox),
            wavelength=wavelength / 1000.0,
            mu_r=1,
            num_modes=6,
            order=2,
            solver="scipy",
        )
        fundamental = choose_te_modes(raw_modes, 1)[0]
        selected_modes[wavelength] = fundamental
        single_spectra.append(
            {
                "wavelength_nm": wavelength,
                "effective_index": float(np.real(fundamental.n_eff)),
                "te_fraction": float(np.real(fundamental.te_fraction)),
                "imaginary_index": float(np.imag(fundamental.n_eff)),
            }
        )

    neff = [item["effective_index"] for item in single_spectra]
    ng = neff[1] - 1550.0 * (neff[2] - neff[0]) / 10.0
    bent_raw = compute_modes(
        single_basis,
        optical_epsilon(
            single_basis,
            single_cores,
            pdk_index(n_core, 1550.0),
            pdk_index(n_oxide, 1550.0),
        ),
        wavelength=1.55,
        mu_r=1,
        num_modes=6,
        order=2,
        solver="scipy",
        radius=80.0,
        n_guess=neff[1],
    )
    bent_te = choose_te_modes(bent_raw, 1)[0]

    separation_um = 1.2 + 0.5
    pair_mesh, pair_basis, pair_cores = make_optical_mesh(
        [-separation_um / 2.0, separation_um / 2.0]
    )
    pair_raw = solve_modes(
        pair_basis,
        pair_cores,
        1550.0,
        pdk_index(n_core, 1550.0),
        pdk_index(n_oxide, 1550.0),
        mode_count=8,
    )
    pair_te = choose_te_modes(pair_raw, 2)
    pair_neff = sorted(
        [float(np.real(mode.n_eff)) for mode in pair_te],
        reverse=True,
    )
    delta_neff = pair_neff[0] - pair_neff[1]
    lambda_m = 1550.0e-9
    beta_split_per_m = 2.0 * np.pi * delta_neff / lambda_m
    kappa_spatial_per_m = beta_split_per_m / 2.0
    l_3db_um = np.pi / (4.0 * kappa_spatial_per_m) * 1e6
    ring_radius_m = 80.0e-6
    ring_fsr_hz = C0 / (ng * 2.0 * np.pi * ring_radius_m)

    return {
        "status": "FEMWELL_FULL_VECTOR_2D_STRAIGHT_AND_SINGLE_BEND_MODE_SCREEN",
        "fabrication_ready": False,
        "solver": {
            "name": "FEMwell full-vector Maxwell waveguide solver",
            "repository": FEMWELL_REPOSITORY,
            "commit": FEMWELL_COMMIT,
            "license": "GPL-3.0",
            "formulation": "2-D vector finite-element eigenmode solution with Nedelec edge elements",
            "mesh_coordinate_units": "um after 1e6 Gmsh mesh scaling from SI geometry",
            "core_refinement_nm": 40.0,
            "numerical_oxide_buffers": {
                "top_um": 3.0,
                "below_3um_BOX_um": 5.0,
            },
        },
        "cross_section": {
            "core_width_um": 1.2,
            "core_height_um": 0.3,
            "top_oxide_um": 2.0,
            "box_um": 3.0,
            "ring_radius_um": 80.0,
            "pair_edge_gap_um": 0.5,
            "pair_center_separation_um": separation_um,
        },
        "single_guide": {
            "spectral_modes": single_spectra,
            "effective_index_1550": neff[1],
            "group_index_1550": float(ng),
            "ring_fsr_ghz": float(ring_fsr_hz / 1e9),
            "radius_aware_bent_guide_neff_1550": float(np.real(bent_te.n_eff)),
            "radius_aware_bent_guide_te_fraction": float(np.real(bent_te.te_fraction)),
            "bent_minus_straight_delta_neff": float(np.real(bent_te.n_eff) - neff[1]),
        },
        "straight_parallel_pair": {
            "te_like_supermode_indices": pair_neff,
            "delta_neff_even_odd": float(delta_neff),
            "spatial_coupling_coefficient_per_m": float(kappa_spatial_per_m),
            "approx_3db_transfer_length_um": float(l_3db_um),
            "scope": (
                "Full-vector straight parallel guide pair only. This is not the temporal "
                "coupling coefficient for two curved rings; finite curved interaction length, "
                "phase matching and the bus-ring geometry are not represented."
            ),
        },
    }


def make_thermal_mesh() -> tuple[Any, Any]:
    """Build waveguide/heater/oxide/BOX/Si substrate thermal cross-section."""
    x0 = 10.0e-6
    y_bottom = -20.0e-6
    heater_bottom = 2.3e-6
    heater_top = 2.52e-6
    shapes: OrderedDict[str, Any] = OrderedDict()
    shapes["bottom"] = LineString([(-x0, y_bottom), (x0, y_bottom)])
    shapes["core"] = box(-0.6e-6, 0.0, 0.6e-6, 0.3e-6)
    # Local heater cross-section is 3 um inward from the optical ring centreline.
    shapes["heater"] = box(-4.0e-6, heater_bottom, -2.0e-6, heater_top)
    shapes["oxide_top"] = box(-x0, 0.0, x0, heater_bottom)
    shapes["oxide_box"] = box(-x0, -3.0e-6, x0, 0.0)
    shapes["silicon_substrate"] = box(-x0, y_bottom, x0, -3.0e-6)

    resolutions = {
        "core": {"resolution": 0.04e-6, "distance": 1.0e-6},
        "heater": {"resolution": 0.04e-6, "distance": 1.0e-6},
        "oxide_top": {"resolution": 0.25e-6, "distance": 1.0e-6},
        "oxide_box": {"resolution": 0.5e-6, "distance": 1.0e-6},
    }
    mesh_io = mesh_from_OrderedDict(
        shapes,
        resolutions,
        default_resolution_min=0.025e-6,
        default_resolution_max=0.8e-6,
        mesh_scaling_factor=1e6,
    )
    mesh = from_meshio(mesh_io)
    basis0 = Basis(mesh, ElementTriP0(), intorder=4)
    return mesh, basis0


def subdomain_mean(basis0: Any, field_p0: np.ndarray, name: str) -> float:
    dofs = basis0.get_dofs(elements=name).all()
    if len(dofs) == 0:
        raise RuntimeError(f"Thermal mesh has no cells in subdomain {name}.")
    return float(np.mean(field_p0[dofs]))


def run_thermal_case(
    basis0: Any,
    heater: dict[str, Any],
    oxide_k: float,
    sin_k: float,
    silicon_k: float,
    tin_k: float,
    rho_ohm_m: float,
    power_per_length_w_m: float = 1.0,
) -> dict[str, Any]:
    kappa = basis0.zeros()
    for domain, value in {
        "core": sin_k,
        "oxide_top": oxide_k,
        "oxide_box": oxide_k,
        "silicon_substrate": silicon_k,
        "heater": tin_k,
    }.items():
        # FEMwell mesh coordinates are in um. The weak-form scaling for
        # k[W/m/K] cancels between derivative and area conversions.
        kappa[basis0.get_dofs(elements=domain)] = float(value)

    geometry = heater["geometry"]
    width_m = float(geometry["heater_width_um"]) * 1e-6
    thickness_m = float(geometry["heater_thickness_um"]) * 1e-6
    area_m2 = width_m * thickness_m
    sigma_s_m = 1.0 / float(rho_ohm_m)
    # Uniform Joule source chosen to represent exactly P' W/m along the heater.
    current_density_a_m2 = np.sqrt(power_per_length_w_m / (float(rho_ohm_m) * area_m2))
    # Source term in FEMwell's um-coordinate weak form is scaled by 1e-12;
    # equivalent to multiplying the SI current density by 1e-6.
    current_density_code = current_density_a_m2 * 1e-6
    basis, temperature = solve_thermal(
        basis0,
        kappa,
        specific_conductivity={"heater": sigma_s_m},
        current_densities={"heater": current_density_code},
        fixed_boundaries={"bottom": 0.0},
        order=1,
    )
    temperature_p0 = basis0.project(basis.interpolate(temperature))
    core_temperature = subdomain_mean(basis0, temperature_p0, "core")
    heater_temperature = subdomain_mean(basis0, temperature_p0, "heater")
    oxide_top_temperature = subdomain_mean(basis0, temperature_p0, "oxide_top")
    oxide_box_temperature = subdomain_mean(basis0, temperature_p0, "oxide_box")
    ring_length_m = (
        float(geometry["heater_centerline_radius_um"]) * 1e-6
        * np.deg2rad(float(geometry["heater_arc_sweep_deg"]))
        + 2.0 * float(geometry["radial_lead_length_um"]) * 1e-6
    )
    total_power_w = power_per_length_w_m * ring_length_m
    return {
        "power_per_length_w_m": float(power_per_length_w_m),
        "heater_current_a_scenario": float(current_density_a_m2 * area_m2),
        "heater_current_density_a_m2": float(current_density_a_m2),
        "core_average_temperature_rise_k": core_temperature,
        "heater_average_temperature_rise_k": heater_temperature,
        "top_oxide_average_temperature_rise_k": oxide_top_temperature,
        "box_oxide_average_temperature_rise_k": oxide_box_temperature,
        "thermal_impedance_core_k_m_per_w": float(core_temperature / power_per_length_w_m),
        "estimated_total_heater_power_w_for_ring": float(total_power_w),
        "implied_cross_section_ring_thermal_resistance_k_per_w": float(
            core_temperature / total_power_w
        ),
        "material_scenarios_w_mk": {
            "oxide": float(oxide_k),
            "sin": float(sin_k),
            "silicon": float(silicon_k),
            "tin": float(tin_k),
        },
        "electrical": {
            "tin_resistivity_ohm_m_assumed": float(rho_ohm_m),
            "tin_conductivity_s_m_assumed": float(sigma_s_m),
            "contacts_excluded": True,
        },
    }


def run_full_vector_thermal(
    materials: dict[str, Any],
    heater: dict[str, Any],
    optical_report: dict[str, Any],
    single_basis: Any,
    single_cores: list[str],
    thermal_basis: Any,
) -> dict[str, Any]:
    thermal_cfg = materials["thermal"]
    nominal = run_thermal_case(
        thermal_basis,
        heater,
        oxide_k=float(thermal_cfg["oxide_k_w_mk_nominal"]),
        sin_k=float(thermal_cfg["sin_k_w_mk_nominal"]),
        silicon_k=float(thermal_cfg["silicon_k_w_mk_nominal"]),
        tin_k=float(thermal_cfg.get("tin_k_w_mk_nominal", 28.0)),
        rho_ohm_m=float(heater["electrical"]["tin_resistivity_ohm_m"]),
        power_per_length_w_m=1.0,
    )

    sensitivity: list[dict[str, Any]] = []
    corners = [
        (
            float(thermal_cfg["oxide_k_w_mk_range"][0]),
            float(thermal_cfg["sin_k_w_mk_range"][0]),
            float(thermal_cfg["silicon_k_w_mk_range"][0]),
            float(thermal_cfg.get("tin_k_w_mk_range", [10.0, 30.0])[0]),
            "low_conductivity_corner",
        ),
        (
            float(thermal_cfg["oxide_k_w_mk_range"][1]),
            float(thermal_cfg["sin_k_w_mk_range"][1]),
            float(thermal_cfg["silicon_k_w_mk_range"][1]),
            float(thermal_cfg.get("tin_k_w_mk_range", [10.0, 30.0])[1]),
            "high_conductivity_corner",
        ),
    ]
    for oxide_k, sin_k, silicon_k, tin_k, label in corners:
        item = run_thermal_case(
            thermal_basis,
            heater,
            oxide_k=oxide_k,
            sin_k=sin_k,
            silicon_k=silicon_k,
            tin_k=tin_k,
            rho_ohm_m=float(heater["electrical"]["tin_resistivity_ohm_m"]),
            power_per_length_w_m=1.0,
        )
        sensitivity.append({"label": label, **item})

    thermo = materials["optical"]["thermo_optic"]
    hot_oxide = {
        "oxide_top": nominal["top_oxide_average_temperature_rise_k"],
        "oxide_top_buffer": nominal["top_oxide_average_temperature_rise_k"],
        "oxide_box": nominal["box_oxide_average_temperature_rise_k"],
        "oxide_bottom_buffer": nominal["box_oxide_average_temperature_rise_k"],
    }
    hot_epsilon = optical_epsilon(
        single_basis,
        single_cores,
        pdk_index(
            materials["optical"]["sin_refractive_index"], 1550.0
        ),
        pdk_index(
            materials["optical"]["sio2_refractive_index"], 1550.0
        ),
        oxide_temperatures_k=hot_oxide,
        core_temperature_k=nominal["core_average_temperature_rise_k"],
        thermo=thermo,
    )
    hot_modes = compute_modes(
        single_basis,
        hot_epsilon,
        wavelength=1.55,
        mu_r=1,
        num_modes=6,
        order=2,
        solver="scipy",
    )
    hot_mode = choose_te_modes(hot_modes, 1)[0]
    cold_neff = float(optical_report["single_guide"]["effective_index_1550"])
    hot_neff = float(np.real(hot_mode.n_eff))
    delta_neff = hot_neff - cold_neff
    group_index = float(optical_report["single_guide"]["group_index_1550"])
    wavelength_shift_pm = 1550.0 * delta_neff / group_index * 1000.0

    return {
        "status": "FEMWELL_2D_THERMAL_CROSS_SECTION_AND_FULL_VECTOR_THERMO_OPTIC_PERTURBATION",
        "fabrication_ready": False,
        "thermal_geometry": {
            "heater_width_um": float(heater["geometry"]["heater_width_um"]),
            "heater_thickness_um": float(heater["geometry"]["heater_thickness_um"]),
            "heater_radial_offset_inside_ring_um": 3.0,
            "top_cladding_um": 2.0,
            "box_um": 3.0,
            "substrate_depth_um": 17.0,
            "boundary_conditions": "bottom of finite Si substrate fixed at 0 K rise; sides/top insulated",
            "source": "uniform Joule heating in TiN cross-section, normalized to 1 W/m heater length",
            "omitted": [
                "full 3-D curved ring arc and the other seven heaters",
                "radial leads, contact pads and contact-resistance heating",
                "thermal boundary resistance and wafer/package mounting",
                "transient heating/cooling",
            ],
        },
        "nominal": nominal,
        "conductivity_corner_sensitivity": sensitivity,
        "full_vector_thermo_optic_perturbation": {
            "cold_neff": cold_neff,
            "hot_neff_piecewise_average_temperature": hot_neff,
            "delta_neff": float(delta_neff),
            "resonance_wavelength_shift_pm_per_unit_w_m_scenario": float(
                wavelength_shift_pm
            ),
            "used_temperature_field_averages": {
                "core_k": nominal["core_average_temperature_rise_k"],
                "top_oxide_k": nominal["top_oxide_average_temperature_rise_k"],
                "box_oxide_k": nominal["box_oxide_average_temperature_rise_k"],
            },
            "thermo_optic_coefficients_are_literature_scenarios": True,
            "note": (
                "Piecewise material-average thermal field is applied to a full-vector "
                "straight-guide eigenmode. This is an infinite-length cross-section model, "
                "not full ring thermal/optical feedback or metal-inclusive loss."
            ),
        },
    }


def main() -> int:
    materials = yaml.safe_load(MATERIALS_PATH.read_text(encoding="utf-8"))
    heater = yaml.safe_load(HEATER_PATH.read_text(encoding="utf-8"))
    optical_report = run_full_vector_optics(materials)

    # Rebuild the single-guide basis for the thermo-optic perturbation.
    single_mesh, single_basis, single_cores = make_optical_mesh([0.0])
    thermal_mesh, thermal_mesh_basis = make_thermal_mesh()
    thermal_report = run_full_vector_thermal(
        materials, heater, optical_report, single_basis, single_cores, thermal_mesh_basis
    )

    report = {
        "status": "FEMWELL_CROSS_SECTION_VALIDATION_SCREEN_NOT_FABRICATION_QUALIFICATION",
        "fabrication_ready": False,
        "optical": optical_report,
        "electrothermal": thermal_report,
        "qualification_blockers": [
            "Full-vector model is 2-D straight pair and single bent guide; curved-ring and bus-ring coupling still need 3-D FDTD or a validated coupled-bend solver.",
            "TiN/Al optical complex refractive indices and metal-induced absorption are not supplied by the public PDK.",
            "Thermal FEM is a 2-D infinite-length cross-section; full 3-D array crosstalk needs actual package boundaries and 3-D FEM or measurement.",
            "TiN resistivity, contact resistance, current-density limit and reliability remain foundry-specific.",
            "No heater coupon measurements, foundry review or full foundry DRC have been performed.",
        ],
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
