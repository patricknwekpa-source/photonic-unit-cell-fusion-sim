"""Time-bin CZ gate model with S^2 XPM and environmental phase noise.

The two computational levels are early (|E>) and late (|L>) temporal modes.
The XPM interaction is modeled as a phase on |LL>; phase noise is an
independent, zero-mean Gaussian early/late phase offset on each qubit.

Run with: python 04_quantum_gate/step1_qutip_timebin_cz.py
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import qutip as qt

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from config.project_status import load_baseline, print_status, status_report

PARAMETERS: dict[str, Any] = load_baseline(PROJECT_ROOT)["quantum_gate"]


def build_xpm_hamiltonian(coupling_rad_s: float) -> qt.Qobj:
    """Return H/hbar = chi |LL><LL| in the two-qubit time-bin basis."""
    late_late = qt.tensor(qt.basis(2, 1), qt.basis(2, 1))
    return coupling_rad_s * late_late.proj()


def average_gate_fidelity(
    xpm_phase_rad: float, sigma_phi_env_rad: float, gate_duration_s: float
) -> float:
    """Compute the exact Gaussian-averaged two-qubit average gate fidelity.

    The XPM propagator is generated with QuTiP. The local Gaussian phase
    ensemble is averaged analytically, avoiding Monte Carlo sampling noise.
    """
    coupling_rad_s = xpm_phase_rad / gate_duration_s
    hamiltonian = build_xpm_hamiltonian(coupling_rad_s)
    xpm_gate = (-1j * hamiltonian * gate_duration_s).expm()

    # The ideal CZ differs from identity only by a -1 phase on |LL>.
    ideal_cz = qt.Qobj(np.diag([1.0, 1.0, 1.0, -1.0]), dims=[[2, 2], [2, 2]])
    relative_gate = ideal_cz.dag() * xpm_gate
    relative_diagonal = np.diag(relative_gate.full())

    # A local phase contributes 0 or 1 late-bin occupancy per qubit.
    late_occupancies = np.array(
        [[0, 0], [0, 1], [1, 0], [1, 1]], dtype=float
    )
    sigma_squared = sigma_phi_env_rad**2
    entanglement_fidelity = 0.0 + 0.0j

    for row in range(4):
        for column in range(4):
            phase_difference = late_occupancies[row] - late_occupancies[column]
            gaussian_average = np.exp(
                -0.5 * sigma_squared * float(np.dot(phase_difference, phase_difference))
            )
            entanglement_fidelity += (
                relative_diagonal[row]
                * np.conjugate(relative_diagonal[column])
                * gaussian_average
            )

    dimension = 4
    entanglement_fidelity = float(np.real(entanglement_fidelity) / dimension**2)
    # For a trace-preserving channel: F_avg = (d F_e + 1) / (d + 1).
    return float((dimension * entanglement_fidelity + 1.0) / (dimension + 1.0))


def run_sweep() -> dict[str, Any]:
    """Evaluate the fidelity grid, save its plot and a reproducible summary."""
    physical = PARAMETERS["physical"]
    output = PARAMETERS["outputs"]
    gate_duration_s = float(physical["gate_duration_s"])
    ideal_phase_rad = float(physical["ideal_cz_phase_rad"])
    ideal_coupling_rad_s = ideal_phase_rad / gate_duration_s

    sigma_values_rad = np.linspace(
        0.0,
        float(physical["phase_noise_sigma_max_rad"]),
        int(physical["phase_noise_points"]),
    )
    coupling_scales = np.linspace(
        float(physical["coupling_scale_min"]),
        float(physical["coupling_scale_max"]),
        int(physical["coupling_points"]),
    )
    fidelity = np.empty((len(coupling_scales), len(sigma_values_rad)), dtype=float)

    for row, coupling_scale in enumerate(coupling_scales):
        xpm_phase_rad = ideal_phase_rad * float(coupling_scale)
        for column, sigma_phi_env_rad in enumerate(sigma_values_rad):
            fidelity[row, column] = average_gate_fidelity(
                xpm_phase_rad, float(sigma_phi_env_rad), gate_duration_s
            )

    best_row, best_column = np.unravel_index(np.argmax(fidelity), fidelity.shape)
    peak = {
        "average_gate_fidelity": float(fidelity[best_row, best_column]),
        "coupling_scale_chi_over_chi_ideal": float(coupling_scales[best_row]),
        "xpm_phase_rad": float(ideal_phase_rad * coupling_scales[best_row]),
        "sigma_phi_env_rad": float(sigma_values_rad[best_column]),
    }

    results_directory = PROJECT_ROOT / "results" / "04_quantum_gate"
    results_directory.mkdir(parents=True, exist_ok=True)
    plot_path = results_directory / str(output["plot"])
    summary_path = results_directory / str(output["summary"])
    save_publication_plot(
        plot_path,
        sigma_values_rad,
        coupling_scales,
        fidelity,
        ideal_coupling_rad_s,
    )

    if not np.all(np.isfinite(fidelity)):
        raise RuntimeError("The QuTiP fidelity sweep produced non-finite values.")

    results = {
        "model": {
            "description": (
                "Two time-bin qubits with an S^2 XPM phase on |LL> and "
                "independent Gaussian local environmental phases."
            ),
            "assumptions": [
                "The early and late temporal modes form an orthonormal qubit basis.",
                "The XPM interaction is lossless and imparts phase chi * gate_duration on |LL>.",
                "There is no leakage, photon loss, or additional decoherence.",
                "Each qubit's phase noise is independent with standard deviation sigma_phi_env.",
                "The phase-noise average is analytic; no random sampling is used.",
            ],
            "fidelity_metric": (
                "Haar-averaged two-qubit gate fidelity against ideal CZ; "
                "F_avg = (4 F_e + 1) / 5."
            ),
        },
        "inputs": PARAMETERS,
        "derived_parameters": {
            "ideal_xpm_coupling_rad_s": ideal_coupling_rad_s,
            "gate_duration_over_time_bin_separation": (
                gate_duration_s / float(physical["time_bin_separation_s"])
            ),
        },
        "sweep": {
            "grid_shape_coupling_by_phase_noise": [
                len(coupling_scales),
                len(sigma_values_rad),
            ],
            "phase_noise_sigma_rad": {
                "start": float(sigma_values_rad[0]),
                "stop": float(sigma_values_rad[-1]),
                "points": len(sigma_values_rad),
            },
            "coupling_scale_chi_over_chi_ideal": {
                "start": float(coupling_scales[0]),
                "stop": float(coupling_scales[-1]),
                "points": len(coupling_scales),
            },
        },
        "metrics": {
            "best_grid_point": peak,
            "fidelity_at_ideal_coupling_and_zero_noise": average_gate_fidelity(
                ideal_phase_rad, 0.0, gate_duration_s
            ),
            "fidelity_at_ideal_coupling_and_max_noise": average_gate_fidelity(
                ideal_phase_rad,
                float(sigma_values_rad[-1]),
                gate_duration_s,
            ),
            "fidelity_at_min_coupling_and_zero_noise": float(fidelity[0, 0]),
            "fidelity_at_max_coupling_and_zero_noise": float(fidelity[-1, 0]),
        },
        "status": status_report(
            [
                "QuTiP sweep completed and all computed fidelities are finite.",
                "Internal ideal-CZ control point is evaluated by the stated model.",
            ],
            [
                "No verified hardware gate-fidelity target or device measurement is configured; "
                "this is not a device-level PASS.",
            ],
            [
                "XPM coupling is set as an ideal phase parameter, not derived from measured "
                "slow-light enhancement or a validated nonlinear model.",
                "Propagation loss scaling alpha_eff approximately alpha_0 * S, beta2, "
                "photon loss, leakage, and measured phase noise are not included.",
                "Independent Gaussian phase noise is an assumed model, not measured noise.",
            ],
        ),
        "artifacts": {
            "plot": plot_path.relative_to(PROJECT_ROOT).as_posix(),
            "summary": summary_path.relative_to(PROJECT_ROOT).as_posix(),
        },
    }

    summary_path.write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print_summary(results)
    return results


def save_publication_plot(
    path: Path,
    sigma_values_rad: np.ndarray,
    coupling_scales: np.ndarray,
    fidelity: np.ndarray,
    ideal_coupling_rad_s: float,
) -> None:
    """Save a labeled, high-resolution heatmap of the fidelity parameter sweep."""
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.labelsize": 11,
            "axes.titlesize": 12,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "savefig.facecolor": "white",
        }
    )
    figure, axis = plt.subplots(figsize=(7.2, 5.0), constrained_layout=True)
    mesh = axis.pcolormesh(
        sigma_values_rad,
        coupling_scales,
        fidelity,
        shading="auto",
        cmap="viridis",
        vmin=0.0,
        vmax=1.0,
    )
    axis.axhline(1.0, color="white", linestyle="--", linewidth=1.2, alpha=0.9)
    axis.scatter(
        [0.0],
        [1.0],
        marker="*",
        s=90,
        color="white",
        edgecolor="black",
        linewidth=0.6,
        label="Ideal CZ point",
        zorder=3,
    )
    axis.set_xlabel(r"Environmental phase noise $\sigma_{\phi_{\rm env}}$ (rad)")
    axis.set_ylabel(r"Normalized XPM coupling $\chi/\chi_{\rm CZ}$")
    axis.set_title(
        "Time-bin two-qubit CZ fidelity\n"
        + rf"$\tau_{{\rm el}}={PARAMETERS['physical']['time_bin_separation_s'] * 1e9:.1f}$ ns, "
        + rf"$\chi_{{\rm CZ}}={ideal_coupling_rad_s:.3e}$ rad s$^{{-1}}$"
    )
    colorbar = figure.colorbar(mesh, ax=axis, pad=0.03)
    colorbar.set_label("Average gate fidelity")
    axis.legend(loc="lower left", frameon=True, framealpha=0.9)
    axis.grid(False)
    figure.savefig(path, dpi=int(PARAMETERS["outputs"]["plot_dpi"]), bbox_inches="tight")
    plt.close(figure)


def print_summary(results: dict[str, Any]) -> None:
    """Print the key physical inputs and fidelity metrics in a readable form."""
    physical = results["inputs"]["physical"]
    derived = results["derived_parameters"]
    metrics = results["metrics"]
    peak = metrics["best_grid_point"]

    print("S^2 XPM time-bin CZ fidelity sweep")
    print("----------------------------------")
    print(f"Early/late separation: {physical['time_bin_separation_s'] * 1e9:.3f} ns")
    print(f"Gate duration:         {physical['gate_duration_s'] * 1e9:.3f} ns")
    print(f"Ideal XPM coupling:    {derived['ideal_xpm_coupling_rad_s']:.6e} rad/s")
    print(
        "Sweep grid:            "
        f"{physical['coupling_points']} coupling x "
        f"{physical['phase_noise_points']} phase-noise values"
    )
    print(
        "Best grid result:      "
        f"F_avg={peak['average_gate_fidelity']:.8f} at "
        f"chi/chi_CZ={peak['coupling_scale_chi_over_chi_ideal']:.3f}, "
        f"sigma_phi_env={peak['sigma_phi_env_rad']:.3f} rad"
    )
    print(
        "Ideal coupling, no noise: "
        f"F_avg={metrics['fidelity_at_ideal_coupling_and_zero_noise']:.8f}"
    )
    print(
        "Ideal coupling, max noise: "
        f"F_avg={metrics['fidelity_at_ideal_coupling_and_max_noise']:.8f}"
    )
    print(f"Plot:    {results['artifacts']['plot']}")
    print(f"Summary: {results['artifacts']['summary']}")
    print_status(results["status"])


if __name__ == "__main__":
    run_sweep()