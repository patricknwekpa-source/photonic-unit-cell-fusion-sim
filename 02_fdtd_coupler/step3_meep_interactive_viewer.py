"""Interactively inspect the existing Meep VTK field and HDF5 volume."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

import h5py
import numpy as np
import pyvista as pv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from config.project_status import print_status, status_report

PARAMS: dict[str, Any] = {
    "files": {
        "vtk": "step3_meep_unit_cell_ez.vtk",
        "hdf5": "step3_meep_unit_cell.h5",
    },
    "datasets": {
        "vtk_field": "Ez_magnitude",
        "hdf5_ez": "Ez",
        "hdf5_permittivity": "epsilon",
    },
    "display": {
        "window_size": [1500, 950],
        "field_colormap": "inferno",
        "field_opacity": 1.0,
        "geometry_opacity": 0.22,
        "initial_geometry_threshold": 3.0,
        "geometry_threshold_range": [2.1, 4.0],
        "initial_slice_positions_um": [0.0, 0.0, 0.0],
        "slice_opacity": 1.0,
    },
}


def load_field_volume(
    workspace: Path,
) -> tuple[pv.ImageData, tuple[float, float]]:
    """Load the VTK grid and attach the permittivity dataset from HDF5."""
    vtk_path = workspace / PARAMS["files"]["vtk"]
    hdf5_path = workspace / PARAMS["files"]["hdf5"]
    if not vtk_path.is_file():
        raise FileNotFoundError(f"VTK field file not found: {vtk_path}")
    if not hdf5_path.is_file():
        raise FileNotFoundError(f"HDF5 field file not found: {hdf5_path}")

    volume = pv.read(vtk_path)
    if not isinstance(volume, pv.ImageData):
        raise TypeError(f"Expected VTK ImageData, got {type(volume).__name__}.")

    field_name = PARAMS["datasets"]["vtk_field"]
    if field_name not in volume.point_data:
        raise KeyError(f"VTK point-data array {field_name!r} is missing.")

    with h5py.File(hdf5_path, "r") as hdf5_file:
        ez = np.asarray(hdf5_file[PARAMS["datasets"]["hdf5_ez"]])
        epsilon = np.asarray(
            hdf5_file[PARAMS["datasets"]["hdf5_permittivity"]]
        )

    dimensions = tuple(int(value) for value in volume.dimensions)
    if ez.shape != dimensions or epsilon.shape != dimensions:
        raise ValueError(
            "VTK and HDF5 dimensions do not match: "
            f"VTK={dimensions}, Ez={ez.shape}, epsilon={epsilon.shape}."
        )

    field_from_hdf5 = np.abs(ez).ravel(order="F")
    field_from_vtk = np.asarray(volume.point_data[field_name])
    if not np.allclose(field_from_vtk, field_from_hdf5, rtol=1e-5, atol=1e-12):
        raise ValueError("The VTK field values do not match the HDF5 Ez data.")

    volume.point_data["epsilon"] = epsilon.ravel(order="F")
    field_limits = (
        float(np.min(field_from_vtk)),
        float(np.max(field_from_vtk)),
    )
    return volume, field_limits


def main() -> None:
    workspace = PROJECT_ROOT / "results" / "02_fdtd_coupler"
    volume, field_limits = load_field_volume(workspace)
    summary_path = workspace / "step3_meep_unit_cell_summary.json"
    if not summary_path.is_file():
        raise FileNotFoundError(f"Meep status report not found: {summary_path}")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    print_status(
        summary.get(
            "status",
            status_report(
                ["VTK/HDF5 grids loaded and cross-checked."],
                ["Saved report has no explicit device-level PASS/FAIL status."],
                ["Viewer displays saved fields; it does not rerun or validate Meep."],
            ),
        )
    )
    display = PARAMS["display"]
    bounds = volume.bounds
    threshold_min, threshold_max = display["geometry_threshold_range"]
    initial_threshold = float(display["initial_geometry_threshold"])

    plotter = pv.Plotter(
        window_size=tuple(display["window_size"]),
        title="Meep 3D field and directional-coupler geometry",
    )
    plotter.set_background("white")
    plotter.add_mesh(
        volume.outline(),
        color="black",
        line_width=1,
        name="volume_outline",
    )
    plotter.add_mesh(
        volume.threshold(
            value=(initial_threshold, float(np.max(volume.point_data["epsilon"]))),
            scalars="epsilon",
        ),
        color="deepskyblue",
        opacity=display["geometry_opacity"],
        smooth_shading=True,
        name="core_geometry",
        label="High-permittivity SiN core",
    )

    axes = ("x", "y", "z")
    initial_positions = display["initial_slice_positions_um"]
    plane_origins = [
        (initial_positions[0], 0.0, 0.0),
        (0.0, initial_positions[1], 0.0),
        (0.0, 0.0, initial_positions[2]),
    ]
    for axis_index, (axis_name, plane_origin) in enumerate(
        zip(axes, plane_origins)
    ):
        plane = volume.slice(normal=axis_name, origin=plane_origin)
        plotter.add_mesh(
            plane,
            scalars=PARAMS["datasets"]["vtk_field"],
            clim=field_limits,
            cmap=display["field_colormap"],
            opacity=display["slice_opacity"],
            show_scalar_bar=axis_index == 0,
            scalar_bar_args={"title": "|Ez| (a.u.)"},
            name=f"field_slice_{axis_name}",
        )

    def update_slice(axis_name: str, axis_index: int, position: float) -> None:
        origin = list(initial_positions)
        origin[axis_index] = float(position)
        normal = [0.0, 0.0, 0.0]
        normal[axis_index] = 1.0
        slice_mesh = volume.slice(normal=normal, origin=tuple(origin))
        actor_name = f"field_slice_{axis_name}"
        plotter.remove_actor(actor_name, reset_camera=False, render=False)
        plotter.add_mesh(
            slice_mesh,
            scalars=PARAMS["datasets"]["vtk_field"],
            clim=field_limits,
            cmap=display["field_colormap"],
            opacity=display["slice_opacity"],
            show_scalar_bar=axis_name == "x",
            scalar_bar_args={"title": "|Ez| (a.u.)"},
            name=actor_name,
        )
        plotter.render()

    for axis_index, axis_name in enumerate(axes):
        low = float(bounds[2 * axis_index])
        high = float(bounds[2 * axis_index + 1])
        slider_y = 0.12 - 0.035 * axis_index
        plotter.add_slider_widget(
            lambda value, name=axis_name, index=axis_index: update_slice(
                name, index, value
            ),
            rng=(low, high),
            value=float(initial_positions[axis_index]),
            title=f"{axis_name.upper()} slice (um)",
            pointa=(0.03, slider_y),
            pointb=(0.38, slider_y),
            style="modern",
        )

    def update_threshold(value: float) -> None:
        thresholded = volume.threshold(
            value=(
                float(value),
                float(np.max(volume.point_data["epsilon"])),
            ),
            scalars="epsilon",
        )
        plotter.remove_actor(
            "core_geometry", reset_camera=False, render=False
        )
        if thresholded.n_points:
            plotter.add_mesh(
                thresholded,
                color="deepskyblue",
                opacity=display["geometry_opacity"],
                smooth_shading=True,
                name="core_geometry",
                label="High-permittivity SiN core",
            )
        plotter.render()

    plotter.add_slider_widget(
        update_threshold,
        rng=(float(threshold_min), float(threshold_max)),
        value=initial_threshold,
        title="Permittivity threshold",
        pointa=(0.56, 0.12),
        pointb=(0.94, 0.12),
        style="modern",
    )
    plotter.add_text(
        "Drag: rotate | Wheel: zoom | Right-drag: pan",
        position="upper_left",
        font_size=11,
        color="black",
    )
    plotter.add_axes()
    plotter.show_bounds(
        grid="back",
        location="outer",
        xtitle="x (um)",
        ytitle="y (um)",
        ztitle="z (um)",
    )
    plotter.add_legend()
    print(f"Loaded VTK and HDF5 arrays on grid {volume.dimensions}.")
    print("Close the 3D window to exit the viewer.")
    plotter.show()


if __name__ == "__main__":
    main()
