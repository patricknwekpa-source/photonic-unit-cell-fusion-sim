#!/usr/bin/env python3
"""Process eigenmode/FDTD supermode data for the SiN300 CROW.

This analysis maps a simulated even/odd supermode frequency split to a
nearest-neighbour coupling rate and computes the idealized coupled-mode
eigenfrequencies of the eight-ring chain. It never invents a coupling
coefficient from the 0.5 um layout gap.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "sin300_optical_calibration.yaml"
OUTPUT = ROOT / "results" / "sin300_crow_optical_calibration.json"
SPEED_OF_LIGHT_M_S = 299_792_458.0


def coupling_rate_from_supermodes(even_frequency_hz: float, odd_frequency_hz: float) -> float:
    if even_frequency_hz <= 0 or odd_frequency_hz <= 0:
        raise ValueError("Supermode frequencies must be positive.")
    return float(np.pi * abs(even_frequency_hz - odd_frequency_hz))


def crow_eigenfrequencies_rad_s(
    detunings_rad_s: list[float],
    coupling_rates_rad_s: list[float],
) -> list[float]:
    n = len(detunings_rad_s)
    if n < 2 or len(coupling_rates_rad_s) != n - 1:
        raise ValueError("An N-ring chain requires N detunings and N-1 coupling rates.")
    matrix = np.diag(np.asarray(detunings_rad_s, dtype=float))
    if not np.all(np.isfinite(matrix)):
        raise ValueError("Detunings must be finite.")
    for index, coupling in enumerate(coupling_rates_rad_s):
        if not np.isfinite(coupling) or coupling < 0:
            raise ValueError("Coupling rates must be finite and non-negative.")
        matrix[index, index + 1] = coupling
        matrix[index + 1, index] = coupling
    return [float(value) for value in np.linalg.eigvalsh(matrix)]


def ring_fsr_hz(radius_um: float, group_index: float) -> float:
    if radius_um <= 0 or group_index <= 0:
        raise ValueError("Ring radius and group index must be positive.")
    return SPEED_OF_LIGHT_M_S / (group_index * 2.0 * np.pi * radius_um * 1e-6)


def build_report(config: dict[str, Any]) -> dict[str, Any]:
    optical = config["architecture"]
    cal = config["calibration"]
    even = cal.get("ring_ring_even_supermode_frequency_hz")
    odd = cal.get("ring_ring_odd_supermode_frequency_hz")
    ng = cal.get("group_index")
    result: dict[str, Any] = {
        "status": "NOT_CALIBRATED_REQUIRES_EIGENMODE_OR_FDTD_DATA",
        "fabrication_ready": False,
        "architecture": optical,
        "missing_inputs": [],
        "interpretation": (
            "The geometry gap alone does not determine kappa. Supply paired even/odd "
            "supermode frequencies for the actual 300 nm SiN cross-section and exact gap."
        ),
    }
    if even is None or odd is None:
        result["missing_inputs"].append("ring_ring_even_supermode_frequency_hz and ring_ring_odd_supermode_frequency_hz")
    else:
        j = coupling_rate_from_supermodes(float(even), float(odd))
        result["ring_ring_coupling_rate_rad_s"] = j
        result["status"] = "PARTIALLY_CALIBRATED"
        result["eight_ring_identical_chain_eigenfrequencies_rad_s"] = crow_eigenfrequencies_rad_s(
            [0.0] * int(optical["ring_count"]),
            [j] * (int(optical["ring_count"]) - 1),
        )
    if ng is None:
        result["missing_inputs"].append("group_index")
    else:
        result["group_index"] = float(ng)
        result["ring_fsr_hz"] = ring_fsr_hz(
            float(optical["ring_radius_um"]), float(ng)
        )
    for key in ("effective_index", "dn_eff_dT_per_k", "bus_ring_external_coupling_rate_rad_s", "intrinsic_loss_rate_rad_s"):
        if cal.get(key) is None:
            result["missing_inputs"].append(key)
    if result["missing_inputs"]:
        result["status"] = "PARTIALLY_CALIBRATED" if "ring_ring_coupling_rate_rad_s" in result else "NOT_CALIBRATED_REQUIRES_EIGENMODE_OR_FDTD_DATA"
    return result


def main() -> int:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    report = build_report(config)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
