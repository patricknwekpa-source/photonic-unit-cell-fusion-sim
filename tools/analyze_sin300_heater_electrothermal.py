#!/usr/bin/env python3
"""Estimate ring-heater electrical loading and accept calibrated thermal data.

The default report intentionally computes electrical values using a clearly
marked TiN resistivity assumption. Temperature rise and thermal crosstalk are
left uncomputed until a foundry-validated or FEM-extracted 8x8 Rtheta matrix is
provided. This prevents invented thermal constants from being mistaken for
device predictions.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "sin300_heater_model.yaml"
OUTPUT = ROOT / "results" / "sin300_heater_electrothermal_screen.json"


def heater_length_um(radius_um: float, sweep_deg: float, lead_um: float) -> float:
    if radius_um <= 0 or not 0 < sweep_deg <= 360 or lead_um < 0:
        raise ValueError("Invalid heater geometry.")
    return radius_um * np.deg2rad(sweep_deg) + 2.0 * lead_um


def estimate_electrical(
    radius_um: float,
    sweep_deg: float,
    lead_um: float,
    width_um: float,
    thickness_um: float,
    resistivity_ohm_m: float,
    voltages_v: list[float],
) -> dict[str, Any]:
    if min(width_um, thickness_um, resistivity_ohm_m) <= 0:
        raise ValueError("Heater width, thickness and resistivity must be positive.")
    length_um = heater_length_um(radius_um, sweep_deg, lead_um)
    resistance_ohm = resistivity_ohm_m * (length_um * 1e-6) / (
        (width_um * 1e-6) * (thickness_um * 1e-6)
    )
    sweep = []
    for voltage in voltages_v:
        if voltage < 0:
            raise ValueError("Drive voltages must be non-negative.")
        current_a = voltage / resistance_ohm
        power_w = voltage * current_a
        sweep.append({
            "voltage_v": float(voltage),
            "current_ma": float(current_a * 1e3),
            "power_mw": float(power_w * 1e3),
        })
    return {
        "heater_length_um": float(length_um),
        "resistance_ohm_excluding_contacts": float(resistance_ohm),
        "sheet_resistance_ohm_sq_assumed": float(resistivity_ohm_m / (thickness_um * 1e-6)),
        "voltage_sweep": sweep,
        "model_scope": "DC electrical estimate; no contact resistance, current-density limit or ageing model.",
    }


def estimate_temperature_rise(
    powers_w: list[float],
    thermal_resistance_matrix_k_per_w: list[list[float]],
) -> dict[str, Any]:
    matrix = np.asarray(thermal_resistance_matrix_k_per_w, dtype=float)
    power = np.asarray(powers_w, dtype=float)
    if matrix.shape != (8, 8) or power.shape != (8,):
        raise ValueError("Thermal model requires an 8x8 Rtheta matrix and 8 heater powers.")
    if not np.all(np.isfinite(matrix)) or not np.all(np.isfinite(power)):
        raise ValueError("Thermal inputs must be finite.")
    if np.any(np.diag(matrix) <= 0) or np.any(matrix < 0) or np.any(power < 0):
        raise ValueError("Thermal resistance and power entries must be non-negative with positive self terms.")
    delta_t = matrix @ power
    return {
        "temperature_rise_k": [float(value) for value in delta_t],
        "matrix_units": "K/W",
        "model": "linear steady-state thermal impedance: DeltaT_i = sum_j Rtheta_ij * P_j",
        "crosstalk_included": True,
    }


def build_report(config: dict[str, Any]) -> dict[str, Any]:
    geometry = config["geometry"]
    electrical = config["electrical"]
    thermal = config["thermal"]
    estimate = estimate_electrical(
        radius_um=float(geometry["heater_centerline_radius_um"]),
        sweep_deg=float(geometry["heater_arc_sweep_deg"]),
        lead_um=float(geometry["radial_lead_length_um"]),
        width_um=float(geometry["heater_width_um"]),
        thickness_um=float(geometry["heater_thickness_um"]),
        resistivity_ohm_m=float(electrical["tin_resistivity_ohm_m"]),
        voltages_v=[float(v) for v in electrical["drive_voltage_sweep_v"]],
    )
    matrix = thermal.get("thermal_resistance_matrix_k_per_w")
    if matrix is None:
        thermal_report = {
            "status": "NOT_COMPUTED_MISSING_CALIBRATED_THERMAL_RESISTANCE_MATRIX",
            "temperature_rise_k": None,
            "thermal_crosstalk": None,
            "required_input": "8x8 Rtheta matrix from 3D thermal FEM or measured thermal step-response data.",
        }
    else:
        powers = [estimate["voltage_sweep"][0]["power_mw"] / 1e3] * 8
        thermal_report = {
            "status": "PARAMETERIZED_THERMAL_MATRIX_EVALUATED_NOT_FOUNDRY_SIGNED",
            **estimate_temperature_rise(powers, matrix),
        }
    return {
        "status": "ELECTRICAL_ESTIMATE_ONLY_THERMAL_CALIBRATION_MISSING" if matrix is None else "PARAMETERIZED_THERMAL_ESTIMATE",
        "fabrication_ready": False,
        "electrical": estimate,
        "resistivity_provenance": electrical["tin_resistivity_provenance"],
        "thermal": thermal_report,
        "phase_tuning": {
            "status": "NOT_COMPUTED",
            "reason": "Need validated dn_eff/dT, group index and heater-to-mode thermal impedance.",
        },
        "reference_only": config["reference"],
        "warnings": [
            "TiN resistivity is an external literature assumption, not a CORNERSTONE electrical specification.",
            "The estimate excludes pad/contact resistance and process variation.",
            "No drive voltage or power value is designated safe.",
            "The MPW #14 <175 mW/pi value applies to its standard MZI test structure, not this ring heater.",
        ],
    }


def main() -> int:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    report = build_report(config)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
