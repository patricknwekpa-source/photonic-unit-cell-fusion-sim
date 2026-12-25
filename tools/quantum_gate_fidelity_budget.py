#!/usr/bin/env python3
"""Build a transparent 99% CZ-gate fidelity budget from the project's scenarios.

This is a model-budget report, not a measured device-fidelity claim. The
physical acceptance gate is implemented separately by audit_cz_process_tomography.py.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "quantum_gate_fidelity_gate.yaml"
CZ_PARAMS = ROOT / "config" / "cz_test_params.yaml"
OUTPUT = ROOT / "results" / "quantum_gate_99_fidelity_budget.json"
C_M_S = 299_792_458.0
H_BAR_J_S = 1.054_571_817e-34


def type1_fusion_cz_proxy(visibility: float, extra_pair_mean_per_source: float) -> float:
    """Return the existing two-fusion conditional CZ proxy.

    This deliberately matches step4_type1_fusion_sim.py:
      F_CZ_proxy = (1/4 + 3/4 * V * exp(-2 mu))^2.
    It is a screening proxy, not a process-tomography result.
    """
    if not 0.0 <= visibility <= 1.0:
        raise ValueError("Visibility must be in [0, 1].")
    if not math.isfinite(extra_pair_mean_per_source) or extra_pair_mean_per_source < 0.0:
        raise ValueError("Extra-pair mean must be finite and non-negative.")
    useful = visibility * math.exp(-2.0 * extra_pair_mean_per_source)
    return (0.25 + 0.75 * useful) ** 2


def required_visibility(target_fidelity: float, extra_pair_mean_per_source: float) -> float:
    """Minimum V required by the Type-I proxy at fixed SPDC extra-pair mean."""
    if not 0.25 < target_fidelity <= 1.0:
        raise ValueError("Target must be in (0.25, 1].")
    if extra_pair_mean_per_source < 0.0:
        raise ValueError("Extra-pair mean must be non-negative.")
    useful_required = (math.sqrt(target_fidelity) - 0.25) / 0.75
    return useful_required * math.exp(2.0 * extra_pair_mean_per_source)


def xpm_cavity_phase_rad(params: dict[str, Any]) -> float:
    """Reproduce the project's single-photon cavity Kerr phase estimate."""
    wavelength = float(params["wavelength_m"])
    omega = 2.0 * math.pi * C_M_S / wavelength
    photon_energy = H_BAR_J_S * omega
    mode_volume = float(params["A_eff_m2"]) * 2.0 * math.pi * float(params["ring_radius_m"])
    delta_omega = (
        omega
        * float(params["n2_m2_per_W"])
        * C_M_S
        * photon_energy
        / (float(params["n0"]) * mode_volume)
    )
    photon_lifetime = float(params["Q_cavity"]) / omega
    return delta_omega * photon_lifetime


def theta_for_helstrom_error(alpha_abs: float, error_target: float) -> float:
    """Smallest phase separation yielding the requested coherent-state Helstrom error."""
    if alpha_abs <= 0.0:
        raise ValueError("Ancilla amplitude must be positive.")
    if not 0.0 < error_target < 0.5:
        raise ValueError("Readout error target must be between zero and one half.")
    term = -math.log(4.0 * error_target * (1.0 - error_target)) / (4.0 * alpha_abs**2)
    if term > 1.0:
        raise ValueError("Requested readout error is unattainable for this ancilla amplitude.")
    return 2.0 * math.asin(math.sqrt(term))


