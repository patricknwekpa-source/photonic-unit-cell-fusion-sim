#!/usr/bin/env python3
"""Preliminary scalar TE-like SiN300 strip/coupler mode screen.

Uses the pinned CORNERSTONE material-index tables (n(lambda)) in the config.
This is a 2-D scalar Helmholtz finite-difference estimate, not a full-vector
mode solver, bent-ring solver, foundry-qualified model, or fabrication sign-off.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import eigsh
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "sin300_material_properties.yaml"
DEFAULT_OUTPUT = ROOT / "results" / "sin300_scalar_mode_screen.json"
C0 = 299_792_458.0


def linear_material_index(section: dict[str, float], wavelength_nm: float) -> float:
    points = np.array(
        [
            [1545.0, float(section["n_1545"])],
            [1550.0, float(section["n_1550"])],
            [1555.0, float(section["n_1555"])],
        ],
        dtype=float,
    )
    if wavelength_nm < points[0, 0] or wavelength_nm > points[-1, 0]:
        raise ValueError("Requested wavelength is outside pinned PDK index samples.")
    return float(np.interp(wavelength_nm, points[:, 0], points[:, 1]))


def solve_scalar_modes(
    centre_positions_um: list[float],
    wavelength_nm: float,
    optical: dict[str, Any],
    mode_count: int,
    grid_step_um: float | None = None,
) -> dict[str, Any]:
    """Solve ∇²ψ + k0²n²ψ = β²ψ on a uniform 2-D cross-sectional grid."""
    if len(centre_positions_um) not in (1, 2):
        raise ValueError("This screening solver supports one guide or a pair of guides.")
    grid = optical["scalar_solver"]
    cross = optical["cross_section"]
    h_um = float(grid_step_um or grid["grid_step_um"])
    if h_um <= 0 or mode_count < 1:
        raise ValueError("Grid step and mode count must be positive.")

    x_half = float(grid["x_half_width_um"])
    y_half = float(grid["y_half_height_um"])
    x_um = np.arange(-x_half, x_half + h_um * 0.5, h_um)
    y_um = np.arange(-y_half, y_half + h_um * 0.5, h_um)
    x_m = x_um * 1e-6
    y_m = y_um * 1e-6
    dx = dy = h_um * 1e-6

    n_core = linear_material_index(
        optical["sin_refractive_index"], wavelength_nm
    )
    n_clad = linear_material_index(
        optical["sio2_refractive_index"], wavelength_nm
    )
    X_um, Y_um = np.meshgrid(x_um, y_um, indexing="ij")
    refractive_index = np.full(X_um.shape, n_clad, dtype=float)
    core_mask = np.zeros(X_um.shape, dtype=bool)
    width = float(cross["core_width_um"])
    height = float(cross["core_height_um"])
    for centre in centre_positions_um:
        mask = (
            (np.abs(X_um - float(centre)) <= width / 2.0 + 1e-12)
            & (np.abs(Y_um) <= height / 2.0 + 1e-12)
        )
        core_mask |= mask
        refractive_index[mask] = n_core

    # Dirichlet boundary at the outer simulation window.
    n_inner = refractive_index[1:-1, 1:-1]
    core_inner = core_mask[1:-1, 1:-1]
    nx, ny = n_inner.shape
    dxx = sp.diags(
        [np.ones(nx - 1), -2.0 * np.ones(nx), np.ones(nx - 1)],
        [-1, 0, 1],
        format="csr",
    ) / dx**2
    dyy = sp.diags(
        [np.ones(ny - 1), -2.0 * np.ones(ny), np.ones(ny - 1)],
        [-1, 0, 1],
        format="csr",
    ) / dy**2
    laplacian = sp.kron(dxx, sp.eye(ny, format="csr"), format="csr") + sp.kron(
        sp.eye(nx, format="csr"), dyy, format="csr"
    )
    k0 = 2.0 * np.pi / (wavelength_nm * 1e-9)
    operator = laplacian + sp.diags((k0 * n_inner.ravel()) ** 2, format="csr")
    if mode_count >= operator.shape[0]:
        raise ValueError("Requested mode count exceeds grid size.")
    # Fixed initial vector makes the ARPACK start deterministic.
    v0 = 1.0 + 0.1 * np.sin(np.arange(operator.shape[0], dtype=float) * 0.017)
    eigenvalues, eigenvectors = eigsh(
        operator,
        k=mode_count,
        which="LA",
        tol=1e-8,
        maxiter=6000,
        v0=v0,
    )
    order = np.argsort(eigenvalues)[::-1]
    eigenvalues = eigenvalues[order]
    eigenvectors = eigenvectors[:, order]
    if np.any(eigenvalues <= 0):
        raise RuntimeError("Non-positive propagation eigenvalue in scalar mode solver.")

    effective_indices = np.sqrt(eigenvalues) / k0
    core_fractions: list[float] = []
    for index in range(mode_count):
        field = eigenvectors[:, index].reshape(n_inner.shape)
        intensity = np.abs(field) ** 2
        core_fractions.append(float(intensity[core_inner].sum() / intensity.sum()))

    return {
        "effective_indices": [float(v) for v in effective_indices],
        "core_intensity_fractions": core_fractions,
        "grid_step_nm": h_um * 1000.0,
        "grid_shape": [int(nx), int(ny)],
        "n_core": n_core,
        "n_cladding": n_clad,
    }


def analyse(optical: dict[str, Any]) -> dict[str, Any]:
    wavelengths = [float(v) for v in optical["sample_wavelengths_nm"]]
    if len(wavelengths) != 3 or wavelengths[1] != 1550.0:
        raise ValueError("The current solver expects three wavelengths centred on 1550 nm.")
    cross = optical["cross_section"]
    separation = float(cross["guide_center_separation_um"])
    expected_separation = float(cross["core_width_um"]) + float(cross["edge_gap_um"])
    if abs(separation - expected_separation) > 1e-9:
        raise ValueError("Guide centre separation must equal width plus edge gap.")

    single_by_lambda = []
    pair_by_lambda = []
    for wavelength in wavelengths:
        single_by_lambda.append(
            solve_scalar_modes([0.0], wavelength, optical, mode_count=1)
        )
        pair_by_lambda.append(
            solve_scalar_modes(
                [-separation / 2.0, separation / 2.0],
                wavelength,
                optical,
                mode_count=2,
            )
        )

    mid = 1
    single_neff = [v["effective_indices"][0] for v in single_by_lambda]
    pair_neff = [v["effective_indices"] for v in pair_by_lambda]
    wavelength_span = wavelengths[2] - wavelengths[0]
    ng_single = single_neff[mid] - wavelengths[mid] * (
        single_neff[2] - single_neff[0]
    ) / wavelength_span
    ng_pair = [
        (pair_neff[0][i] + pair_neff[2][i]) / 2.0
        - wavelengths[mid] * (pair_neff[2][i] - pair_neff[0][i]) / wavelength_span
        for i in range(2)
    ]

    n_eff = single_neff[mid]
    core_fraction = single_by_lambda[mid]["core_intensity_fractions"][0]
    thermo = optical["thermo_optic"]
    n_core = single_by_lambda[mid]["n_core"]
    n_clad = single_by_lambda[mid]["n_cladding"]
    dn_eff_dT = (
        core_fraction * n_core * float(thermo["sin_dn_dT_per_k"])
        + (1.0 - core_fraction) * n_clad * float(thermo["sio2_dn_dT_per_k"])
    ) / n_eff
    alpha_eff = (
        core_fraction * float(thermo["sin_thermal_expansion_per_k"])
        + (1.0 - core_fraction) * float(thermo["sio2_thermal_expansion_per_k"])
    )
    ng = float(ng_single)
    wavelength_m = wavelengths[mid] * 1e-9
    d_lambda_dT_pm_k = (
        wavelength_m / ng * (dn_eff_dT + n_eff * alpha_eff) * 1e12
    )
    radius_m = float(cross["ring_radius_um"]) * 1e-6
    circumference_m = 2.0 * np.pi * radius_m
    fsr_hz = C0 / (ng * circumference_m)
    fsr_nm = (wavelength_m**2 / (ng * circumference_m)) * 1e9

    delta_neff = float(pair_neff[mid][0] - pair_neff[mid][1])
    beta_split_per_m = (2.0 * np.pi / wavelength_m) * delta_neff
    spatial_coupling_per_m = beta_split_per_m / 2.0
    full_transfer_length_um = (
        np.pi / (2.0 * spatial_coupling_per_m) * 1e6
    )
    half_transfer_length_um = (
        np.pi / (4.0 * spatial_coupling_per_m) * 1e6
    )

    return {
        "status": "SCALAR_TE_LIKE_SCREENING_ONLY_NOT_FULL_VECTOR_OR_RING_SOLVER",
        "fabrication_ready": False,
        "solver": {
            "equation": "scalar 2-D Helmholtz: Laplacian(psi) + k0^2*n(x,y)^2*psi = beta^2*psi",
            "polarisation_approximation": "TE-like scalar field; vector boundary conditions omitted",
            "boundary": "Dirichlet on finite transverse window",
            "grid_step_nm": single_by_lambda[mid]["grid_step_nm"],
            "single_guide_grid_shape": single_by_lambda[mid]["grid_shape"],
            "pair_grid_shape": pair_by_lambda[mid]["grid_shape"],
            "material_index_source": "Pinned CORNERSTONE SiN300 PDK n(lambda) CSV values, linearly interpolated",
            "pdk_commit": "8ee990c9cfe779afababc51a16a87ba64b7daee1",
        },
        "cross_section": cross,
        "single_guide": {
            "effective_index_1550": float(n_eff),
            "group_index_1550": float(ng),
            "core_intensity_fraction": float(core_fraction),
            "effective_thermo_optic_dn_eff_dT_per_k": float(dn_eff_dT),
            "effective_expansion_per_k_assumed": float(alpha_eff),
            "ring_resonance_wavelength_sensitivity_pm_per_k": float(d_lambda_dT_pm_k),
            "ring_fsr_ghz": float(fsr_hz / 1e9),
            "ring_fsr_nm": float(fsr_nm),
            "thermo_optic_and_expansion_inputs_are_literature_scenarios": True,
        },
        "straight_parallel_pair": {
            "pair_neff_1550": [float(v) for v in pair_neff[mid]],
            "delta_neff_even_odd": delta_neff,
            "spatial_coupling_coefficient_per_m": float(spatial_coupling_per_m),
            "half_transfer_length_3db_um_approx": float(half_transfer_length_um),
            "full_transfer_length_um_approx": float(full_transfer_length_um),
            "group_indices": [float(v) for v in ng_pair],
            "scope": (
                "Straight parallel-waveguide diagnostic only. It is not converted into a "
                "ring-to-ring temporal coupling rate: bent-ring interaction length, curvature, "
                "phase matching, and the actual bus/ring geometry are not solved."
            ),
        },
        "inputs": {
            "single_guide_neff_at_sample_wavelengths": single_neff,
            "pair_neff_at_sample_wavelengths": pair_neff,
        },
        "limitations": [
            "Scalar TE-like approximation; full-vector Maxwell eigenmode analysis is still required.",
            "Uniform straight guides; no curved-ring or bus-ring eigenmode simulation.",
            "No metal-induced optical absorption or scattering is modelled.",
            "No fabrication sidewall roughness, thickness/width bias or disorder is modelled.",
            "dn/dT and thermal expansion are literature scenarios, not CORNERSTONE-specific measured values.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--grid-um", type=float, default=None)
    args = parser.parse_args()

    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    optical = config["optical"]
    if args.grid_um is not None:
        optical["scalar_solver"]["grid_step_um"] = args.grid_um
    result = analyse(optical)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
