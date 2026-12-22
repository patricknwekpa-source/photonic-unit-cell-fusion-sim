#!/usr/bin/env python3
"""Reduced 2-D layered line-source thermal screen for the SiN300 ring array.

The model uses a Fourier-domain surface-heat-source solution for the stack
(TOX / SiN / BOX / finite Si sink). It evaluates the two local heater crossings
near each ring's horizontal extrema. This is a screening approximation, not
a full 3-D FEM model or foundry/measurement validation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
MATERIALS = ROOT / "config" / "sin300_material_properties.yaml"
HEATER_CONFIG = ROOT / "config" / "sin300_heater_model.yaml"
OPTICAL_RESULT = ROOT / "results" / "sin300_scalar_mode_screen.json"
OUTPUT = ROOT / "results" / "sin300_thermal_line_source_screen.json"


def line_source_power_per_length(
    total_power_w: float, path_length_m: float, source_count: int = 2
) -> float:
    """Split total heater power evenly across the local line-source sections."""
    if total_power_w < 0 or path_length_m <= 0 or source_count < 1:
        raise ValueError("Power must be non-negative and path/source count positive.")
    return total_power_w / (source_count * path_length_m)


def layer_input_impedance(
    spatial_frequency_rad_m: np.ndarray,
    load_impedance_m2k_w: np.ndarray,
    conductivity_w_mk: float,
    thickness_um: float,
) -> np.ndarray:
    """Transform thermal impedance from the bottom to the top of one layer."""
    q = np.abs(spatial_frequency_rad_m)
    d_m = thickness_um * 1e-6
    tanh_qd = np.tanh(q * d_m)
    result = np.empty_like(q)
    nonzero = q > 1e-12
    result[nonzero] = (
        load_impedance_m2k_w[nonzero]
        + tanh_qd[nonzero] / (conductivity_w_mk * q[nonzero])
    ) / (
        1.0
        + conductivity_w_mk
        * q[nonzero]
        * tanh_qd[nonzero]
        * load_impedance_m2k_w[nonzero]
    )
    result[~nonzero] = (
        load_impedance_m2k_w[~nonzero] + d_m / conductivity_w_mk
    )
    return result


def build_thermal_impedance_matrix(
    config: dict[str, Any],
    heater_config: dict[str, Any],
    samples: int | None = None,
    domain_width_um: float | None = None,
) -> np.ndarray:
    thermal = config["thermal"]
    geometry = heater_config["geometry"]
    N = int(samples or thermal["model_grid_samples"])
    width_um = float(domain_width_um or thermal["model_domain_width_um"])
    if N < 1024 or N % 2 or width_um <= 0:
        raise ValueError("Thermal FFT grid must be even, >=1024 samples, and positive width.")

    dx_m = width_um * 1e-6 / N
    x_um = (np.arange(N) - N // 2) * width_um / N
    freq = 2.0 * np.pi * np.fft.fftfreq(N, d=dx_m)
    q = np.abs(freq)

    k_ox = float(thermal["oxide_k_w_mk_nominal"])
    k_sin = float(thermal["sin_k_w_mk_nominal"])
    k_box = k_ox
    k_si = float(thermal["silicon_k_w_mk_nominal"])
    sink_depth = float(thermal["substrate_sink_depth_um"]) * 1e-6

    # A finite silicon sink depth terminates at a fixed-temperature boundary.
    z_load = np.empty_like(q)
    nonzero = q > 1e-12
    z_load[nonzero] = np.tanh(q[nonzero] * sink_depth) / (k_si * q[nonzero])
    z_load[~nonzero] = sink_depth / k_si

    # Propagate the input impedance upwards from Si -> BOX -> SiN -> top oxide.
    z_load = layer_input_impedance(q, z_load, k_box, float(thermal["box_thickness_um"]))
    z_load = layer_input_impedance(q, z_load, k_sin, float(thermal["sin_thickness_um"]))
    z_top = layer_input_impedance(q, z_load, k_ox, float(thermal["top_oxide_thickness_um"]))

    tox_m = float(thermal["top_oxide_thickness_um"]) * 1e-6
    u = q * tox_m
    cosh_u = np.cosh(u)
    sinh_factor = np.empty_like(q)
    sinh_factor[nonzero] = np.sinh(u[nonzero]) / (k_ox * q[nonzero])
    sinh_factor[~nonzero] = tox_m / k_ox
    # Transfer from top surface heat flux to temperature at the SiN core plane.
    surface_to_core = cosh_u * z_top - sinh_factor

    ring_count = int(geometry["ring_count"])
    centres = (np.arange(ring_count) - (ring_count - 1) / 2.0) * float(
        heater_config["geometry"].get("ring_pitch_um", 161.7)
    )
    if "ring_pitch_um" not in heater_config["geometry"]:
        # This pitch is the active layout's configured centre-to-centre pitch.
        centres = (np.arange(ring_count) - (ring_count - 1) / 2.0) * 161.7

    radius = float(geometry["heater_centerline_radius_um"])
    waveguide_radius = float(config["optical"]["cross_section"]["ring_radius_um"])
    width = float(geometry["heater_width_um"])
    total_path_um = (
        radius * np.deg2rad(float(geometry["heater_arc_sweep_deg"]))
        + 2.0 * float(geometry["radial_lead_length_um"])
    )
    source_sigma_m = (float(thermal["source_spread_width_um"]) / np.sqrt(12.0)) * 1e-6
    period_m = width_um * 1e-6

    def add_line_source(flux: np.ndarray, centre_um: float, qprime_w_per_m: float) -> None:
        distance_m = (
            (x_um - centre_um + width_um / 2.0) % width_um - width_um / 2.0
        ) * 1e-6
        source = np.exp(-0.5 * (distance_m / source_sigma_m) ** 2)
        norm = source.sum() * dx_m
        if norm <= 0:
            raise RuntimeError("Thermal Gaussian source normalization failed.")
        flux += qprime_w_per_m * source / norm

    response_at_core: list[np.ndarray] = []
    for driven_ring in range(ring_count):
        surface_flux = np.zeros(N, dtype=float)
        qprime = line_source_power_per_length(
            1.0, total_path_um * 1e-6, source_count=2
        )  # Each of two tangent sections receives half of the 1 W scenario.
        add_line_source(surface_flux, centres[driven_ring] - radius, qprime)
        add_line_source(surface_flux, centres[driven_ring] + radius, qprime)
        temp_core = np.fft.ifft(
            np.fft.fft(surface_flux) * surface_to_core
        ).real
        response_at_core.append(temp_core)

    matrix = np.zeros((ring_count, ring_count), dtype=float)
    for target in range(ring_count):
        left = centres[target] - waveguide_radius
        right = centres[target] + waveguide_radius
        for driven in range(ring_count):
            temp = response_at_core[driven]
            matrix[target, driven] = 0.5 * (
                np.interp(left, x_um, temp) + np.interp(right, x_um, temp)
            )
    if matrix.shape != (8, 8) or not np.all(np.isfinite(matrix)) or np.any(matrix <= 0):
        raise RuntimeError("Thermal impedance matrix did not produce a finite positive 8x8 matrix.")
    return matrix


def electrical_scenarios(
    heater_config: dict[str, Any],
) -> list[dict[str, Any]]:
    geometry = heater_config["geometry"]
    electrical = heater_config["electrical"]
    radius = float(geometry["heater_centerline_radius_um"])
    sweep = float(geometry["heater_arc_sweep_deg"])
    leads = float(geometry["radial_lead_length_um"])
    width = float(geometry["heater_width_um"])
    thickness = float(geometry["heater_thickness_um"])
    length_um = radius * np.deg2rad(sweep) + 2.0 * leads
    area_m2 = width * 1e-6 * thickness * 1e-6
    voltages = [float(v) for v in electrical["drive_voltage_sweep_v"]]
    result: list[dict[str, Any]] = []
    labels = electrical.get("tin_resistivity_scenario_labels", [])
    for index, rho in enumerate(electrical["tin_resistivity_scenarios_ohm_m"]):
        rho = float(rho)
        resistance = rho * length_um * 1e-6 / area_m2
        sweep_result = []
        for voltage in voltages:
            current = voltage / resistance
            power = voltage * current
            sweep_result.append(
                {
                    "voltage_v_scenario_only": voltage,
                    "current_ma_estimate": current * 1e3,
                    "power_mw_estimate": power * 1e3,
                    "current_density_a_m2_estimate": current / area_m2,
                }
            )
        result.append(
            {
                "label": labels[index] if index < len(labels) else f"rho={rho:g} ohm-m",
                "tin_resistivity_ohm_m_assumed": rho,
                "heater_length_um": length_um,
                "resistance_ohm_excluding_contacts": resistance,
                "thickness_variation_resistance_ohm_210_to_230nm": {
                    "at_210nm": rho * length_um * 1e-6 / (width * 1e-6 * 210e-9),
                    "at_230nm": rho * length_um * 1e-6 / (width * 1e-6 * 230e-9),
                },
                "drive_sweep": sweep_result,
                "limits": "No safe voltage/current-density limit is available from the PDK; values are screening scenarios only.",
            }
        )
    return result


def run_screen(
    material_config: dict[str, Any],
    heater_config: dict[str, Any],
    optical_result: dict[str, Any],
) -> dict[str, Any]:
    thermal = material_config["thermal"]
    optical = optical_result["single_guide"]
    Rtheta = build_thermal_impedance_matrix(material_config, heater_config)
    scenarios = electrical_scenarios(heater_config)
    nominal_rho = float(heater_config["electrical"]["tin_resistivity_ohm_m"])
    geometry = heater_config["geometry"]
    length_um = (
        float(geometry["heater_centerline_radius_um"])
        * np.deg2rad(float(geometry["heater_arc_sweep_deg"]))
        + 2.0 * float(geometry["radial_lead_length_um"])
    )
    area_m2 = float(geometry["heater_width_um"]) * 1e-6 * float(
        geometry["heater_thickness_um"]
    ) * 1e-6
    nominal_resistance = nominal_rho * length_um * 1e-6 / area_m2
    nominal_voltage = 3.0  # Explicit model scenario only, not an operating recommendation.
    nominal_power_w = nominal_voltage**2 / nominal_resistance
    all_on_delta_t = Rtheta @ np.full(8, nominal_power_w)
    row_sums = Rtheta.sum(axis=1)
    crosstalk_fraction = (row_sums - np.diag(Rtheta)) / row_sums

    phase_per_k = (
        2.0 * np.pi
        * (float(optical["ring_resonance_wavelength_sensitivity_pm_per_k"]) * 1e-3)
        / float(optical["ring_fsr_nm"])
    )
    p_pi_single_ring_mw = (
        np.pi / (phase_per_k * np.diag(Rtheta)) * 1e3
    )

    corners: list[dict[str, float]] = []
    for k_ox in thermal["oxide_k_w_mk_range"]:
        for k_sin in thermal["sin_k_w_mk_range"]:
            for k_si in thermal["silicon_k_w_mk_range"]:
                varied = dict(material_config)
                varied["thermal"] = dict(thermal)
                varied["thermal"]["oxide_k_w_mk_nominal"] = float(k_ox)
                varied["thermal"]["sin_k_w_mk_nominal"] = float(k_sin)
                varied["thermal"]["silicon_k_w_mk_nominal"] = float(k_si)
                rmat = build_thermal_impedance_matrix(varied, heater_config)
                corners.append(
                    {
                        "oxide_k_w_mk": float(k_ox),
                        "sin_k_w_mk": float(k_sin),
                        "silicon_k_w_mk": float(k_si),
                        "self_Rtheta_min_k_w": float(np.diag(rmat).min()),
                        "self_Rtheta_max_k_w": float(np.diag(rmat).max()),
                        "all_on_row_sum_min_k_w": float(rmat.sum(axis=1).min()),
                        "all_on_row_sum_max_k_w": float(rmat.sum(axis=1).max()),
                    }
                )

    return {
        "status": "REDUCED_2D_LAYERED_LINE_SOURCE_SCREEN_NOT_3D_FEM_OR_MEASURED_VALIDATION",
        "fabrication_ready": False,
        "heater_geometry": {
            "ring_count": 8,
            "radius_um": float(geometry["heater_centerline_radius_um"]),
            "arc_sweep_deg": float(geometry["heater_arc_sweep_deg"]),
            "path_length_um_including_leads": length_um,
            "width_um": float(geometry["heater_width_um"]),
            "tin_thickness_um": float(geometry["heater_thickness_um"]),
        },
        "electrical_resistivity_scenarios": scenarios,
        "thermal_model": {
            "description": (
                "2-D Fourier-domain layered cross-section with two local tangent-line "
                "sources per ring. Each source receives half the normalized 1 W heater "
                "scenario so the pair is energy-normalized in the model."
            ),
            "line_source_count_per_heater": 2,
            "source_power_fraction_sum": 1.0,
            "stack_top_to_bottom": [
                {"material": "SiO2 top cladding", "thickness_um": float(thermal["top_oxide_thickness_um"])},
                {"material": "SiN", "thickness_um": float(thermal["sin_thickness_um"])},
                {"material": "SiO2 BOX", "thickness_um": float(thermal["box_thickness_um"])},
                {"material": "Si substrate assumed", "sink_depth_um": float(thermal["substrate_sink_depth_um"])},
            ],
            "thermal_resistance_matrix_k_w": Rtheta.tolist(),
            "self_Rtheta_min_k_w": float(np.diag(Rtheta).min()),
            "self_Rtheta_max_k_w": float(np.diag(Rtheta).max()),
            "row_sum_min_k_w": float(row_sums.min()),
            "row_sum_max_k_w": float(row_sums.max()),
            "crosstalk_fraction_by_ring": [float(v) for v in crosstalk_fraction],
            "mean_crosstalk_fraction": float(crosstalk_fraction.mean()),
            "nominal_all_eight_3v_scenario": {
                "assumed_tin_resistivity_ohm_m": nominal_rho,
                "power_per_heater_mw": nominal_power_w * 1e3,
                "mean_ring_temperature_rise_k": float(all_on_delta_t.mean()),
                "minimum_ring_temperature_rise_k": float(all_on_delta_t.min()),
                "maximum_ring_temperature_rise_k": float(all_on_delta_t.max()),
                "mean_resonance_shift_pm_scenario": float(
                    all_on_delta_t.mean()
                    * float(optical["ring_resonance_wavelength_sensitivity_pm_per_k"])
                ),
                "not_an_operating_recommendation": True,
            },
            "single_heater_pi_phase_power_mw_scenario": [
                float(v) for v in p_pi_single_ring_mw
            ],
            "conductivity_corner_sensitivity": corners,
        },
        "optical_temperature_sensitivity": {
            "source_result": "results/sin300_scalar_mode_screen.json",
            "dn_eff_dT_assumption": float(optical["effective_thermo_optic_dn_eff_dT_per_k"]),
            "resonance_shift_pm_k": float(optical["ring_resonance_wavelength_sensitivity_pm_per_k"]),
            "fsr_nm": float(optical["ring_fsr_nm"]),
        },
        "provenance": {
            "electrical": heater_config["electrical"]["tin_resistivity_provenance"],
            "thermal": thermal["thermal_conductivity_sources"],
            "omitted": thermal["omitted_effects"],
        },
        "qualification_boundary": [
            "This is not 3-D FEM and not a foundry-qualified or measured thermal-impedance matrix.",
            "Heater-lead and Al-pad heat conduction are omitted.",
            "Thermal boundary resistance and actual wafer/package mounting are unknown.",
            "TiN resistivity and contact resistance are not specified by CORNERSTONE in the public PDK.",
            "No safe voltage, current-density, temperature, lifetime, or electromigration limit is declared.",
        ],
    }


def main() -> int:
    material_config = yaml.safe_load(MATERIALS.read_text(encoding="utf-8"))
    heater_config = yaml.safe_load(HEATER_CONFIG.read_text(encoding="utf-8"))
    optical_result = json.loads(OPTICAL_RESULT.read_text(encoding="utf-8"))
    result = run_screen(material_config, heater_config, optical_result)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