def analyze(config: dict[str, Any], cz_params: dict[str, Any]) -> dict[str, Any]:
    target = float(config["acceptance"]["average_gate_fidelity_target"])
    success_min = float(config["acceptance"]["heralded_success_probability_minimum"])
    baseline = config["type1_fusion_proxy"]["reference_scenario"]
    candidate = config["type1_fusion_proxy"]["illustrative_99_percent_scenario"]
    eta = float(baseline["per_photon_total_efficiency"])
    if not 0.0 < eta <= 1.0:
        raise ValueError("Per-photon total efficiency must be in (0, 1].")

    def fusion_scenario(scenario: dict[str, Any], label: str) -> dict[str, Any]:
        visibility = float(scenario["visibility"])
        mu = float(scenario["extra_pair_mean_per_source"])
        fidelity = type1_fusion_cz_proxy(visibility, mu)
        p_fusion = 0.5 * eta**2 * math.exp(-2.0 * mu)
        p_cz = p_fusion**2
        return {
            "label": label,
            "visibility": visibility,
            "extra_pair_mean_per_source": mu,
            "per_photon_total_efficiency": eta,
            "conditional_cz_fidelity_proxy": fidelity,
            "two_fusion_clean_herald_probability": p_cz,
            "model_target_met": fidelity >= target,
            "herald_probability_target_met": p_cz >= success_min,
            "data_class": "ILLUSTRATIVE_MODEL_SCENARIO_NOT_MEASURED_DEVICE_DATA",
        }

    required_visibility = []
    for mu in config["type1_fusion_proxy"]["extra_pair_mean_budget_points"]:
        mu_value = float(mu)
        required = required_visibility(target, mu_value)
        required_visibility.append({
            "extra_pair_mean_per_source": mu_value,
            "minimum_visibility_for_target": required,
            "feasible_with_visibility_at_most_one": required <= 1.0,
        })

    phase = xpm_cavity_phase_rad(cz_params)
    alpha = float(config["xpm_parity_readout"]["ancilla_amplitude_abs"])
    readout_error = float(config["xpm_parity_readout"]["readout_error_target"])
    required_phase = theta_for_helstrom_error(alpha, readout_error)
    xpm_shortfall = required_phase / max(phase, 1e-300)

    reference_result = fusion_scenario(baseline, "current_reference_scenario")
    candidate_result = fusion_scenario(candidate, "illustrative_99_percent_budget_point")
    return {
        "schema_version": "1.0",
        "status": "MODEL_BUDGET_COMPLETE_PHYSICAL_99_PERCENT_GATE_NOT_ESTABLISHED",
        "fabrication_ready": False,
        "physical_gate_fidelity_verified": False,
        "acceptance": {
            "average_gate_fidelity_target": target,
            "heralded_success_probability_minimum": success_min,
            "confidence_level": float(config["acceptance"]["confidence_level"]),
            "physical_process_tomography_required": True,
            "measurement_provenance_required": True,
            "pass_rule": (
                "The one-sided 95% bootstrap lower confidence bound of measured "
                "average CZ gate fidelity must be >= target, and the one-sided "
                "95% Wilson lower bound on heralded success probability must be "
                ">= its configured minimum."
            ),
        },
        "type1_fusion_proxy": {
            "formula": "F_CZ_proxy = (0.25 + 0.75 * visibility * exp(-2 * mu))^2",
            "reference_scenario": reference_result,
            "illustrative_99_percent_scenario": candidate_result,
            "required_visibility_by_extra_pair_mean": required_visibility,
            "interpretation": (
                "Visibility and SPDC multi-pair budget are a theoretical design "
                "trade-space only. This proxy omits a detector-resolved optical "
                "network, dark counts, feed-forward errors, state-preparation and "
                "measurement errors, and device process tomography."
            ),
        },
        "xpm_parity_readout_screen": {
            "cavity_single_photon_phase_rad_from_cz_test_parameters": phase,
            "ancilla_amplitude_abs": alpha,
            "readout_error_target": readout_error,
            "minimum_phase_for_readout_error_rad": required_phase,
            "phase_shortfall_factor": xpm_shortfall,
            "status": "BELOW_REQUIRED_PHASE" if phase < required_phase else "PHASE_SCREEN_TARGET_MET",
            "interpretation": (
                "The current dossier-derived TFLN XPM scenario predicts a "
                "single-photon phase far below the coherent-ancilla parity-readout "
                "requirement. This calculation is separate from the passive "
                "CORNERSTONE SiN300 demonstrator, which has no monolithic TFLN."
            ),
        },
        "physical_process_tomography_gate": {
            "status": "BLOCKED_NO_MEASURED_PROCESS_TOMOGRAPHY",
            "analyzer": "tools/audit_cz_process_tomography.py",
            "required_input_template": "experiments/quantum_gate/process_tomography_template.json",
            "minimum_bootstrap_samples": int(config["acceptance"]["minimum_bootstrap_samples"]),
            "minimum_total_attempts": int(config["acceptance"]["minimum_total_attempts"]),
            "reason": (
                "No physical device process-tomography dataset or raw measurement "
                "files are present in the repository. Synthetic fixtures are used "
                "for software tests only and cannot pass the physical gate."
            ),
        },
        "engineering_boundary": (
            "A model scenario at or above 99% is not a device-level 99% fidelity "
            "result. The active SiN300 architecture is passive with thermal trim; "
            "a fast time-bin CZ gate needs additional validated nonlinear or "
            "external electro-optic hardware. Physical acceptance remains blocked."
        ),
    }


def main() -> int:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cz_params = yaml.safe_load(CZ_PARAMS.read_text(encoding="utf-8"))
    report = analyze(config, cz_params)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    ref = report["type1_fusion_proxy"]["reference_scenario"]
    candidate = report["type1_fusion_proxy"]["illustrative_99_percent_scenario"]
    xpm = report["xpm_parity_readout_screen"]
    print("99% CZ gate fidelity design budget")
    print(f"Target average gate fidelity: {report['acceptance']['average_gate_fidelity_target']:.3%}")
    print(f"Current Type-I reference proxy: {ref['conditional_cz_fidelity_proxy']:.4%}")
    print(f"Illustrative Type-I budget point: {candidate['conditional_cz_fidelity_proxy']:.4%}")
    print(f"Current XPM phase shortfall: {xpm['phase_shortfall_factor']:.3e}x")
    print("Physical process-tomography gate: BLOCKED (no measured dataset)")
    print(f"Report: {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
