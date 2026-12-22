#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Full-vector 2-D FEM screening for the CORNERSTONE SiN300 optical cross-section.

Uses FEMWELL's vector Maxwell eigenmode solver for:
  * the 1.2 um x 300 nm straight strip;
  * a single 80 um bent-waveguide effective-curvature approximation;
  * a straight parallel two-guide pair with 0.5 um edge gap.

This is a substantially stronger cross-sectional calculation than the scalar
Helmholtz screen. It is still not a 3-D FDTD simulation or a full bent-ring/
bus-ring coupler calculation. Material dispersion is interpolated from the
pinned public CORNERSTONE PDK; domain truncation and mesh resolution are
reported explicitly.
"""

from __future__ import annotations

import json
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import numpy as np
from shapely.ops import unary_union
from shapely.geometry import box
from skfem import Basis, ElementTriP0
from skfem.io import from_meshio
import yaml

from femwell.maxwell.waveguide import compute_modes
from femwell.mesh import mesh_from_OrderedDict

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "sin300_material_properties.yaml"
OUTPUT = ROOT / "results" / "sin300_full_vector_fem_screen.json"
FEMWELL_COMMIT = "be2c54763f6215757fd2dac543c9385a82ca5b26"
WAVELENGTHS_UM = (1.545, 1.550, 1.555)
DOMAIN_UM = (-7.0, -6.0, 7.0, 6.0)
CORE_MESH_UM = 0.03
OUTER_MESH_UM = 0.5


def _index_at(section: dict[str, float], wavelength_nm: float) -> float:
    points = np.array(
        [
            [1545.0, float(section["n_1545"])],
            [1550.0, float(section["n_1550"])],
            [1555.0, float(section["n_1555"])],
        ],
        dtype=float,
    )
    if wavelength_nm < points[0, 0] or wavelength_nm > points[-1, 0]:
        raise ValueError("Wavelength is outside the pinned PDK refractive-index samples.")
    return float(np.interp(wavelength_nm, points[:, 0], points[:, 1]))


def _mesh_and_basis(
    centres_um: list[float],
    optical: dict[str, Any],
    *,
    domain_um: tuple[float, float, float, float] = DOMAIN_UM,
    core_mesh_um: float = CORE_MESH_UM,
    outer_mesh_um: float = OUTER_MESH_UM,
):
    """Build a cross-section mesh with explicit, testable size controls."""
    width_um = float(optical["cross_section"]["core_width_um"])
    height_um = float(optical["cross_section"]["core_height_um"])
    xmin, ymin, xmax, ymax = domain_um
    cores = [
        box(
            float(centre) - width_um / 2.0,
            -height_um / 2.0,
            float(centre) + width_um / 2.0,
            height_um / 2.0,
        )
        for centre in centres_um
    ]
    core = unary_union(cores)
    oxide = box(xmin, ymin, xmax, ymax)
    meshio_mesh = mesh_from_OrderedDict(
        {"core": core, "oxide": oxide},
        resolutions={"core": {"resolution": core_mesh_um, "distance": 0.9}},
        default_resolution_min=core_mesh_um,
        default_resolution_max=outer_mesh_um,
        filename=None,
    )
    mesh = from_meshio(meshio_mesh)
    basis = Basis(mesh, ElementTriP0(), intorder=4)
    return basis, int(mesh.p.shape[1])


def _epsilon(
    basis: Basis,
    optical: dict[str, Any],
    wavelength_um: float,
) -> tuple[np.ndarray, float, float]:
    wavelength_nm = wavelength_um * 1000.0
    n_core = _index_at(optical["sin_refractive_index"], wavelength_nm)
    n_oxide = _index_at(optical["sio2_refractive_index"], wavelength_nm)
    epsilon = basis.zeros()
    epsilon[basis.get_dofs(elements="oxide")] = n_oxide**2
    epsilon[basis.get_dofs(elements="core")] = n_core**2
    return epsilon, n_core, n_oxide


def _te_modes(modes, count: int) -> list[Any]:
    candidates = []
    for mode in modes.modes:
        neff = float(np.real(mode.n_eff))
        te_fraction = float(np.real(mode.te_fraction))
        if np.isfinite(neff) and np.isfinite(te_fraction) and te_fraction >= 0.50:
            candidates.append(mode)
    candidates.sort(key=lambda item: float(np.real(item.n_eff)), reverse=True)
    if len(candidates) < count:
        raise RuntimeError(
            f"Full-vector FEM found only {len(candidates)} TE-dominant modes; {count} required."
        )
    return candidates[:count]


def _solve_modes(
    basis: Basis,
    optical: dict[str, Any],
    wavelength_um: float,
    mode_count: int,
    radius_um: float = float("inf"),
    n_guess: float | None = None,
):
    epsilon, n_core, n_oxide = _epsilon(basis, optical, wavelength_um)
    modes = compute_modes(
        basis,
        epsilon,
        wavelength=wavelength_um,
        num_modes=mode_count,
        order=2,
        radius=radius_um,
        n_guess=n_guess,
        solver="scipy",
    )
    return modes, n_core, n_oxide


def run(optical: dict[str, Any]) -> dict[str, Any]:
    cross = optical["cross_section"]
    single_basis, single_nodes = _mesh_and_basis([0.0], optical)

    sampled_modes: list[float] = []
    sampled_te_fraction: list[float] = []
    for wavelength_um in WAVELENGTHS_UM:
        modes, n_core, n_oxide = _solve_modes(
            single_basis, optical, wavelength_um, mode_count=3
        )
        selected = _te_modes(modes, 1)[0]
        sampled_modes.append(float(np.real(selected.n_eff)))
        sampled_te_fraction.append(float(np.real(selected.te_fraction)))

    wavelength_centre = WAVELENGTHS_UM[1]
    delta_wavelength_um = WAVELENGTHS_UM[2] - WAVELENGTHS_UM[0]
    n_eff = sampled_modes[1]
    group_index = n_eff - wavelength_centre * (
        sampled_modes[2] - sampled_modes[0]
    ) / delta_wavelength_um

    straight_modes, _, _ = _solve_modes(
        single_basis, optical, wavelength_centre, mode_count=3
    )
    straight_te = _te_modes(straight_modes, 1)[0]
    straight_neff = float(np.real(straight_te.n_eff))

    bent_modes, _, _ = _solve_modes(
        single_basis,
        optical,
        wavelength_centre,
        mode_count=3,
        radius_um=float(cross["ring_radius_um"]),
        n_guess=straight_neff,
    )
    bent_te = _te_modes(bent_modes, 1)[0]
    bent_neff = float(np.real(bent_te.n_eff))
    bent_neff_imag = float(np.imag(bent_te.n_eff))

    separation = float(cross["guide_center_separation_um"])
    pair_basis, pair_nodes = _mesh_and_basis(
        [-separation / 2.0, separation / 2.0], optical
    )
    pair_modes, _, _ = _solve_modes(
        pair_basis, optical, wavelength_centre, mode_count=6
    )
    pair_te = _te_modes(pair_modes, 2)
    pair_neff = sorted(
        [float(np.real(mode.n_eff)) for mode in pair_te], reverse=True
    )
    pair_te_fractions = sorted(
        [float(np.real(mode.te_fraction)) for mode in pair_te], reverse=True
    )
    delta_neff = pair_neff[0] - pair_neff[1]
    wavelength_m = wavelength_centre * 1e-6
    spatial_coupling_per_m = np.pi * delta_neff / wavelength_m
    transfer_3db_um = np.pi / (4.0 * spatial_coupling_per_m) * 1e6
    transfer_full_um = np.pi / (2.0 * spatial_coupling_per_m) * 1e6

    # Numerical sensitivity screen: refine the local core mesh once and enlarge
    # the oxide window once. These checks do not replace substrate or 3-D device
    # convergence, but expose whether the reported cross-section numbers are
    # materially dependent on the initial mesh/window choices.
    fine_core_mesh_um = 0.02
    fine_single_basis, fine_single_nodes = _mesh_and_basis(
        [0.0], optical, core_mesh_um=fine_core_mesh_um
    )
    fine_single_modes, _, _ = _solve_modes(
        fine_single_basis, optical, wavelength_centre, mode_count=3
    )
    fine_single_neff = float(np.real(_te_modes(fine_single_modes, 1)[0].n_eff))

    fine_pair_basis, fine_pair_nodes = _mesh_and_basis(
        [-separation / 2.0, separation / 2.0],
        optical,
        core_mesh_um=fine_core_mesh_um,
    )
    fine_pair_modes, _, _ = _solve_modes(
        fine_pair_basis, optical, wavelength_centre, mode_count=6
    )
    fine_pair_te = _te_modes(fine_pair_modes, 2)
    fine_pair_neff = sorted(
        [float(np.real(mode.n_eff)) for mode in fine_pair_te], reverse=True
    )
    fine_pair_delta_neff = fine_pair_neff[0] - fine_pair_neff[1]

    expanded_domain_um = (-9.0, -8.0, 9.0, 8.0)
    expanded_basis, expanded_nodes = _mesh_and_basis(
        [0.0], optical, domain_um=expanded_domain_um
    )
    expanded_modes, _, _ = _solve_modes(
        expanded_basis, optical, wavelength_centre, mode_count=3
    )
    expanded_domain_neff = float(
        np.real(_te_modes(expanded_modes, 1)[0].n_eff)
    )

    def relative_change(candidate: float, reference: float) -> float:
        return float(
            abs(candidate - reference)
            / max(abs(candidate), abs(reference), 1.0e-15)
        )

    relative_changes = {
        "single_guide_neff_fine_mesh": relative_change(fine_single_neff, straight_neff),
        "straight_pair_delta_neff_fine_mesh": relative_change(fine_pair_delta_neff, delta_neff),
        "single_guide_neff_expanded_domain": relative_change(expanded_domain_neff, straight_neff),
    }
    convergence_tolerance = 0.01
    convergence_pass = bool(
        np.all(np.isfinite(list(relative_changes.values())))
        and max(relative_changes.values()) <= convergence_tolerance
    )
    convergence_report = {
        "status": "PASS_1_PERCENT_NUMERICAL_SCREEN" if convergence_pass else "REVIEW_NUMERICAL_SENSITIVITY",
        "screen_pass": convergence_pass,
        "relative_change_tolerance": convergence_tolerance,
        "nominal": {
            "core_mesh_target_um": CORE_MESH_UM,
            "outer_mesh_target_um": OUTER_MESH_UM,
            "domain_um": list(DOMAIN_UM),
            "single_guide_neff": float(straight_neff),
            "straight_pair_delta_neff": float(delta_neff),
        },
        "fine_mesh": {
            "core_mesh_target_um": fine_core_mesh_um,
            "outer_mesh_target_um": OUTER_MESH_UM,
            "single_guide_node_count": int(fine_single_nodes),
            "pair_node_count": int(fine_pair_nodes),
            "single_guide_neff": fine_single_neff,
            "straight_pair_delta_neff": float(fine_pair_delta_neff),
        },
        "expanded_domain": {
            "domain_um": list(expanded_domain_um),
            "single_guide_node_count": int(expanded_nodes),
            "single_guide_neff": expanded_domain_neff,
        },
        "relative_changes": relative_changes,
        "scope": (
            "A 1% numerical sensitivity screen for local 2-D cross-section outputs only. "
            "It does not establish a semi-infinite substrate boundary, finite curved "
            "coupler accuracy, material accuracy, or fabrication qualification."
        ),
    }

    n_core_1550 = _index_at(optical["sin_refractive_index"], 1550.0)
    n_oxide_1550 = _index_at(optical["sio2_refractive_index"], 1550.0)

    try:
        femwell_version = version("femwell")
    except PackageNotFoundError:
        femwell_version = "unknown"

    return {
        "status": "FULL_VECTOR_2D_FEM_CROSS_SECTION_SCREEN_NOT_3D_RING_COUPLER_VALIDATION",
        "fabrication_ready": False,
        "solver": {
            "package": "FEMWELL",
            "package_version": femwell_version,
            "source_commit": FEMWELL_COMMIT,
            "license": "GPL-3.0-or-later",
            "formulation": "Full-vector 2-D Maxwell waveguide eigenproblem (transverse E and longitudinal Ez fields)",
            "finite_element_order": 2,
            "mesh": {
                "core_target_size_um": CORE_MESH_UM,
                "outer_target_size_um": OUTER_MESH_UM,
                "single_guide_node_count": int(single_nodes),
                "pair_node_count": int(pair_nodes),
                "truncated_oxide_domain_um": list(DOMAIN_UM),
            },
            "material_index_source": "Pinned CORNERSTONE SiN300 SiN/SiO2 n(lambda) tables",
            "pdk_commit": optical.get("pdk_commit", "8ee990c9cfe779afababc51a16a87ba64b7daee1"),
            "boundary_condition_note": (
                "Finite oxide computational window with FEM eigenmode boundary treatment; "
                "the substrate is represented as an extended oxide region rather than a "
                "semi-infinite silicon substrate. Check domain-size convergence before use."
            ),
        },
        "mesh_domain_convergence": convergence_report,
        "cross_section": {
            "core_width_um": float(cross["core_width_um"]),
            "core_height_um": float(cross["core_height_um"]),
            "edge_gap_um": float(cross["edge_gap_um"]),
            "guide_center_separation_um": separation,
            "ring_radius_um": float(cross["ring_radius_um"]),
            "wavelength_nm": 1550.0,
        },
        "single_guide": {
            "effective_index_1545_1550_1555": sampled_modes,
            "effective_index_1550": float(n_eff),
            "group_index_1550": float(group_index),
            "te_fraction_1550": float(sampled_te_fraction[1]),
            "material_index_1550": {
                "sin": float(n_core_1550),
                "sio2": float(n_oxide_1550),
            },
            "ring_fsr_ghz": float(
                299_792_458.0
                / (group_index * 2.0 * np.pi * float(cross["ring_radius_um"]) * 1e-6)
                / 1e9
            ),
        },
        "bent_single_guide": {
            "bend_radius_um": float(cross["ring_radius_um"]),
            "straight_neff": straight_neff,
            "bent_neff_real": bent_neff,
            "bent_neff_imag": bent_neff_imag,
            "delta_neff_bent_minus_straight": bent_neff - straight_neff,
            "scope": (
                "FEMWELL's effective-curvature formulation for a single bent guide; "
                "does not model adjacent curved rings or the bus-ring coupling region."
            ),
        },
        "straight_parallel_pair": {
            "pair_neff_1550": pair_neff,
            "te_fractions": pair_te_fractions,
            "delta_neff_two_te_supermodes": float(delta_neff),
            "spatial_coupling_coefficient_per_m": float(spatial_coupling_per_m),
            "half_transfer_length_3db_um_approx": float(transfer_3db_um),
            "full_transfer_length_um_approx": float(transfer_full_um),
            "scope": (
                "Full-vector straight parallel-guide supermodes only. This is not a "
                "temporal coupling rate for the bent ring-ring or bus-ring device; the "
                "finite interaction length and opposing ring curvatures are not solved."
            ),
        },
        "limitations": [
            "2-D cross-sectional full-vector FEM, not a 3-D FDTD/FEM propagation simulation.",
            "The oxide-only outer domain omits the finite 3 um BOX-to-silicon substrate boundary; perform domain/substrate convergence.",
            "No metal heater/contact absorption, sidewall roughness, process bias or fabrication disorder.",
            "The straight pair does not represent finite curved ring-ring or bus-ring coupling.",
            "The 80 um single-guide curvature estimate is not a full eight-ring resonator calculation.",
            "Thermo-optic and thermal transport data remain literature screening assumptions.",
        ],
    }


def main() -> int:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    result = run(config["optical"])
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
