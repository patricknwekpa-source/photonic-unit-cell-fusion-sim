"""SAX model of a coupled-ring slow-light buffer inside an MZI.

The CROW is represented by a nearest-neighbor temporal coupled-mode model.
SAX treats that model as a reciprocal two-port S-parameter component and
assembles it with two directional couplers and a reference waveguide.

The defaults are illustrative design inputs, not measured device parameters.
Review the PARAMS dictionary before using results as a physical prediction.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Callable

import jax

jax.config.update("jax_enable_x64", True)

import jax.numpy as jnp
import matplotlib.pyplot as plt
import numpy as np
import sax

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from config.project_status import load_baseline, print_status, status_report

PARAMS: dict[str, Any] = load_baseline(PROJECT_ROOT)["crow_circuit"]

SPEED_OF_LIGHT_M_S = 299_792_458.0


def crow_two_port(
    wl: jnp.ndarray = 1550.0e-9,
    ring_radius_m: float = PARAMS["physical"]["ring_radius_m"],
    ring_count: int = PARAMS["physical"]["ring_count"],
    effective_index: float = PARAMS["physical"]["effective_index"],
    unloaded_group_index: float = PARAMS["physical"]["unloaded_group_index"],
    ring_to_ring_field_coupling: float = PARAMS["physical"][
        "ring_to_ring_field_coupling"
    ],
    bus_to_end_ring_power_coupling: float = PARAMS["physical"][
        "bus_to_end_ring_power_coupling"
    ],
    sin_waveguide_loss_db_per_m: float = PARAMS["physical"][
        "sin_waveguide_loss_db_per_m"
    ],
    reference_wavelength_m: float = PARAMS["physical"][
        "reference_wavelength_m"
    ],
) -> dict[tuple[str, str], jnp.ndarray]:
    """Return reciprocal CROW S-parameters from a coupled-mode chain.

    Each ring has the same resonance at the reference wavelength. The end
    rings couple to the input/output buses; adjacent rings couple at rate
    J = kappa_field / round_trip_time. Intrinsic loss is converted from dB/m
    to an energy-decay rate.
    """
    wl = jnp.asarray(wl, dtype=jnp.float64)
    scalar_wavelength = wl.ndim == 0
    wl = jnp.atleast_1d(wl)
    circumference_m = 2.0 * jnp.pi * ring_radius_m
    round_trip_time_s = (
        unloaded_group_index * circumference_m / SPEED_OF_LIGHT_M_S
    )
    angular_frequency = 2.0 * jnp.pi * SPEED_OF_LIGHT_M_S / wl
    mode_number = jnp.rint(
        effective_index * circumference_m / reference_wavelength_m
    )
    resonance_wavelength_m = effective_index * circumference_m / mode_number
    resonance_angular_frequency = (
        2.0 * jnp.pi * SPEED_OF_LIGHT_M_S / resonance_wavelength_m
    )
    detuning = angular_frequency - resonance_angular_frequency

    ring_to_ring_rate = ring_to_ring_field_coupling / round_trip_time_s
    bus_coupling_rate = (
        -jnp.log1p(-bus_to_end_ring_power_coupling) / round_trip_time_s
    )
    round_trip_power_loss = 1.0 - 10.0 ** (
        -sin_waveguide_loss_db_per_m * circumference_m / 10.0
    )
    intrinsic_loss_rate = -jnp.log1p(-round_trip_power_loss) / round_trip_time_s

    matrix = jnp.zeros(
        (wl.size, ring_count, ring_count), dtype=jnp.complex128
    )
    indices = jnp.arange(ring_count)
    endpoint = jnp.zeros((ring_count,), dtype=jnp.float64)
    endpoint = endpoint.at[0].add(1.0)
    endpoint = endpoint.at[-1].add(1.0)
    diagonal = (
        0.5 * intrinsic_loss_rate
        + 0.5 * bus_coupling_rate * endpoint[None, :]
        - 1j * detuning[:, None]
    )
    matrix = matrix.at[:, indices, indices].set(diagonal)

    if ring_count > 1:
        links = jnp.arange(ring_count - 1)
        matrix = matrix.at[:, links, links + 1].set(1j * ring_to_ring_rate)
        matrix = matrix.at[:, links + 1, links].set(1j * ring_to_ring_rate)

    drive = jnp.zeros((wl.size, ring_count), dtype=jnp.complex128)
    drive = drive.at[:, 0].set(jnp.sqrt(bus_coupling_rate))
    ring_amplitudes = jnp.linalg.solve(matrix, drive[..., None])[..., 0]
    transmission = -jnp.sqrt(bus_coupling_rate) * ring_amplitudes[:, -1]
    if scalar_wavelength:
        transmission = transmission[0]

    return sax.reciprocal({("in0", "out0"): transmission})


def directional_coupler(
    wl: jnp.ndarray = 1550.0e-9, coupling: float = 0.5
) -> dict[tuple[str, str], jnp.ndarray]:
    """Return an ideal, lossless four-port directional coupler."""
    del wl  # The ideal coupler is wavelength independent in this model.
    through = jnp.sqrt(1.0 - coupling)
    cross = 1j * jnp.sqrt(coupling)
    return sax.reciprocal(
        {
            ("in0", "out0"): through,
            ("in0", "out1"): cross,
            ("in1", "out0"): cross,
            ("in1", "out1"): through,
        }
    )


def reference_waveguide(
    wl: jnp.ndarray = 1550.0e-9,
    length_m: float = 1.0e-3,
    effective_index: float = PARAMS["physical"]["effective_index"],
    group_index: float = PARAMS["physical"]["unloaded_group_index"],
    reference_wavelength_m: float = PARAMS["physical"][
        "reference_wavelength_m"
    ],
    sin_waveguide_loss_db_per_m: float = PARAMS["physical"][
        "sin_waveguide_loss_db_per_m"
    ],
) -> dict[tuple[str, str], jnp.ndarray]:
    """Return a reciprocal straight-waveguide S-parameter model."""
    effective_index_vs_wavelength = effective_index + (
        (effective_index - group_index)
        * (wl - reference_wavelength_m)
        / reference_wavelength_m
    )
    phase = 2.0 * jnp.pi * effective_index_vs_wavelength * length_m / wl
    amplitude = 10.0 ** (-sin_waveguide_loss_db_per_m * length_m / 20.0)
    transmission = amplitude * jnp.exp(1j * phase)
    return sax.reciprocal({("in0", "out0"): transmission})


def build_mzi(
    upper_arm_model: Callable[..., Any],
    lower_arm_model: Callable[..., Any],
) -> Callable[..., Any]:
    """Assemble a two-arm MZI from SAX-compatible component models."""
    mzi, _ = sax.circuit(
        netlist={
            "instances": {
                "input_coupler": directional_coupler,
                "upper": upper_arm_model,
                "lower": lower_arm_model,
                "output_coupler": directional_coupler,
            },
            "connections": {
                "input_coupler,out0": "upper,in0",
                "upper,out0": "output_coupler,in0",
                "input_coupler,out1": "lower,in0",
                "lower,out0": "output_coupler,in1",
            },
            "ports": {
                "in0": "input_coupler,in0",
                "in1": "input_coupler,in1",
                "out0": "output_coupler,out0",
                "out1": "output_coupler,out1",
            },
        }
    )
    return mzi


def evaluate_sweep() -> dict[str, Any]:
    """Evaluate both MZI stages and the CROW; save plot and JSON summary."""
    physical = PARAMS["physical"]
    sweep = PARAMS["sweep"]
    outputs = PARAMS["outputs"]

    wavelengths_m = np.linspace(
        float(sweep["wavelength_start_m"]),
        float(sweep["wavelength_stop_m"]),
        int(sweep["wavelength_points"]),
    )
    wavelength_jax = jnp.asarray(wavelengths_m)
    ring_count = int(physical["ring_count"])
    circumference_m = 2.0 * np.pi * float(physical["ring_radius_m"])
    crow_physical_length_m = ring_count * circumference_m
    resonance_mode_number = round(
        float(physical["effective_index"])
        * circumference_m
        / float(physical["reference_wavelength_m"])
    )
    resonance_wavelength_m = (
        float(physical["effective_index"])
        * circumference_m
        / resonance_mode_number
    )
    crow_mzi_reference_arm_length_m = (
        crow_physical_length_m
        + float(physical["crow_mzi_extra_arm_length_m"])
    )
    source_mzi_path_difference_m = (
        SPEED_OF_LIGHT_M_S
        * float(physical["time_bin_separation_s"])
        / float(physical["unloaded_group_index"])
    )
    source_mzi_guide_path_difference_m = (
        SPEED_OF_LIGHT_M_S
        * float(physical["time_bin_separation_s"])
        / float(physical["effective_index"])
    )
    source_mzi_short_arm_length_m = float(
        physical["source_mzi_short_arm_length_m"]
    )
    source_mzi_long_arm_length_m = (
        source_mzi_short_arm_length_m + source_mzi_path_difference_m
    )
    source_mzi_wavelengths_m = np.linspace(
        float(physical["reference_wavelength_m"])
        - float(sweep["source_mzi_zoom_half_span_m"]),
        float(physical["reference_wavelength_m"])
        + float(sweep["source_mzi_zoom_half_span_m"]),
        int(sweep["source_mzi_zoom_points"]),
    )

    crow_settings = {
        "ring_radius_m": float(physical["ring_radius_m"]),
        "ring_count": ring_count,
        "effective_index": float(physical["effective_index"]),
        "unloaded_group_index": float(physical["unloaded_group_index"]),
        "ring_to_ring_field_coupling": float(
            physical["ring_to_ring_field_coupling"]
        ),
        "bus_to_end_ring_power_coupling": float(
            physical["bus_to_end_ring_power_coupling"]
        ),
        "sin_waveguide_loss_db_per_m": float(
            physical["sin_waveguide_loss_db_per_m"]
        ),
        "reference_wavelength_m": float(physical["reference_wavelength_m"]),
    }
    crow_model = crow_two_port(wavelength_jax, **crow_settings)
    crow_transmission = np.asarray(crow_model[("in0", "out0")])

    mzi_splitter = float(physical["mzi_splitter_power_coupling"])
    reference_waveguide_settings = {
        "effective_index": float(physical["effective_index"]),
        "group_index": float(physical["unloaded_group_index"]),
        "reference_wavelength_m": float(physical["reference_wavelength_m"]),
        "sin_waveguide_loss_db_per_m": float(
            physical["sin_waveguide_loss_db_per_m"]
        ),
    }

    crow_mzi_model = build_mzi(crow_two_port, reference_waveguide)
    crow_mzi_result = crow_mzi_model(
        wl=wavelength_jax,
        input_coupler={"coupling": mzi_splitter},
        upper=crow_settings,
        lower={
            "length_m": crow_mzi_reference_arm_length_m,
            **reference_waveguide_settings,
        },
        output_coupler={"coupling": mzi_splitter},
    )
    crow_mzi_transmission = np.asarray(crow_mzi_result[("in0", "out0")])

    source_mzi_model = build_mzi(reference_waveguide, reference_waveguide)
    source_mzi_result = source_mzi_model(
        wl=jnp.asarray(source_mzi_wavelengths_m),
        input_coupler={"coupling": mzi_splitter},
        upper={
            "length_m": source_mzi_short_arm_length_m,
            **reference_waveguide_settings,
        },
        lower={
            "length_m": source_mzi_long_arm_length_m,
            **reference_waveguide_settings,
        },
        output_coupler={"coupling": mzi_splitter},
    )
    source_mzi_transmission = np.asarray(
        source_mzi_result[("in0", "out0")]
    )

    crow_power_transmission = np.abs(crow_transmission) ** 2
    crow_mzi_power_transmission = np.abs(crow_mzi_transmission) ** 2
    source_mzi_power_transmission = np.abs(source_mzi_transmission) ** 2

    if not all(
        np.all(np.isfinite(values))
        for values in (
            crow_power_transmission,
            crow_mzi_power_transmission,
            source_mzi_power_transmission,
        )
    ):
        raise RuntimeError("The SAX/JAX sweep produced non-finite transmission values.")
    if max(
        np.max(crow_power_transmission),
        np.max(crow_mzi_power_transmission),
        np.max(source_mzi_power_transmission),
    ) > 1.0 + 1e-6:
        raise RuntimeError(
            "A passive modeled stage exceeds unity transmission; check normalization."
        )

    group_index, beta2_s2_per_m = derive_dispersion(
        wavelengths_m,
        crow_transmission,
        crow_physical_length_m,
    )
    beta2_ps2_per_km = beta2_s2_per_m * 1.0e27
    valid_band = (
        crow_power_transmission
        >= float(physical["group_index_transmission_threshold"])
    )
    if not np.any(valid_band):
        raise RuntimeError(
            "No wavelength meets the transmission threshold for dispersion metrics."
        )

    peak_index = np.flatnonzero(valid_band)[
        np.argmax(group_index[valid_band])
    ]
    dispersion_indices = np.flatnonzero(valid_band)
    beta2_min_index = dispersion_indices[
        np.argmin(beta2_ps2_per_km[valid_band])
    ]
    beta2_max_index = dispersion_indices[
        np.argmax(beta2_ps2_per_km[valid_band])
    ]

    results_directory = PROJECT_ROOT / "results" / "03_crow_circuit"
    results_directory.mkdir(parents=True, exist_ok=True)
    plot_path = results_directory / str(outputs["plot"])
    summary_path = results_directory / str(outputs["summary"])
    save_plot(
        plot_path,
        wavelengths_m,
        crow_power_transmission,
        crow_mzi_power_transmission,
        source_mzi_wavelengths_m,
        source_mzi_power_transmission,
        group_index,
        beta2_ps2_per_km,
        valid_band,
    )

    result: dict[str, Any] = {
        "model": {
            "description": (
                "A nearest-neighbor coupled-mode CROW represented as a "
                "reciprocal SAX two-port, plus separate SAX models of the "
                "CROW-characterization and source time-bin MZIs."
            ),
            "assumptions": [
                "All rings have the same resonance at the reference wavelength.",
                "Adjacent-ring coupling is weak and J = field_coupling / round_trip_time.",
                "End-ring bus coupling is represented by an external energy-decay rate.",
                "The MZI directional couplers are ideal and wavelength independent.",
                "The effective index has a local linear wavelength dependence fixed by the unloaded group index.",
                "The source-MZI path difference uses group index so its modeled group delay equals tau_el.",
                "The architecture guide's c * tau_el / neff path-length estimate and its group-delay implication are also reported.",
                "Recommended design values are assumptions, not measured device parameters or values specified by the guide.",
                "The passive CROW and MZI paths use Si3N4; no TFLN propagation section is modeled.",
                "Group index and beta2 use unwrapped CROW transmission phase divided by N ring circumferences.",
                "Dispersion bounds and peak group index are restricted to wavelengths above the transmission threshold.",
            ],
        },
        "inputs": PARAMS,
        "derived_parameters": {
            "ring_circumference_m": circumference_m,
            "crow_physical_length_m": crow_physical_length_m,
            "crow_mzi_reference_arm_length_m": crow_mzi_reference_arm_length_m,
            "ring_resonance_mode_number": resonance_mode_number,
            "ring_resonance_wavelength_m": resonance_wavelength_m,
            "source_mzi_path_difference_m": source_mzi_path_difference_m,
            "source_mzi_path_difference_from_guide_neff_m": (
                source_mzi_guide_path_difference_m
            ),
            "source_mzi_short_arm_length_m": source_mzi_short_arm_length_m,
            "source_mzi_long_arm_length_m": source_mzi_long_arm_length_m,
            "source_mzi_group_delay_s": (
                float(physical["unloaded_group_index"])
                * source_mzi_path_difference_m
                / SPEED_OF_LIGHT_M_S
            ),
            "guide_neff_path_implied_group_delay_s": (
                float(physical["unloaded_group_index"])
                * source_mzi_guide_path_difference_m
                / SPEED_OF_LIGHT_M_S
            ),
            "guide_neff_path_nominal_delay_s": (
                float(physical["effective_index"])
                * source_mzi_guide_path_difference_m
                / SPEED_OF_LIGHT_M_S
            ),
            "source_mzi_estimated_fsr_nm": (
                float(physical["reference_wavelength_m"]) ** 2
                / (
                    float(physical["unloaded_group_index"])
                    * source_mzi_path_difference_m
                )
                * 1.0e9
            ),
            "ring_to_ring_coupling_power_fraction": (
                float(physical["ring_to_ring_field_coupling"]) ** 2
            ),
        },
        "metrics": {
            "peak_group_index": {
                "value": float(group_index[peak_index]),
                "wavelength_nm": float(wavelengths_m[peak_index] * 1e9),
                "crow_power_transmission": float(
                    crow_power_transmission[peak_index]
                ),
            },
            "beta2_bounds_ps2_per_km": {
                "minimum": float(beta2_ps2_per_km[beta2_min_index]),
                "minimum_wavelength_nm": float(
                    wavelengths_m[beta2_min_index] * 1e9
                ),
                "maximum": float(beta2_ps2_per_km[beta2_max_index]),
                "maximum_wavelength_nm": float(
                    wavelengths_m[beta2_max_index] * 1e9
                ),
                "transmission_threshold": float(
                    physical["group_index_transmission_threshold"]
                ),
            },
            "crow_transmission_range": {
                "minimum": float(np.min(crow_power_transmission)),
                "maximum": float(np.max(crow_power_transmission)),
            },
            "source_mzi_local_zoom_transmission_range": {
                "minimum": float(np.min(source_mzi_power_transmission)),
                "maximum": float(np.max(source_mzi_power_transmission)),
                "wavelength_start_nm": float(source_mzi_wavelengths_m[0] * 1e9),
                "wavelength_stop_nm": float(source_mzi_wavelengths_m[-1] * 1e9),
            },
        },
        "status": status_report(
            [
                "SAX/JAX sweep completed with finite, passive transmission values.",
                "The modeled source-MZI group-delay calculation matches the configured "
                "time-bin separation by construction.",
            ],
            [
                "No verified group-index, beta2, propagation-loss, or coupler acceptance "
                "limits are configured; model values are not device qualification.",
                "The alternate c*tau/n_eff arm-length estimate implies 2.167 ns under "
                "the assumed n_g=1.95, rather than the configured 2.000 ns; the "
                "n_g-based path is the one used in this model.",
            ],
            [
                "Ring radius, coupling, group index, and SiN loss are unvalidated inputs; "
                "ideal wavelength-independent MZI couplers are assumed.",
                "No TFLN propagation section or TFLN loss is modeled.",
                "alpha_eff approximately alpha_0 * S is not calculated; slow-light loss "
                "scaling and fabrication disorder are absent.",
                "beta2 is differentiated from modeled transmission phase and may be "
                "sensitive to finite sweep range, phase behavior, and threshold selection.",
                "No measured cross-section, GDS, or material-dispersion input is present.",
            ],
        ),
        "artifacts": {
            "plot": plot_path.relative_to(PROJECT_ROOT).as_posix(),
            "summary": summary_path.relative_to(PROJECT_ROOT).as_posix(),
        },
    }
    summary_path.write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print_summary(result)
    return result


def derive_dispersion(
    wavelengths_m: np.ndarray,
    transmission: np.ndarray,
    propagation_length_m: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Derive group index and beta2 from the unwrapped CROW transmission phase."""
    angular_frequency = 2.0 * np.pi * SPEED_OF_LIGHT_M_S / wavelengths_m
    frequency_order = np.argsort(angular_frequency)
    phase = np.unwrap(np.angle(transmission[frequency_order]))
    beta = phase / propagation_length_m
    omega_sorted = angular_frequency[frequency_order]

    beta1 = np.gradient(beta, omega_sorted, edge_order=2)
    beta2 = np.gradient(beta1, omega_sorted, edge_order=2)
    group_index_sorted = SPEED_OF_LIGHT_M_S * beta1

    wavelength_order = np.argsort(wavelengths_m[frequency_order])
    inverse_order = np.empty_like(wavelength_order)
    inverse_order[wavelength_order] = np.arange(len(wavelength_order))
    return (
        group_index_sorted[inverse_order],
        beta2[inverse_order],
    )


