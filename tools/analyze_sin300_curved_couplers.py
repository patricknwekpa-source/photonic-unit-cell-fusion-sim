#!/usr/bin/env python3
"""Screen finite-curvature SiN300 coupler gaps using local full-vector supermodes.

This integrates a position-dependent coupling coefficient derived from straight
parallel-guide FEM supermode splits at each local gap. It is an adiabatic,
lossless coupled-mode screen, NOT a full 3-D curved-coupler FDTD/FEM solution.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
MATERIALS_PATH = ROOT / "config" / "sin300_material_properties.yaml"
SCREEN_PATH = ROOT / "config" / "sin300_curved_coupler_screen.yaml"
OPTICAL_REPORT_PATH = ROOT / "results" / "sin300_full_vector_fem_screen.json"
OUTPUT_PATH = ROOT / "results" / "sin300_curved_coupler_screen.json"
SPEED_OF_LIGHT_M_S = 299_792_458.0


def curved_gap_um(y_um: np.ndarray, radius_um: float, edge_gap_um: float, kind: str) -> np.ndarray:
    """Exact local separation of circular arcs near the common tangent point."""
    y = np.asarray(y_um, dtype=float)
    if radius_um <= 0.0 or edge_gap_um <= 0.0:
        raise ValueError("Radius and edge gap must be positive.")
    if np.any(np.abs(y) >= radius_um):
        raise ValueError("Local tangent-coordinate samples must satisfy |y| < radius.")
    sagitta = radius_um - np.sqrt(radius_um**2 - y**2)
    if kind == "ring_ring":
        return edge_gap_um + 2.0 * sagitta
    if kind == "bus_ring":
        return edge_gap_um + sagitta
    raise ValueError(f"Unsupported coupler geometry: {kind!r}")


def cutoff_y_um(radius_um: float, edge_gap_um: float, max_gap_um: float, kind: str) -> float:
    """Return |y| at which the local edge gap reaches the largest FEM sample."""
    if max_gap_um <= edge_gap_um:
        raise ValueError("Maximum sampled gap must exceed the nominal edge gap.")
    sagitta = (max_gap_um - edge_gap_um) / (2.0 if kind == "ring_ring" else 1.0)
    radial_coordinate = radius_um - sagitta
    if radial_coordinate <= 0.0:
        return radius_um * (1.0 - 1.0e-9)
    return float(math.sqrt(radius_um**2 - radial_coordinate**2))


def local_supermode_samples(
    optical: dict[str, Any],
    baseline_report: dict[str, Any],
    sample_gaps_um: list[float],
    wavelength_um: float,
) -> list[dict[str, Any]]:
    """Use the existing 0.5 um FEM split and solve the remaining local gaps."""
    import solve_sin300_full_vector_modes as optical_solver

    width_um = float(optical["cross_section"]["core_width_um"])
    baseline_gap = float(optical["cross_section"]["edge_gap_um"])
    if not math.isclose(baseline_gap, sample_gaps_um[0], abs_tol=1.0e-9):
        raise ValueError("The first local gap sample must match the baseline FEM report.")
    baseline_pair = baseline_report["straight_parallel_pair"]
    baseline_neff = [float(v) for v in baseline_pair["pair_neff_1550"]]
    if len(baseline_neff) != 2:
        raise ValueError("Baseline full-vector report must contain two TE supermodes.")
    samples: list[dict[str, Any]] = [
        {
            "edge_gap_um": baseline_gap,
            "guide_center_separation_um": width_um + baseline_gap,
            "pair_neff": baseline_neff,
            "delta_neff": float(baseline_pair["delta_neff_two_te_supermodes"]),
            "te_fractions": [float(v) for v in baseline_pair["te_fractions"]],
            "node_count": int(baseline_report["solver"]["mesh"]["pair_node_count"]),
            "source": "existing_pinned_full_vector_fem_screen",
        }
    ]

    for gap_um in sample_gaps_um[1:]:
        separation_um = width_um + float(gap_um)
        basis, node_count = optical_solver._mesh_and_basis(
            [-separation_um / 2.0, separation_um / 2.0], optical
        )
        modes, _, _ = optical_solver._solve_modes(
            basis, optical, wavelength_um, mode_count=6
        )
        selected = optical_solver._te_modes(modes, 2)
        pair_neff = sorted(
            [float(np.real(mode.n_eff)) for mode in selected], reverse=True
        )
        te_fractions = [
            float(np.real(mode.te_fraction))
            for mode in sorted(selected, key=lambda mode: float(np.real(mode.n_eff)), reverse=True)
        ]
        delta_neff = pair_neff[0] - pair_neff[1]
        if not all(math.isfinite(v) for v in [*pair_neff, *te_fractions, delta_neff]):
            raise RuntimeError(f"Non-finite supermode result at edge gap {gap_um} um.")
        if delta_neff <= 0.0:
            raise RuntimeError(f"Non-positive TE supermode splitting at edge gap {gap_um} um.")
        samples.append(
            {
                "edge_gap_um": float(gap_um),
                "guide_center_separation_um": float(separation_um),
                "pair_neff": pair_neff,
                "delta_neff": float(delta_neff),
                "te_fractions": te_fractions,
                "node_count": int(node_count),
                "source": "femwell_full_vector_2d_local_straight_pair",
            }
        )

    return samples


def integrate_finite_coupler(
    samples: list[dict[str, Any]],
    *,
    radius_um: float,
    edge_gap_um: float,
    wavelength_nm: float,
    integration_points: int,
    kind: str,
    monotonic_relative_tolerance: float,
    acceptable_tail_upper_bound_fraction: float,
) -> dict[str, Any]:
    gaps = np.asarray([float(item["edge_gap_um"]) for item in samples], dtype=float)
    delta = np.asarray([float(item["delta_neff"]) for item in samples], dtype=float)
    if len(gaps) < 3 or np.any(np.diff(gaps) <= 0.0):
        raise ValueError("At least three strictly increasing local gap samples are required.")
    if np.any(delta <= 0.0) or not np.all(np.isfinite(delta)):
        raise ValueError("All sampled supermode splits must be finite and positive.")

    relative_steps = np.diff(delta) / delta[:-1]
    monotonic = bool(np.all(relative_steps <= float(monotonic_relative_tolerance)))
    lambda_m = float(wavelength_nm) * 1.0e-9
    kappa_per_m = np.pi * delta / lambda_m
    max_gap_um = float(gaps[-1])
    y_cut_um = cutoff_y_um(radius_um, edge_gap_um, max_gap_um, kind)
    y_um = np.linspace(-y_cut_um, y_cut_um, int(integration_points))
    local_gaps = curved_gap_um(y_um, radius_um, edge_gap_um, kind)
    local_kappa = np.interp(local_gaps, gaps, kappa_per_m, left=kappa_per_m[0], right=0.0)
    theta_rad = float(np.trapezoid(local_kappa, y_um * 1.0e-6))
    peak_kappa = float(kappa_per_m[0])
    tail_kappa = float(kappa_per_m[-1])
    unmodelled_half_arc_um = max(0.0, radius_um - y_cut_um)
    tail_upper_bound_rad = float(2.0 * unmodelled_half_arc_um * 1.0e-6 * tail_kappa)
    tail_fraction = float(
        tail_upper_bound_rad / (abs(theta_rad) + tail_upper_bound_rad)
        if abs(theta_rad) + tail_upper_bound_rad > 0.0
        else 1.0
    )
    effective_interaction_length_um = float(theta_rad / peak_kappa * 1.0e6)
    average_kappa_per_m = float(theta_rad / (2.0 * y_cut_um * 1.0e-6))
    ideal_lossless_cross_power = float(math.sin(theta_rad) ** 2)
    passes_tail = tail_fraction <= float(acceptable_tail_upper_bound_fraction)
    status = (
        "LOCAL_SUPERMODE_CURVED_GAP_SCREEN_PASS"
        if monotonic and passes_tail
        else "REVIEW_LOCAL_SUPERMODE_CURVED_GAP_SCREEN"
    )
    return {
        "status": status,
        "geometry": kind,
        "nominal_edge_gap_um": float(edge_gap_um),
        "ring_radius_um": float(radius_um),
        "maximum_fem_gap_um": max_gap_um,
        "integration_half_length_um": float(y_cut_um),
        "integration_points": int(integration_points),
        "monotonic_relative_tolerance": float(monotonic_relative_tolerance),
        "acceptable_tail_upper_bound_fraction": float(acceptable_tail_upper_bound_fraction),
        "coupling_phase_integral_rad": theta_rad,
        "peak_local_coupling_coefficient_per_m": peak_kappa,
        "mean_coupling_coefficient_over_integral_window_per_m": average_kappa_per_m,
        "effective_interaction_length_um": effective_interaction_length_um,
        "ideal_lossless_cross_power_fraction": ideal_lossless_cross_power,
        "tail_upper_bound_rad_conditional_on_monotonic_decay": tail_upper_bound_rad,
        "tail_upper_bound_fraction_conditional_on_monotonic_decay": tail_fraction,
        "local_supermode_split_monotonic_with_configured_tolerance": monotonic,
        "tail_bound_within_configured_fraction": passes_tail,
        "interpretation": (
            "Adiabatic local-supermode, lossless two-guide coupled-mode screen. "
            "Cross power is sin^2(integral(kappa ds)); it is not a full 3-D curved-coupler S-matrix."
        ),
    }


def build_report() -> dict[str, Any]:
    screen = yaml.safe_load(SCREEN_PATH.read_text(encoding="utf-8"))["screen"]
    materials = yaml.safe_load(MATERIALS_PATH.read_text(encoding="utf-8"))
    optical = materials["optical"]
    baseline_report = json.loads(OPTICAL_REPORT_PATH.read_text(encoding="utf-8"))
    cfg_arch = yaml.safe_load((ROOT / "config" / "open_pdk_architecture.yaml").read_text(encoding="utf-8"))["architecture"]
    geometry = cfg_arch["optical_geometry"]
    radius = float(screen["radius_um"])
    width = float(screen["waveguide_width_um"])
    edge_gap = float(screen["edge_gap_um"])
    wavelength_nm = float(screen["wavelength_nm"])
    if (
        not math.isclose(radius, float(geometry["ring_centerline_radius_um"]), abs_tol=1e-9)
        or not math.isclose(width, float(geometry["waveguide_width_um"]), abs_tol=1e-9)
        or not math.isclose(edge_gap, float(geometry["ring_to_ring_edge_gap_um"]), abs_tol=1e-9)
    ):
        raise ValueError("Curved-coupler screen parameters disagree with the pinned architecture geometry.")
    if not math.isclose(float(geometry["bus_to_end_ring_edge_gap_um"]), edge_gap, abs_tol=1e-9):
        raise ValueError("This initial screen assumes equal ring-ring and bus-ring nominal gaps.")
    if not math.isclose(float(baseline_report["cross_section"]["wavelength_nm"]), wavelength_nm, abs_tol=1e-9):
        raise ValueError("Full-vector baseline wavelength does not match curved-coupler screen.")
    gap_samples = [float(v) for v in screen["local_supermode_gap_samples_um"]]
    if gap_samples[0] != edge_gap or gap_samples[-1] != float(screen["maximum_gap_for_integral_um"]):
        raise ValueError("Local supermode gap samples must begin at the nominal gap and end at the integral cutoff.")
    if width != float(optical["cross_section"]["core_width_um"]):
        raise ValueError("Curved-coupler width differs from the full-vector optical cross-section.")
    sample_data = local_supermode_samples(optical, baseline_report, gap_samples, wavelength_nm * 1.0e-3)
    if len(sample_data) != len(gap_samples):
        raise RuntimeError("Incomplete local supermode gap sweep.")

    results = {
        kind: integrate_finite_coupler(
            sample_data,
            radius_um=radius,
            edge_gap_um=edge_gap,
            wavelength_nm=wavelength_nm,
            integration_points=int(screen["integration_points"]),
            kind=kind,
            monotonic_relative_tolerance=float(screen["monotonic_relative_tolerance"]),
            acceptable_tail_upper_bound_fraction=float(screen["acceptable_tail_upper_bound_fraction"]),
        )
        for kind in ("ring_ring", "bus_ring")
    }
    all_pass = all(item["status"] == "LOCAL_SUPERMODE_CURVED_GAP_SCREEN_PASS" for item in results.values())
    return {
        "status": "LOCAL_SUPERMODE_CURVED_COUPLER_SCREEN_COMPLETE" if all_pass else "REVIEW_LOCAL_SUPERMODE_CURVED_COUPLER_SCREEN",
        "fabrication_ready": False,
        "full_3d_curved_coupler_validated": False,
        "solver": {
            "name": "FEMWELL full-vector 2-D local straight-pair supermodes + adiabatic coupled-mode integration",
            "femwell_commit": "be2c54763f6215757fd2dac543c9385a82ca5b26",
            "wavelength_nm": wavelength_nm,
            "core_width_um": width,
            "core_height_um": float(optical["cross_section"]["core_height_um"]),
            "radius_um": radius,
            "nominal_edge_gap_um": edge_gap,
            "local_supermode_gap_samples_um": gap_samples,
        },
        "local_supermode_samples": sample_data,
        "finite_interaction_screens": results,
        "assumptions": screen["assumptions"],
        "excluded_physics": screen["excluded_physics"],
        "qualification_blockers": [
            "This is an adiabatic local-supermode approximation, not a full 3-D Maxwell solution of the curved coupler geometry.",
            "The straight local cross-sections do not include curvature-induced mode deformation, bend radiation, reflections or backscattering.",
            "The two-guide model assumes identical TE guides and zero local phase mismatch.",
            "No metal heater/contact absorption, process disorder, sidewall roughness or fabrication bias is included.",
            "A full-wave curved-coupler S-matrix or measured test-coupon result is still required before inserting a coupling rate into the CROW SAX model.",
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
