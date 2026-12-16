"""3D Meep FDTD for one representative SiN directional-coupler cell.

The geometry is a pair of straight, parallel waveguides, not a complete ring
or CROW. Its dimensions are illustrative assumptions because the architecture
guide does not specify a waveguide cross-section or physical coupler gap.
Run this script in the supplied Meep Docker image; it writes HDF5, VTK, PNG,
and JSON outputs beside the script.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

import h5py
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import meep as mp
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from config.project_status import load_baseline, print_status, status_report

_BASELINE = load_baseline(PROJECT_ROOT)["fdtd_coupler"]
PARAMS: dict[str, Any] = {
    "physical": {
        "wavelength_um": _BASELINE["wavelength_um"],
        "sin_core_index_illustrative": _BASELINE["core_index_illustrative"],
        "silica_background_index_illustrative": _BASELINE[
            "background_index_illustrative"
        ],
        "waveguide_width_um_illustrative": _BASELINE[
            "waveguide_width_um_illustrative"
        ],
        "waveguide_height_um_illustrative": _BASELINE[
            "waveguide_height_um_illustrative"
        ],
        "waveguide_gap_um_illustrative": _BASELINE[
            "waveguide_gap_um_illustrative"
        ],
        "step2_ring_radius_um_reference": _BASELINE[
            "step2_ring_radius_um_reference"
        ],
        "step2_ring_to_ring_field_coupling_reference": _BASELINE[
            "step2_ring_to_ring_field_coupling_reference"
        ],
        "step2_reference_is_not_calibrated_to_this_gap": _BASELINE[
            "step2_reference_is_not_calibrated_to_this_gap"
        ],
    },
    "simulation": {
        "cell_size_um": _BASELINE["cell_size_um"],
        "pml_thickness_um": _BASELINE["pml_thickness_um"],
        "resolution_pixels_per_um": _BASELINE["resolution_pixels_per_um"],
        "source_fractional_bandwidth": _BASELINE["source_fractional_bandwidth"],
        "run_time_after_sources_meep_units": _BASELINE[
            "run_time_after_sources_meep_units"
        ],
    },
    "outputs": _BASELINE["outputs"],
}


def write_legacy_vtk(
    path: Path,
    ez: np.ndarray,
    cell_size_um: tuple[float, float, float],
) -> None:
    """Write |Ez| as an ASCII VTK STRUCTURED_POINTS volume."""
    nx, ny, nz = ez.shape
    dx, dy, dz = (length / count for length, count in zip(cell_size_um, ez.shape))
    values = np.abs(ez).transpose(2, 1, 0).ravel(order="C")

    with path.open("w", encoding="ascii", newline="\n") as vtk_file:
        vtk_file.write("# vtk DataFile Version 3.0\n")
        vtk_file.write("Meep 3D directional-coupler |Ez|\n")
        vtk_file.write("ASCII\n")
        vtk_file.write("DATASET STRUCTURED_POINTS\n")
        vtk_file.write(f"DIMENSIONS {nx} {ny} {nz}\n")
        vtk_file.write(
            "ORIGIN "
            f"{-cell_size_um[0] / 2:.8g} "
            f"{-cell_size_um[1] / 2:.8g} "
            f"{-cell_size_um[2] / 2:.8g}\n"
        )
        vtk_file.write(f"SPACING {dx:.8g} {dy:.8g} {dz:.8g}\n")
        vtk_file.write(f"POINT_DATA {values.size}\n")
        vtk_file.write("SCALARS Ez_magnitude float 1\n")
        vtk_file.write("LOOKUP_TABLE default\n")
        np.savetxt(vtk_file, values, fmt="%.7e")


def main() -> None:
    physical = PARAMS["physical"]
    simulation = PARAMS["simulation"]
    outputs = PARAMS["outputs"]
    output_dir = PROJECT_ROOT / "results" / "02_fdtd_coupler"
    output_dir.mkdir(parents=True, exist_ok=True)

    cell_size_um = tuple(float(value) for value in simulation["cell_size_um"])
    width = float(physical["waveguide_width_um_illustrative"])
    height = float(physical["waveguide_height_um_illustrative"])
    gap = float(physical["waveguide_gap_um_illustrative"])
    center_separation = width + gap
    center_y = center_separation / 2.0
    frequency = 1.0 / float(physical["wavelength_um"])

    core = mp.Medium(index=physical["sin_core_index_illustrative"])
    background = mp.Medium(index=physical["silica_background_index_illustrative"])
    geometry = [
        mp.Block(
            size=mp.Vector3(mp.inf, width, height),
            center=mp.Vector3(0, -center_y, 0),
            material=core,
        ),
        mp.Block(
            size=mp.Vector3(mp.inf, width, height),
            center=mp.Vector3(0, center_y, 0),
            material=core,
        ),
    ]

    source_x = -cell_size_um[0] / 2.0 + simulation["pml_thickness_um"] + 1.0
    sources = [
        mp.EigenModeSource(
            src=mp.GaussianSource(
                frequency=frequency,
                fwidth=frequency * simulation["source_fractional_bandwidth"],
            ),
            center=mp.Vector3(source_x, -center_y, 0),
            size=mp.Vector3(0, 2.0, 1.8),
            direction=mp.X,
            eig_band=1,
            eig_match_freq=True,
        )
    ]

    sim = mp.Simulation(
        cell_size=mp.Vector3(*cell_size_um),
        boundary_layers=[mp.PML(simulation["pml_thickness_um"])],
        geometry=geometry,
        sources=sources,
        default_material=background,
        resolution=simulation["resolution_pixels_per_um"],
    )
    sim.run(until_after_sources=simulation["run_time_after_sources_meep_units"])

    volume = mp.Volume(center=mp.Vector3(), size=mp.Vector3(*cell_size_um))
    ez = np.asarray(sim.get_array(component=mp.Ez, vol=volume))
    if ez.ndim != 3 or any(dimension < 2 for dimension in ez.shape):
        raise RuntimeError(f"Expected a 3D Ez field array; got shape {ez.shape}.")
    epsilon = np.asarray(sim.get_array(component=mp.Dielectric, vol=volume))
    if epsilon.shape != ez.shape:
        raise RuntimeError(
            f"Ez and dielectric arrays have different shapes: {ez.shape} "
            f"and {epsilon.shape}."
        )

    hdf5_path = output_dir / outputs["hdf5"]
    with h5py.File(hdf5_path, "w") as h5_file:
        h5_file.create_dataset("Ez", data=ez, compression="gzip")
        h5_file.create_dataset("epsilon", data=epsilon, compression="gzip")
        h5_file.attrs["array_axis_order"] = "x, y, z"
        h5_file.attrs["cell_size_um"] = cell_size_um
        h5_file.attrs["resolution_pixels_per_um"] = simulation[
            "resolution_pixels_per_um"
        ]
        h5_file.attrs["description"] = (
            "Instantaneous 3D Ez and relative-permittivity arrays from Meep."
        )

    vtk_path = output_dir / outputs["vtk"]
    write_legacy_vtk(vtk_path, ez, cell_size_um)

    z_index = ez.shape[2] // 2
    fig, axis = plt.subplots(figsize=(9, 4.8), constrained_layout=True)
    image = axis.imshow(
        np.abs(ez[:, :, z_index]).T,
        origin="lower",
        extent=[
            -cell_size_um[0] / 2,
            cell_size_um[0] / 2,
            -cell_size_um[1] / 2,
            cell_size_um[1] / 2,
        ],
        aspect="equal",
        cmap="magma",
    )
    axis.set(
        title="3D Meep FDTD: single SiN directional-coupler cell",
        xlabel="Propagation coordinate x (µm)",
        ylabel="Transverse coordinate y (µm)",
    )
    colorbar = fig.colorbar(image, ax=axis)
    colorbar.set_label("|Ez| (arbitrary units)")
    plot_path = output_dir / outputs["plot"]
    fig.savefig(plot_path, dpi=outputs["plot_dpi"])
    plt.close(fig)

    summary = {
        "model": {
            "description": (
                "One pair of parallel SiN waveguides modeled as a 3D "
                "directional-coupler building block; not a full ring or CROW."
            ),
            "limitations": [
                "Cross-section, material indices, and gap are illustrative assumptions.",
                "The SAX field-coupling reference is not calibrated to the chosen gap.",
                "The saved fields are a single time-domain snapshot, not a frequency-domain solution.",
                "No measured loss, fabrication variation, or full ring curvature is included.",
            ],
        },
        "inputs": PARAMS,
        "derived": {
            "waveguide_center_separation_um": center_separation,
            "source_frequency_per_um": frequency,
            "field_array_shape_xyz": list(ez.shape),
            "simulation_time_meep_units": float(sim.meep_time()),
        },
        "metrics": {
            "peak_abs_ez_arbitrary_units": float(np.max(np.abs(ez))),
            "epsilon_min": float(np.min(epsilon)),
            "epsilon_max": float(np.max(epsilon)),
        },
        "status": status_report(
            [
                "Meep completed and returned a finite 3D field and permittivity grid.",
                "Saved field array dimensions and geometry/material arrays were checked.",
            ],
            [
                "No measured coupling coefficient or verified coupler target is available; "
                "this run does not pass a device-performance acceptance test.",
            ],
            [
                "Straight parallel guides and core/background indices are illustrative, "
                "not a validated cross-section or fabrication stack.",
                "The run does not include ring curvature, a complete CROW, calibrated "
                "coupling, measured loss, disorder, or a GDS-derived layout.",
                "A single time-domain field snapshot and peak |Ez| do not establish "
                "power transfer, insertion loss, or a converged S-parameter.",
                "The reference CROW coupling is not calibrated to the assumed FDTD gap.",
            ],
        ),
        "artifacts": {
            "hdf5": hdf5_path.relative_to(PROJECT_ROOT).as_posix(),
            "vtk": vtk_path.relative_to(PROJECT_ROOT).as_posix(),
            "plot": plot_path.relative_to(PROJECT_ROOT).as_posix(),
        },
    }
    summary_path = output_dir / outputs["summary"]
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print("Meep 3D single-cell run complete")
    print(f"Field array shape (x, y, z): {ez.shape}")
    print(f"Peak |Ez| (arbitrary units): {np.max(np.abs(ez)):.6g}")
    print(f"HDF5:   {hdf5_path.resolve()}")
    print(f"VTK:    {vtk_path.resolve()}")
    print(f"Plot:   {plot_path.resolve()}")
    print(f"Summary:{summary_path.resolve()}")
    print_status(summary["status"])


if __name__ == "__main__":
    main()
