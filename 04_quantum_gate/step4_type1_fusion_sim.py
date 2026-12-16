"""Analytic screening model for a 50% type-I photonic fusion gate.

This is a compact probability/fidelity model, not a detector-resolved
linear-optics or SPDC quantum-optics simulation. It writes its CSV and plot
relative to the repository root and reads config/baseline_params.yaml.

The two-fusion CZ equivalent assumes independent fusion attempts. Per-photon
efficiency combines chip transmission and detector efficiency. Multipair
emissions are represented as a random-output admixture and are also excluded
from the reported clean-herald success probability.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BASELINE_PATH = PROJECT_ROOT / "config" / "baseline_params.yaml"
CSV_PATH = PROJECT_ROOT / "results" / "type1_fusion_sweep.csv"
PLOT_PATH = PROJECT_ROOT / "assets" / "type1_fusion_fidelity_vs_loss.png"

DEFAULTS: dict[str, Any] = {
    "chip_loss_db": 1.5,
    "detector_efficiency": 0.85,
    "visibility": 0.98,
    "spdc_mu": 0.01,
    "chip_transmission_min": 0.1,
    "chip_transmission_max": 1.0,
    "chip_transmission_points": 41,
    "visibility_sweep": [0.90, 0.95, 0.98, 0.99, 1.0],
    "spdc_mu_sweep": [0.0, 0.001, 0.005, 0.01, 0.025, 0.05, 0.1],
}


def load_parameters() -> dict[str, Any]:
    with BASELINE_PATH.open("r", encoding="utf-8") as baseline_file:
        baseline = yaml.safe_load(baseline_file)

    if not isinstance(baseline, dict):
        raise ValueError(f"Expected a YAML mapping in {BASELINE_PATH}.")

    # Fusion-specific values are optional; the existing shared baseline stays
    # untouched and missing fields use documented defaults.
    configured = baseline.get("fusion_gate", {})
    if not isinstance(configured, dict):
        raise ValueError("Optional 'fusion_gate' baseline section must be a mapping.")

    parameters = {**DEFAULTS, **configured}
    project = baseline.get("project", {})
    parameters["wavelength_m"] = float(
        project.get("reference_wavelength_m", 1.55e-6)
    )
    parameters["time_bin_separation_s"] = float(
        project.get("time_bin_separation_s", 2.0e-9)
    )

    for name in ("detector_efficiency", "visibility"):
        value = float(parameters[name])
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{name} must be in [0, 1], got {value}.")
        parameters[name] = value

    for name in (
        "chip_loss_db",
        "spdc_mu",
        "chip_transmission_min",
        "chip_transmission_max",
    ):
        parameters[name] = float(parameters[name])
    if parameters["chip_loss_db"] < 0:
        raise ValueError("chip_loss_db must be non-negative.")
    if parameters["spdc_mu"] < 0:
        raise ValueError("spdc_mu must be non-negative.")
    if not (
        0.0 < parameters["chip_transmission_min"]
        <= parameters["chip_transmission_max"]
        <= 1.0
    ):
        raise ValueError("Chip-transmission sweep bounds must satisfy 0 < min <= max <= 1.")

    points = int(parameters["chip_transmission_points"])
    if points < 2:
        raise ValueError("chip_transmission_points must be at least 2.")
    parameters["chip_transmission_points"] = points

    visibilities = [float(value) for value in parameters["visibility_sweep"]]
    means = [float(value) for value in parameters["spdc_mu_sweep"]]
    if not visibilities or any(not 0.0 <= value <= 1.0 for value in visibilities):
        raise ValueError("visibility_sweep must contain values in [0, 1].")
    if not means or any(value < 0.0 for value in means):
        raise ValueError("spdc_mu_sweep must contain non-negative values.")
    parameters["visibility_sweep"] = visibilities
    parameters["spdc_mu_sweep"] = means
    return parameters


def fusion_metrics(
    total_efficiency: float,
    visibility: float,
    spdc_mu: float,
) -> dict[str, float]:
    """Return ideal/clean herald probabilities and conditional fidelity proxy.

    `spdc_mu` is the mean number of unwanted extra pairs per source per
    attempt. Two independent Poisson sources have P(no extra pair)=exp(-2mu).
    """
    if not 0.0 <= total_efficiency <= 1.0:
        raise ValueError("total_efficiency must be in [0, 1].")
    if not 0.0 <= visibility <= 1.0:
        raise ValueError("visibility must be in [0, 1].")
    if spdc_mu < 0.0:
        raise ValueError("spdc_mu must be non-negative.")

    p_no_multipair = math.exp(-2.0 * spdc_mu)
    p_multipair = 1.0 - p_no_multipair

    # Type-I fusion has 50% ideal success; both photons must be detected.
    p_fusion_ideal = 0.5 * total_efficiency**2
    p_fusion_clean = p_fusion_ideal * p_no_multipair
    p_cz_clean = p_fusion_clean**2

    # Imperfect interference and multipair contamination are modeled as a
    # random two-qubit output (fidelity 1/4) for the affected fraction.
    useful_fraction = visibility * p_no_multipair
    fidelity_one_fusion = 0.25 + 0.75 * useful_fraction
    fidelity_two_fusion_cz = fidelity_one_fusion**2

    return {
        "p_multipair": p_multipair,
        "p_fusion_ideal": p_fusion_ideal,
        "p_fusion": p_fusion_clean,
        "p_cz": p_cz_clean,
        "fidelity_one_fusion": fidelity_one_fusion,
        "fidelity_cz": fidelity_two_fusion_cz,
    }


def write_sweep(parameters: dict[str, Any]) -> list[dict[str, float]]:
    chip_transmissions = np.linspace(
        parameters["chip_transmission_min"],
        parameters["chip_transmission_max"],
        parameters["chip_transmission_points"],
    )
    eta_detector = parameters["detector_efficiency"]
    visibility_values = parameters["visibility_sweep"]
    mu_values = parameters["spdc_mu_sweep"]
    rows: list[dict[str, float]] = []

    for chip_transmission in chip_transmissions:
        total_efficiency = float(chip_transmission) * eta_detector
        for visibility in visibility_values:
            for spdc_mu in mu_values:
                metrics = fusion_metrics(total_efficiency, visibility, spdc_mu)
                rows.append(
                    {
                        "wavelength_nm": parameters["wavelength_m"] * 1.0e9,
                        "time_bin_separation_ns": (
                            parameters["time_bin_separation_s"] * 1.0e9
                        ),
                        "chip_transmission": float(chip_transmission),
                        "detector_efficiency": eta_detector,
                        "eta": total_efficiency,
                        "loss_db_total": -10.0 * math.log10(total_efficiency)
                        if total_efficiency > 0.0
                        else math.inf,
                        "visibility": visibility,
                        "spdc_mu_extra_pairs_per_source": spdc_mu,
                        "p_multipair": metrics["p_multipair"],
                        "p_fusion_ideal": metrics["p_fusion_ideal"],
                        "p_fusion": metrics["p_fusion"],
                        "p_CZ": metrics["p_cz"],
                        "fidelity_one_fusion": metrics["fidelity_one_fusion"],
                        "F_CZ": metrics["fidelity_cz"],
                    }
                )

    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def write_plot(parameters: dict[str, Any]) -> None:
    detector_efficiency = parameters["detector_efficiency"]
    chip_transmissions = np.linspace(
        parameters["chip_transmission_min"],
        parameters["chip_transmission_max"],
        parameters["chip_transmission_points"],
    )
    eta_values = chip_transmissions * detector_efficiency
    reference_visibility = parameters["visibility"]
    mu_values = sorted(set([0.0, parameters["spdc_mu"], 0.05]))

    figure, (fidelity_axis, success_axis) = plt.subplots(
        2, 1, figsize=(7.2, 7.0), sharex=True, constrained_layout=True
    )
    colors = ("#1E3A5F", "#2E6F5E", "#C85A32", "#8055A2")
    for index, spdc_mu in enumerate(mu_values):
        metrics = [
            fusion_metrics(float(eta), reference_visibility, spdc_mu)
            for eta in eta_values
        ]
        label = rf"$\mu={spdc_mu:g}$"
        color = colors[index % len(colors)]
        fidelity_axis.plot(
            1.0 - eta_values,
            [item["fidelity_cz"] for item in metrics],
            label=label,
            color=color,
            linewidth=2,
        )
        success_axis.plot(
            1.0 - eta_values,
            [item["p_cz"] for item in metrics],
            label=label,
            color=color,
            linewidth=2,
        )

    fidelity_axis.set_ylabel("Conditional two-fusion CZ fidelity proxy")
    fidelity_axis.set_ylim(0.0, 1.02)
    fidelity_axis.set_title(
        "Type-I fusion: conditional fidelity and clean-herald success vs loss\n"
        f"V={reference_visibility:.2f}, detector efficiency="
        f"{detector_efficiency:.2f}"
    )
    fidelity_axis.legend(title="SPDC extra-pair mean/source", frameon=False)
    fidelity_axis.grid(alpha=0.25)

    success_axis.set_xlabel("Total per-photon loss, 1 - eta")
    success_axis.set_ylabel("Two-fusion CZ clean-herald probability")
    success_axis.set_ylim(bottom=0.0)
    success_axis.grid(alpha=0.25)
    success_axis.legend(title="SPDC extra-pair mean/source", frameon=False)

    for axis in (fidelity_axis, success_axis):
        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)

    PLOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(PLOT_PATH, dpi=220, facecolor="white")
    plt.close(figure)


def main() -> None:
    parameters = load_parameters()
    rows = write_sweep(parameters)
    write_plot(parameters)

    chip_transmission = 10.0 ** (-parameters["chip_loss_db"] / 10.0)
    eta = chip_transmission * parameters["detector_efficiency"]
    baseline = fusion_metrics(
        eta,
        parameters["visibility"],
        parameters["spdc_mu"],
    )
    if not all(
        math.isfinite(value)
        for value in (
            baseline["p_fusion"],
            baseline["p_cz"],
            baseline["fidelity_cz"],
        )
    ):
        raise RuntimeError("Fusion model produced a non-finite baseline result.")

    print("Type-I linear-optical fusion screening model complete")
    print(f"Config: {BASELINE_PATH.relative_to(PROJECT_ROOT)}")
    print(
        f"Baseline eta: {eta:.4f} "
        f"(chip transmission={chip_transmission:.4f}, "
        f"detector efficiency={parameters['detector_efficiency']:.4f})"
    )
    print(
        f"V={parameters['visibility']:.3f}, "
        f"SPDC extra-pair mean/source={parameters['spdc_mu']:.4f}, "
        f"P(multipair)={baseline['p_multipair']:.4f}"
    )
    print(
        f"p_fusion={baseline['p_fusion']:.6f}, "
        f"p_CZ={baseline['p_cz']:.6f}, "
        f"F_CZ proxy={baseline['fidelity_cz']:.6f}"
    )
    print(f"Sweep rows: {len(rows)}")
    print(f"CSV: {CSV_PATH.relative_to(PROJECT_ROOT)}")
    print(f"Plot: {PLOT_PATH.relative_to(PROJECT_ROOT)}")
    print("Model scope: analytic screening approximation; not a full optical-network simulation.")


if __name__ == "__main__":
    main()