def save_plot(
    path: Path,
    wavelengths_m: np.ndarray,
    crow_transmission: np.ndarray,
    crow_mzi_transmission: np.ndarray,
    source_mzi_wavelengths_m: np.ndarray,
    source_mzi_transmission: np.ndarray,
    group_index: np.ndarray,
    beta2_ps2_per_km: np.ndarray,
    valid_band: np.ndarray,
) -> None:
    """Write a publication-style transmission, group-index, and beta2 figure."""
    wavelength_nm = wavelengths_m * 1e9
    source_mzi_wavelength_offset_pm = (
        source_mzi_wavelengths_m
        - float(PARAMS["physical"]["reference_wavelength_m"])
    ) * 1e12
    visible_group_index = np.where(valid_band, group_index, np.nan)
    visible_beta2 = np.where(valid_band, beta2_ps2_per_km, np.nan)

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
    figure, axes = plt.subplots(
        4, 1, figsize=(7.4, 10.0), constrained_layout=True
    )

    axes[0].plot(wavelength_nm, crow_transmission, label="CROW", linewidth=1.6)
    axes[0].plot(
        wavelength_nm,
        crow_mzi_transmission,
        label="CROW-characterization MZI",
        linewidth=1.2,
        alpha=0.85,
    )
    axes[0].set_ylabel("Power transmission")
    axes[0].set_ylim(0.0, 1.05)
    axes[0].legend(
        frameon=True,
        framealpha=0.9,
        ncol=1,
        loc="lower left",
    )
    axes[0].set_title("1550 nm coupled-resonator slow-light buffer")

    axes[1].plot(
        source_mzi_wavelength_offset_pm,
        source_mzi_transmission,
        color="tab:purple",
        linewidth=1.2,
    )
    axes[1].set_ylabel("Power transmission")
    axes[1].set_ylim(0.0, 1.05)
    axes[1].set_xlabel("Wavelength offset from 1550 nm (pm)")
    axes[1].set_title(
        "Source time-bin MZI (local spectral zoom; "
        + rf"$\Delta L={PARAMS['physical']['time_bin_separation_s'] * SPEED_OF_LIGHT_M_S / PARAMS['physical']['unloaded_group_index']:.3f}$ m)"
    )

    axes[2].plot(
        wavelength_nm,
        visible_group_index,
        color="tab:orange",
        linewidth=1.5,
        label="CROW effective group index",
    )
    axes[2].axhline(
        float(PARAMS["physical"]["unloaded_group_index"]),
        color="0.35",
        linestyle="--",
        linewidth=1.0,
        label="Unloaded waveguide",
    )
    axes[2].set_ylabel(r"Group index $n_g$")
    axes[2].legend(frameon=False)

    axes[3].plot(
        wavelength_nm,
        visible_beta2,
        color="tab:green",
        linewidth=1.4,
    )
    axes[3].axhline(0.0, color="0.35", linewidth=0.8)
    axes[3].set_ylabel(r"$\beta_2$ (ps$^2$/km)")
    axes[3].set_xlabel("Wavelength (nm)")
    axes[0].set_xlim(
        float(PARAMS["sweep"]["wavelength_start_m"]) * 1e9,
        float(PARAMS["sweep"]["wavelength_stop_m"]) * 1e9,
    )
    axes[2].set_xlim(
        float(PARAMS["sweep"]["wavelength_start_m"]) * 1e9,
        float(PARAMS["sweep"]["wavelength_stop_m"]) * 1e9,
    )
    axes[3].set_xlim(
        float(PARAMS["sweep"]["wavelength_start_m"]) * 1e9,
        float(PARAMS["sweep"]["wavelength_stop_m"]) * 1e9,
    )
    axes[1].set_xlim(
        source_mzi_wavelength_offset_pm[0],
        source_mzi_wavelength_offset_pm[-1],
    )

    for axis in axes:
        axis.grid(True, linestyle=":", linewidth=0.7, alpha=0.65)

    figure.savefig(
        path,
        dpi=int(PARAMS["outputs"]["plot_dpi"]),
        bbox_inches="tight",
    )
    plt.close(figure)


def print_summary(result: dict[str, Any]) -> None:
    """Print the core wavelength, slow-light, and dispersion results."""
    physical = result["inputs"]["physical"]
    metrics = result["metrics"]
    peak = metrics["peak_group_index"]
    beta2 = metrics["beta2_bounds_ps2_per_km"]
    derived = result["derived_parameters"]
    print("SAX CROW and MZI wavelength sweep")
    print("---------------------------------")
    print(
        f"Wavelength range: {result['inputs']['sweep']['wavelength_start_m'] * 1e9:.1f}"
        f"-{result['inputs']['sweep']['wavelength_stop_m'] * 1e9:.1f} nm"
    )
    print(
        f"Rings: {physical['ring_count']}; radius: "
        f"{physical['ring_radius_m'] * 1e6:.2f} um"
    )
    print(
        f"Peak n_g: {peak['value']:.3f} at {peak['wavelength_nm']:.4f} nm "
        f"(CROW T={peak['crow_power_transmission']:.3f})"
    )
    print(
        "beta2 bounds: "
        f"{beta2['minimum']:.4g} to {beta2['maximum']:.4g} ps^2/km "
        f"within the transmission-qualified band"
    )
    print(
        "Source MZI: "
        f"Delta L={derived['source_mzi_path_difference_m']:.6f} m; "
        f"group delay={derived['source_mzi_group_delay_s'] * 1e9:.3f} ns; "
        f"guide neff estimate gives Delta L="
        f"{derived['source_mzi_path_difference_from_guide_neff_m']:.6f} m "
        f"(ng-based delay={derived['guide_neff_path_implied_group_delay_s'] * 1e9:.3f} ns)"
    )
    print("TFLN propagation loss: not modeled (no TFLN path in these stages)")
    print(f"Plot:    {result['artifacts']['plot']}")
    print(f"Summary: {result['artifacts']['summary']}")
    print_status(result["status"])


if __name__ == "__main__":
    evaluate_sweep()
