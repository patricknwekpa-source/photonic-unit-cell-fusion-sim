"""Interactive dashboard for the saved QuTiP, SAX, and Meep artifacts."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pyvista as pv
from PyQt5 import QtCore, QtGui, QtWidgets
from pyvistaqt import QtInteractor

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from config.project_status import print_status, status_report

PARAMS: dict[str, Any] = {
    "files": {
        "step1_summary": "results/04_quantum_gate/step1_qutip_fidelity_sweep_summary.json",
        "step1_plot": "results/04_quantum_gate/step1_qutip_fidelity_sweep.png",
        "step2_summary": "results/03_crow_circuit/step2_sax_crow_sweep_summary.json",
        "step2_plot": "results/03_crow_circuit/step2_sax_crow_sweep.png",
        "step3_summary": "results/02_fdtd_coupler/step3_meep_unit_cell_summary.json",
        "step3_plot": "results/02_fdtd_coupler/step3_meep_unit_cell_cross_section.png",
        "step3_vtk": "results/02_fdtd_coupler/step3_meep_unit_cell_ez.vtk",
        "step3_hdf5": "results/02_fdtd_coupler/step3_meep_unit_cell.h5",
    },
    "datasets": {
        "vtk_field": "Ez_magnitude",
        "hdf5_ez": "Ez",
        "hdf5_permittivity": "epsilon",
    },
    "layout": {
        "window_size": [1600, 940],
        "window_title": "Photonic QPU — Simulation Dashboard",
        "sidebar_width": 455,
        "viewport_minimum_width": 760,
    },
    "display": {
        "field_colormap": "inferno",
        "field_opacity": 0.68,
        "field_transparency_cutoff": 0.07,
        "field_opacity_gamma": 1.25,
        "isosurface_opacity": 0.58,
        "core_color": "#12b9d1",
        "core_opacity": 0.94,
        "cladding_color": "#b9deed",
        "cladding_opacity": 0.09,
        "coupling_color": "#ffb454",
        "coupling_opacity": 0.85,
        "coupling_wire_width": 2.5,
        "material_ambient": 0.24,
        "material_diffuse": 0.76,
        "material_specular": 0.35,
        "material_specular_power": 24.0,
        "initial_permittivity_threshold": 3.0,
        "permittivity_threshold_min": 2.1,
        "permittivity_threshold_max": 3.9,
        "initial_isosurface_fraction": 0.35,
        "initial_slice_axis": "Z",
        "initial_slice_fraction": 0.5,
    },
    "architecture_view": {
        "silica_bounds": (-2.0, 122.0, -3.0, 73.0, 4.0, 8.0),
        "passive_plane_z": 10.0,
        "active_bounds": [
            (5.0, 34.0, 8.0, 28.0, 13.0, 16.0),
            (37.0, 63.0, 17.0, 55.0, 13.0, 16.0),
            (66.0, 105.0, 8.0, 66.0, 13.0, 16.0),
        ],
        "electrode_plane_z": 16.8,
        "explode_spacing": 8.0,
        "waveguide_radius": 0.38,
        "ring_radius": 2.1,
        "ring_spacing": 5.2,
        "fiber_radius": 0.55,
        "coupler_radius": 0.65,
        "layer_colors": {
            "silica": "#c5d3dc",
            "sin": "#35d0dc",
            "tfln": "#9a72df",
            "gold": "#f0bf55",
            "fiber": "#c4edf3",
            "coupler": "#e6f4f8",
        },
        "layer_opacity": {
            "silica": 0.60,
            "sin": 0.98,
            "tfln": 0.72,
            "gold": 0.97,
            "fiber_couplers": 0.55,
        },
    },
}

WORKSPACE = PROJECT_ROOT
NORMALIZED_FIELD = "Ez_normalized"


def _tube_path(
    points: np.ndarray,
    radius: float,
    *,
    closed: bool = False,
) -> pv.PolyData:
    spline = pv.Spline(
        points,
        n_points=96 if closed else 80,
        closed=closed,
    )
    return spline.tube(radius=radius, n_sides=12)


def _merge_meshes(meshes: list[pv.PolyData]) -> pv.PolyData:
    if not meshes:
        raise ValueError("Cannot create an architecture layer without geometry.")
    return pv.merge(meshes, merge_points=False)


def build_architecture_layers(ring_count: int) -> dict[str, pv.PolyData]:
    """Build schematic display meshes; these are not simulation geometry."""
    design = PARAMS["architecture_view"]
    waveguide_z = float(design["passive_plane_z"])
    waveguide_radius = float(design["waveguide_radius"])
    ring_radius = float(design["ring_radius"])
    ring_spacing = float(design["ring_spacing"])

    silica = [
        pv.Cube(bounds=design["silica_bounds"]),
        pv.Cube(bounds=(5.0, 41.0, 5.0, 65.0, 8.0, 9.4)),
        pv.Cube(bounds=(45.0, 115.0, 5.0, 65.0, 8.0, 9.4)),
    ]

    passive: list[pv.PolyData] = []

    def add_route(points: list[tuple[float, float]]) -> None:
        xyz = np.asarray([(x, y, waveguide_z) for x, y in points])
        passive.append(_tube_path(xyz, waveguide_radius))

    add_route(
        [
            (-2.0, 52.0),
            (9.0, 52.0),
            (18.0, 52.0),
            (25.0, 46.0),
            (34.0, 42.0),
            (41.0, 42.0),
            (48.0, 39.0),
            (82.0, 39.0),
            (89.0, 42.0),
            (99.0, 46.0),
            (112.0, 46.0),
            (122.0, 46.0),
        ]
    )
    add_route(
        [
            (18.0, 52.0),
            (25.0, 58.0),
            (41.0, 58.0),
            (48.0, 52.0),
            (70.0, 52.0),
            (79.0, 58.0),
            (98.0, 58.0),
            (105.0, 52.0),
            (122.0, 52.0),
        ]
    )
    add_route(
        [
            (-2.0, 19.0),
            (13.0, 19.0),
            (22.0, 19.0),
            (29.0, 25.0),
            (44.0, 25.0),
            (51.0, 19.0),
            (72.0, 19.0),
            (80.0, 25.0),
            (98.0, 25.0),
            (106.0, 19.0),
            (122.0, 19.0),
        ]
    )
    add_route([(22.0, 19.0), (29.0, 13.0), (44.0, 13.0), (51.0, 19.0)])
    add_route(
        [
            (0.0, 35.0),
            (19.0, 35.0),
            (27.0, 30.0),
            (39.0, 30.0),
            (45.0, 33.0),
            (84.0, 33.0),
            (91.0, 30.0),
            (103.0, 30.0),
            (111.0, 35.0),
            (122.0, 35.0),
        ]
    )

    ring_centers: list[tuple[float, float]] = []
    first_ring_x = 60.0 - (ring_count - 1) * ring_spacing / 2.0
    theta = np.linspace(0.0, 2.0 * np.pi, 48, endpoint=False)
    for index in range(ring_count):
        center = (first_ring_x + index * ring_spacing, 35.0)
        ring_centers.append(center)
        points = np.column_stack(
            (
                center[0] + ring_radius * np.cos(theta),
                center[1] + ring_radius * np.sin(theta),
                np.full_like(theta, waveguide_z),
            )
        )
        passive.append(
            _tube_path(points, waveguide_radius * 0.82, closed=True)
        )

    active = [pv.Cube(bounds=bounds) for bounds in design["active_bounds"]]

    gold: list[pv.PolyData] = []
    electrode_z = float(design["electrode_plane_z"])
    electrode_radius = 0.32
    for path in (
        [(38.0, 48.0), (46.0, 48.0), (53.0, 44.0), (72.0, 44.0), (80.0, 48.0), (98.0, 48.0)],
        [(38.0, 53.0), (46.0, 53.0), (53.0, 57.0), (72.0, 57.0), (80.0, 53.0), (98.0, 53.0)],
        [(8.0, 29.0), (20.0, 29.0), (26.0, 34.0), (34.0, 34.0)],
        [(87.0, 15.0), (95.0, 15.0), (103.0, 20.0), (115.0, 20.0)],
    ):
        xyz = np.asarray([(x, y, electrode_z) for x, y in path])
        gold.append(_tube_path(xyz, electrode_radius))

    for center in ring_centers[::2]:
        heater_points = np.column_stack(
            (
                center[0] + (ring_radius + 0.7) * np.cos(theta),
                center[1] + (ring_radius + 0.7) * np.sin(theta),
                np.full_like(theta, electrode_z),
            )
        )
        gold.append(
            _tube_path(heater_points, electrode_radius * 0.75, closed=True)
        )

    for x, y in (
        (12.0, 7.0), (26.0, 7.0), (43.0, 7.0), (60.0, 7.0),
        (77.0, 7.0), (94.0, 7.0), (108.0, 7.0),
        (12.0, 69.0), (27.0, 69.0), (42.0, 69.0), (57.0, 69.0),
        (72.0, 69.0), (87.0, 69.0), (102.0, 69.0),
    ):
        gold.append(
            pv.Cube(
                bounds=(
                    x - 1.5, x + 1.5, y - 1.0, y + 1.0,
                    electrode_z - 0.25, electrode_z + 0.25,
                )
            )
        )

    fiber_radius = float(design["fiber_radius"])
    fibers = []
    for y in (22.0, 28.0, 34.0, 40.0, 46.0):
        fibers.append(
            _tube_path(
                np.asarray([(-22.0, y, 13.2), (-10.0, y, 13.2), (2.0, y, 13.2)]),
                fiber_radius,
            )
        )
        fibers.append(
            _tube_path(
                np.asarray([(118.0, y, 13.2), (130.0, y, 13.2), (142.0, y, 13.2)]),
                fiber_radius,
            )
        )

    couplers = build_interlayer_couplers(
        waveguide_z,
        float(design["active_bounds"][0][4]),
    )
    return {
        "silica": _merge_meshes(silica),
        "sin": _merge_meshes(passive),
        "tfln": _merge_meshes(active),
        "gold": _merge_meshes(gold),
        "fibers": _merge_meshes(fibers),
        "couplers": couplers,
    }


def build_interlayer_couplers(
    passive_z: float, active_z: float
) -> pv.PolyData:
    points = []
    for x, y in ((29.0, 35.0), (48.0, 28.0), (74.0, 42.0), (97.0, 35.0)):
        points.append(
            _tube_path(
                np.asarray(
                    [
                        (x, y, passive_z),
                        (x, y, (passive_z + active_z) / 2.0),
                        (x, y, active_z),
                    ]
                ),
                float(PARAMS["architecture_view"]["coupler_radius"]),
            )
        )
    return _merge_meshes(points)


def load_json(filename: str) -> dict[str, Any]:
    path = WORKSPACE / filename
    if not path.is_file():
        raise FileNotFoundError(f"Saved simulation summary not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_meep_data() -> tuple[pv.ImageData, pv.PolyData, pv.PolyData]:
    vtk_path = WORKSPACE / PARAMS["files"]["step3_vtk"]
    hdf5_path = WORKSPACE / PARAMS["files"]["step3_hdf5"]
    if not vtk_path.is_file():
        raise FileNotFoundError(f"Meep VTK field not found: {vtk_path}")
    if not hdf5_path.is_file():
        raise FileNotFoundError(f"Meep HDF5 volume not found: {hdf5_path}")

    grid = pv.read(vtk_path)
    if not isinstance(grid, pv.ImageData):
        raise TypeError(f"Expected VTK ImageData, got {type(grid).__name__}.")
    field_name = PARAMS["datasets"]["vtk_field"]
    if field_name not in grid.point_data:
        raise KeyError(f"VTK point-data array {field_name!r} is missing.")

    with h5py.File(hdf5_path, "r") as hdf5_file:
        ez = np.asarray(hdf5_file[PARAMS["datasets"]["hdf5_ez"]])
        epsilon = np.asarray(
            hdf5_file[PARAMS["datasets"]["hdf5_permittivity"]]
        )

    dimensions = tuple(int(value) for value in grid.dimensions)
    if ez.shape != dimensions or epsilon.shape != dimensions:
        raise ValueError(
            "VTK and HDF5 grid dimensions differ: "
            f"VTK={dimensions}, Ez={ez.shape}, epsilon={epsilon.shape}."
        )
    field_hdf5 = np.abs(ez).ravel(order="F")
    field_vtk = np.asarray(grid.point_data[field_name])
    if not np.allclose(field_vtk, field_hdf5, rtol=1e-5, atol=1e-12):
        raise ValueError("The VTK field does not match the HDF5 Ez dataset.")

    peak_field = float(np.max(field_vtk))
    if not np.isfinite(peak_field) or peak_field <= 0.0:
        raise ValueError(f"Invalid peak field magnitude: {peak_field}.")
    grid.point_data[NORMALIZED_FIELD] = field_vtk / peak_field
    grid.point_data["epsilon"] = epsilon.ravel(order="F")

    threshold = float(PARAMS["display"]["initial_permittivity_threshold"])
    core = grid.threshold(
        value=(threshold, float(np.max(epsilon))),
        scalars="epsilon",
    ).extract_surface(algorithm="dataset_surface")
    cladding = grid.threshold(
        value=(float(np.min(epsilon)), threshold - 1e-6),
        scalars="epsilon",
    ).extract_surface(algorithm="dataset_surface")
    if core.n_points == 0:
        raise ValueError("No high-permittivity SiN core points were found.")
    return grid, core, cladding


def create_metric_group(
    parent: QtWidgets.QVBoxLayout,
    title: str,
    rows: list[tuple[str, str]],
) -> None:
    group = QtWidgets.QGroupBox(title)
    form = QtWidgets.QFormLayout(group)
    form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
    for label_text, value_text in rows:
        value = QtWidgets.QLabel(value_text)
        value.setWordWrap(True)
        form.addRow(label_text, value)
    parent.addWidget(group)


def add_plot_preview(
    layout: QtWidgets.QVBoxLayout, image_path: Path
) -> None:
    if not image_path.is_file():
        label = QtWidgets.QLabel(f"Saved plot unavailable: {image_path.name}")
        label.setWordWrap(True)
        layout.addWidget(label)
        return

    preview = QtWidgets.QLabel()
    pixmap = QtGui.QPixmap(str(image_path))
    preview.setPixmap(
        pixmap.scaled(
            350,
            210,
            QtCore.Qt.KeepAspectRatio,
            QtCore.Qt.SmoothTransformation,
        )
    )
    preview.setAlignment(QtCore.Qt.AlignCenter)
    layout.addWidget(preview)


class PhotonicDashboard(QtWidgets.QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(PARAMS["layout"]["window_title"])
        self.resize(*PARAMS["layout"]["window_size"])

        self.step1 = load_json(PARAMS["files"]["step1_summary"])
        self.step2 = load_json(PARAMS["files"]["step2_summary"])
        self.step3 = load_json(PARAMS["files"]["step3_summary"])
        self.grid, self.core_mesh, self.cladding_mesh = load_meep_data()
        self.actors: dict[str, Any] = {}
        self.stage_overlay_actors: dict[str, Any] = {}
        self.stage_overlay_checks: dict[str, QtWidgets.QCheckBox] = {}
        self.architecture_layer_actors: dict[str, tuple[str, ...]] = {}
        self.architecture_layer_checks: dict[str, QtWidgets.QCheckBox] = {}
        self.architecture_opacity_sliders: dict[str, QtWidgets.QSlider] = {}
        self.architecture_mode = False
        self.architecture_exploded = False
        self.architecture_bounds: tuple[float, ...] = ()

        splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        self.setCentralWidget(splitter)
        self.pages = QtWidgets.QStackedWidget()
        splitter.addWidget(self._create_navigation_panel())
        self.viewport = QtInteractor(self)
        splitter.addWidget(self.viewport)
        splitter.setSizes(
            [
                PARAMS["layout"]["sidebar_width"],
                PARAMS["layout"]["viewport_minimum_width"],
            ]
        )
        self._create_viewport()
        self._create_dashboard_pages()
        self._on_navigation_changed(0)
        self.statusBar().showMessage(
            f"Loaded saved artifacts — Meep grid {self.grid.dimensions}; "
            "QuTiP, SAX, and Meep simulations were not rerun."
        )

    def _create_navigation_panel(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QWidget()
        panel.setMinimumWidth(PARAMS["layout"]["sidebar_width"])
        panel.setMaximumWidth(PARAMS["layout"]["sidebar_width"])
        layout = QtWidgets.QVBoxLayout(panel)
        title = QtWidgets.QLabel("Photonic QPU dashboard")
        title.setStyleSheet("font-size: 19px; font-weight: 700; padding: 6px;")
        layout.addWidget(title)

        self.navigation = QtWidgets.QListWidget()
        self.navigation.addItems(
            [
                "Meep Field",
                "Chip Architecture",
                "Step 1 QuTiP",
                "Step 2 SAX",
                "Step 3 Meep",
            ]
        )
        self.navigation.setCurrentRow(0)
        self.navigation.currentRowChanged.connect(self._on_navigation_changed)
        layout.addWidget(self.navigation)
        layout.addWidget(self.pages, stretch=1)
        return panel

    def _add_page(self, title: str) -> QtWidgets.QVBoxLayout:
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        heading = QtWidgets.QLabel(title)
        heading.setStyleSheet("font-size: 17px; font-weight: 600;")
        layout.addWidget(heading)
        scroll.setWidget(page)
        self.pages.addWidget(scroll)
        return layout

    def _stage_overlay_texts(self) -> dict[str, str]:
        p1 = self.step1["inputs"]["physical"]
        m1 = self.step1["metrics"]
        m2 = self.step2["metrics"]["peak_group_index"]
        d2 = self.step2["derived_parameters"]
        m3 = self.step3["metrics"]
        d3 = self.step3["derived"]
        sigma = p1["phase_noise_sigma_max_rad"]
        return {
            "step1": (
                "Step 1 — QuTiP CZ\n"
                f"tau_el = {p1['time_bin_separation_s'] * 1e9:.1f} ns; "
                f"sigma_phi_env = {sigma:.1f} rad\n"
                "F_avg = "
                f"{m1['fidelity_at_ideal_coupling_and_max_noise']:.6f}"
            ),
            "step2": (
                "Step 2 — SAX CROW\n"
                f"n_g = {m2['value']:.3f} at {m2['wavelength_nm']:.2f} nm\n"
                f"Source-MZI delay = {d2['source_mzi_group_delay_s'] * 1e9:.3f} ns"
            ),
            "step3": (
                "Step 3 — Meep 3D FDTD\n"
                f"Grid = {tuple(d3['field_array_shape_xyz'])}; "
                f"peak |Ez| = {m3['peak_abs_ez_arbitrary_units']:.3g} a.u.\n"
                f"epsilon_r = {m3['epsilon_min']:.3g}–{m3['epsilon_max']:.3g}"
            ),
        }

    def _create_viewport(self) -> None:
        display = PARAMS["display"]
        xmin, xmax, ymin, ymax, zmin, zmax = self.grid.bounds
        self.viewport.set_background("#f4f7fb")
        material = {
            "ambient": display["material_ambient"],
            "diffuse": display["material_diffuse"],
            "specular": display["material_specular"],
            "specular_power": display["material_specular_power"],
            "smooth_shading": True,
        }
        self.actors["domain"] = self.viewport.add_mesh(
            self.grid.outline(),
            color="#586174",
            line_width=1,
            name="domain_outline",
        )

        self.actors["cladding"] = self.viewport.add_mesh(
            self.cladding_mesh,
            color=display["cladding_color"],
            opacity=display["cladding_opacity"],
            name="sio2_cladding",
            label="Saved SiO2 background",
            **material,
        )
        self.actors["cladding"].SetVisibility(False)
        self.actors["core"] = self.viewport.add_mesh(
            self.core_mesh,
            color=display["core_color"],
            opacity=display["core_opacity"],
            name="dashboard_core",
            label="SiN waveguide cores",
            **material,
        )

        coupling_box = pv.Cube(
            bounds=(
                xmin + 1.0,
                xmax - 1.0,
                -0.95,
                0.95,
                -0.42,
                0.42,
            )
        )
        self.actors["coupling"] = self.viewport.add_mesh(
            coupling_box,
            style="wireframe",
            color=display["coupling_color"],
            opacity=display["coupling_opacity"],
            line_width=display["coupling_wire_width"],
            name="coupling_highlight",
            label="Coupled-waveguide interaction-zone highlight",
        )
        self.actors["coupling"].SetVisibility(False)

        self._add_field_slice()
        self._add_field_isosurface()
        self._create_architecture_scene(material)
        for index, (stage, text) in enumerate(self._stage_overlay_texts().items()):
            actor = self.viewport.add_text(
                text,
                position=(0.02, 0.96 - 0.075 * index),
                viewport=True,
                font_size=11,
                color="#172033",
                name=f"overlay_{stage}",
            )
            actor.SetVisibility(False)
            self.stage_overlay_actors[stage] = actor

        self.viewport.add_axes()
        self.viewport.show_bounds(
            grid="back",
            location="outer",
            all_edges=False,
            xtitle="x (um)",
            ytitle="y (um)",
            ztitle="z (um)",
            n_xlabels=3,
            n_ylabels=3,
            n_zlabels=3,
            font_size=10,
            bold=False,
            fmt="%.1f",
        )
        self.viewport.enable_anti_aliasing("fxaa")
        self.viewport.view_isometric()
        self.viewport.reset_camera()
        self.viewport.camera.parallel_projection = True
        self.viewport.camera.zoom(1.05)
        self.viewport.reset_camera_clipping_range()

    def _create_architecture_scene(
        self, material: dict[str, Any]
    ) -> None:
        design = PARAMS["architecture_view"]
        colors = design["layer_colors"]
        ring_count = int(self.step2["inputs"]["physical"]["ring_count"])
        meshes = build_architecture_layers(ring_count)
        layer_specs = {
            "architecture_silica": (
                "silica",
                "Thermal SiO2/cladding terraces (schematic)",
            ),
            "architecture_sin": (
                "sin",
                f"Si3N4 passive routing and {ring_count}-ring CROW (schematic)",
            ),
            "architecture_tfln": (
                "tfln",
                "TFLN active modulators and quantum-logic regions (schematic)",
            ),
            "architecture_gold": (
                "gold",
                "Gold RF electrodes, heaters, and wire-bond/SNSPD pads (schematic)",
            ),
            "architecture_fibers": (
                "fibers",
                "Fiber input/output guides (schematic)",
            ),
            "architecture_couplers": (
                "couplers",
                "Vertical interlayer couplers (schematic)",
            ),
        }
        for actor_key, (mesh_key, label) in layer_specs.items():
            if actor_key == "architecture_fibers":
                color_key = "fiber"
                opacity_key = "fiber_couplers"
            elif actor_key == "architecture_couplers":
                color_key = "coupler"
                opacity_key = "fiber_couplers"
            else:
                color_key = {
                    "architecture_silica": "silica",
                    "architecture_sin": "sin",
                    "architecture_tfln": "tfln",
                    "architecture_gold": "gold",
                }[actor_key]
                opacity_key = color_key
            actor = self.viewport.add_mesh(
                meshes[mesh_key],
                color=colors[color_key],
                opacity=design["layer_opacity"][opacity_key],
                name=actor_key,
                label=label,
                **material,
            )
            actor.SetVisibility(False)
            self.actors[actor_key] = actor

        self.architecture_layer_actors = {
            "silica": ("architecture_silica",),
            "sin": ("architecture_sin",),
            "tfln": ("architecture_tfln",),
            "gold": ("architecture_gold",),
            "fiber_couplers": (
                "architecture_fibers",
                "architecture_couplers",
            ),
        }
        bounds = [meshes[key].bounds for key in meshes]
        self.architecture_bounds = (
            min(item[0] for item in bounds),
            max(item[1] for item in bounds),
            min(item[2] for item in bounds),
            max(item[3] for item in bounds),
            min(item[4] for item in bounds),
            max(item[5] for item in bounds),
        )
        self.actors["architecture_notice"] = self.viewport.add_text(
            "ARCHITECTURE SCHEMATIC — NOT TO SCALE OR FDTD DATA",
            position=(0.02, 0.96),
            viewport=True,
            font_size=12,
            color="#263448",
            name="architecture_notice",
        )
        self.actors["architecture_notice"].SetVisibility(False)

    def _on_navigation_changed(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        is_architecture = index == 1
        scene_changed = is_architecture != self.architecture_mode
        if scene_changed:
            if is_architecture:
                self.viewport.remove_scalar_bar(
                    "Normalized |Ez|", render=False
                )
            else:
                self._update_field_slice()
            self.viewport.remove_bounds_axes()
            self._show_scene_bounds(is_architecture)
            self.viewport.view_isometric()
            self.viewport.reset_camera()
            self.viewport.camera.parallel_projection = True
            self.viewport.camera.zoom(1.05)
            self.viewport.reset_camera_clipping_range()
            self.architecture_mode = is_architecture

        meep_keys = (
            "cladding",
            "core",
            "coupling",
            "field_slice",
            "field_iso",
        )
        for key in meep_keys:
            actor = self.actors.get(key)
            if actor is not None:
                checkbox = self.layer_checks.get(key)
                actor.SetVisibility(
                    not is_architecture
                    and checkbox is not None
                    and checkbox.isChecked()
                )
        for layer, actor_keys in self.architecture_layer_actors.items():
            checkbox = self.architecture_layer_checks.get(layer)
            visible = (
                is_architecture
                and checkbox is not None
                and checkbox.isChecked()
            )
            for key in actor_keys:
                self.actors[key].SetVisibility(visible)
        for stage, actor in self.stage_overlay_actors.items():
            checkbox = self.stage_overlay_checks.get(stage)
            actor.SetVisibility(
                not is_architecture
                and checkbox is not None
                and checkbox.isChecked()
            )
        self.actors["architecture_notice"].SetVisibility(is_architecture)
        self.viewport.render()

    def _show_scene_bounds(self, is_architecture: bool) -> None:
        if is_architecture:
            bounds = list(self.architecture_bounds)
            if self.architecture_exploded:
                bounds[5] += (
                    4.0
                    * float(PARAMS["architecture_view"]["explode_spacing"])
                )
            labels = ("schematic x", "schematic y", "schematic z")
            value_format = "%.0f"
        else:
            bounds = self.grid.bounds
            labels = ("x (um)", "y (um)", "z (um)")
            value_format = "%.1f"
        self.viewport.show_bounds(
            bounds=bounds,
            grid="back",
            location="outer",
            all_edges=False,
            xtitle=labels[0],
            ytitle=labels[1],
            ztitle=labels[2],
            n_xlabels=3,
            n_ylabels=3,
            n_zlabels=3,
            font_size=10,
            bold=False,
            fmt=value_format,
        )

    def _field_slice_origin(self) -> tuple[list[float], list[float]]:
        if hasattr(self, "slice_axis"):
            axis_name = self.slice_axis.currentText().lower()
            fraction = self.slice_position.value() / 1000.0
        else:
            axis_name = PARAMS["display"]["initial_slice_axis"].lower()
            fraction = float(PARAMS["display"]["initial_slice_fraction"])
        axis_index = {"x": 0, "y": 1, "z": 2}[axis_name]
        bounds = self.grid.bounds
        low = float(bounds[2 * axis_index])
        high = float(bounds[2 * axis_index + 1])
        position = low + fraction * (high - low)
        origin = [0.0, 0.0, 0.0]
        normal = [0.0, 0.0, 0.0]
        origin[axis_index] = position
        normal[axis_index] = 1.0
        return origin, normal

    def _add_field_slice(self) -> None:
        origin, normal = self._field_slice_origin()
        field_slice = self.grid.slice(normal=normal, origin=tuple(origin))
        self.actors["field_slice"] = self.viewport.add_mesh(
            field_slice,
            scalars=NORMALIZED_FIELD,
            clim=(0.0, 1.0),
            cmap=PARAMS["display"]["field_colormap"],
            opacity=self._field_opacity_transfer(),
            name="dashboard_field_slice",
            scalar_bar_args=self._field_scalar_bar_args(),
        )

    def _field_opacity_transfer(self) -> np.ndarray:
        display = PARAMS["display"]
        cutoff = float(display["field_transparency_cutoff"])
        gamma = float(display["field_opacity_gamma"])
        maximum_opacity = (
            self.field_opacity.value() / 100.0
            if hasattr(self, "field_opacity")
            else float(display["field_opacity"])
        )
        values = np.linspace(0.0, 1.0, 256)
        ramp = np.clip((values - cutoff) / (1.0 - cutoff), 0.0, 1.0)
        return maximum_opacity * np.power(ramp, gamma)

    @staticmethod
    def _field_scalar_bar_args() -> dict[str, Any]:
        return {
            "title": "Normalized |Ez|",
            "vertical": True,
            "position_x": 0.90,
            "position_y": 0.20,
            "width": 0.045,
            "height": 0.48,
            "n_labels": 3,
            "title_font_size": 11,
            "label_font_size": 9,
            "fmt": "%.2f",
        }

    def _add_field_isosurface(self) -> None:
        if hasattr(self, "isosurface_threshold"):
            fraction = self.isosurface_threshold.value() / 100.0
        else:
            fraction = float(
                PARAMS["display"]["initial_isosurface_fraction"]
            )
        surface = self.grid.contour(
            isosurfaces=[fraction],
            scalars=NORMALIZED_FIELD,
        )
        self.actors["field_iso"] = None
        if surface.n_points:
            self.actors["field_iso"] = self.viewport.add_mesh(
                surface,
                color="#fff17a",
                opacity=PARAMS["display"]["isosurface_opacity"],
                name="dashboard_field_iso",
                label="Normalized |Ez| isosurface",
                ambient=0.25,
                diffuse=0.65,
                specular=0.45,
                specular_power=28.0,
                smooth_shading=True,
            )
            self.actors["field_iso"].SetVisibility(False)

    def _create_dashboard_pages(self) -> None:
        self.layer_layout = self._add_page("3D layers, field, and slicing")
        self._create_layer_controls(self.layer_layout)
        self.architecture_layout = self._add_page("Photonic chip architecture")
        self._create_architecture_controls(self.architecture_layout)
        self._create_step1_page()
        self._create_step2_page()
        self._create_step3_page()

    def _add_layer_checkbox(
        self,
        layout: QtWidgets.QVBoxLayout,
        actor_key: str,
        label: str,
        checked: bool,
    ) -> QtWidgets.QCheckBox:
        checkbox = QtWidgets.QCheckBox(label)
        checkbox.setChecked(checked)
        checkbox.toggled.connect(
            lambda visible, key=actor_key: self._set_actor_visibility(
                key, visible
            )
        )
        self.layer_checks[actor_key] = checkbox
        layout.addWidget(checkbox)
        return checkbox

    def _create_layer_controls(self, layout: QtWidgets.QVBoxLayout) -> None:
        self.layer_checks: dict[str, QtWidgets.QCheckBox] = {}
        layout.addWidget(
            QtWidgets.QLabel(
                "Saved Meep grid: "
                f"{self.grid.dimensions[0]} × {self.grid.dimensions[1]} × "
                f"{self.grid.dimensions[2]}"
            )
        )
        model_note = QtWidgets.QLabel(
            "The saved FDTD geometry contains SiN cores in a uniform SiO2 "
            "background. The interaction-zone outline is a display-only guide, "
            "not additional simulated geometry. No SOI stand-in is used."
        )
        model_note.setWordWrap(True)
        layout.addWidget(model_note)

        geometry_group = QtWidgets.QGroupBox("Geometry and field layers")
        geometry_layout = QtWidgets.QVBoxLayout(geometry_group)
        self._add_layer_checkbox(
            geometry_layout, "cladding", "Saved SiO2 cladding/background", False
        )
        self._add_layer_checkbox(
            geometry_layout, "core", "SiN waveguide cores", True
        )
        self._add_layer_checkbox(
            geometry_layout,
            "coupling",
            "Coupling/interaction region highlight (display guide)",
            False,
        )
        self._add_layer_checkbox(
            geometry_layout, "field_slice", "Normalized |Ez| field slice", True
        )
        self._add_layer_checkbox(
            geometry_layout, "field_iso", "Normalized |Ez| isosurface", False
        )
        layout.addWidget(geometry_group)

        slice_group = QtWidgets.QGroupBox("Slice and field display")
        slice_form = QtWidgets.QFormLayout(slice_group)
        self.slice_axis = QtWidgets.QComboBox()
        self.slice_axis.addItems(["X", "Y", "Z"])
        self.slice_axis.setCurrentText(
            PARAMS["display"]["initial_slice_axis"]
        )
        self.slice_axis.currentTextChanged.connect(self._update_field_slice)
        slice_form.addRow("Slice plane normal:", self.slice_axis)

        self.slice_position = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slice_position.setRange(0, 1000)
        self.slice_position.setValue(
            int(PARAMS["display"]["initial_slice_fraction"] * 1000)
        )
        self.slice_position.valueChanged.connect(self._update_field_slice)
        slice_form.addRow("X/Y/Z slice position:", self.slice_position)

        self.field_opacity = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.field_opacity.setRange(5, 100)
        self.field_opacity.setValue(
            int(PARAMS["display"]["field_opacity"] * 100)
        )
        self.field_opacity.valueChanged.connect(self._update_field_opacity)
        slice_form.addRow("|Ez| slice opacity:", self.field_opacity)

        self.isosurface_threshold = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.isosurface_threshold.setRange(5, 95)
        self.isosurface_threshold.setValue(
            int(PARAMS["display"]["initial_isosurface_fraction"] * 100)
        )
        self.isosurface_threshold.valueChanged.connect(
            self._update_isosurface_threshold
        )
        slice_form.addRow("Isosurface threshold (% peak):", self.isosurface_threshold)

        self.iso_opacity = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.iso_opacity.setRange(5, 100)
        self.iso_opacity.setValue(
            int(PARAMS["display"]["isosurface_opacity"] * 100)
        )
        self.iso_opacity.valueChanged.connect(self._update_iso_opacity)
        slice_form.addRow("Isosurface opacity:", self.iso_opacity)

        self.epsilon_threshold = QtWidgets.QDoubleSpinBox()
        self.epsilon_threshold.setRange(
            PARAMS["display"]["permittivity_threshold_min"],
            PARAMS["display"]["permittivity_threshold_max"],
        )
        self.epsilon_threshold.setSingleStep(0.1)
        self.epsilon_threshold.setValue(
            PARAMS["display"]["initial_permittivity_threshold"]
        )
        self.epsilon_threshold.valueChanged.connect(
            self._update_material_threshold
        )
        slice_form.addRow("Core εr threshold:", self.epsilon_threshold)
        layout.addWidget(slice_group)
        layout.addStretch(1)
        self._update_field_slice()
        self._update_isosurface_threshold(
            self.isosurface_threshold.value()
        )

    def _create_architecture_controls(
        self, layout: QtWidgets.QVBoxLayout
    ) -> None:
        ring_count = int(self.step2["inputs"]["physical"]["ring_count"])
        ring_radius_um = (
            self.step2["inputs"]["physical"]["ring_radius_m"] * 1e6
        )
        note = QtWidgets.QLabel(
            "Architecture meshes are schematic display layers, not calibrated "
            "device geometry or FDTD data. The saved Meep volume contains only "
            "a 120 × 45 × 30 straight SiN directional-coupler cell in a "
            f"uniform SiO2 background. The {ring_count}-ring count and "
            f"{ring_radius_um:.2f} µm Step 2 radius are illustrative model "
            "inputs; the drawn CROW, MZI, TFLN, electrodes, fibers, and "
            "interlayer couplers are not simulated or to scale."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        group = QtWidgets.QGroupBox("Architecture layers")
        layer_layout = QtWidgets.QVBoxLayout(group)
        layers = [
            (
                "silica",
                "Layer — SiO2/cladding (schematic only)",
            ),
            (
                "sin",
                f"Si3N4 routing, splitters, and {ring_count} CROW rings (schematic)",
            ),
            (
                "tfln",
                "TFLN active modulator/logic regions (schematic)",
            ),
            (
                "gold",
                "Gold RF, heaters, and bond/SNSPD pads (schematic)",
            ),
            (
                "fiber_couplers",
                "Fiber arrays and vertical interlayer couplers (schematic)",
            ),
        ]
        for key, label in layers:
            row = QtWidgets.QWidget()
            row_layout = QtWidgets.QVBoxLayout(row)
            row_layout.setContentsMargins(0, 2, 0, 2)
            checkbox = QtWidgets.QCheckBox(label)
            checkbox.setChecked(True)
            checkbox.toggled.connect(
                lambda visible, layer_key=key: self._set_architecture_layer_visibility(
                    layer_key, visible
                )
            )
            self.architecture_layer_checks[key] = checkbox
            row_layout.addWidget(checkbox)

            opacity_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
            opacity_slider.setRange(5, 100)
            opacity_slider.setValue(
                int(
                    PARAMS["architecture_view"]["layer_opacity"][key] * 100
                )
            )
            opacity_slider.valueChanged.connect(
                lambda value, layer_key=key: self._set_architecture_layer_opacity(
                    layer_key, value
                )
            )
            self.architecture_opacity_sliders[key] = opacity_slider
            row_layout.addWidget(opacity_slider)
            layer_layout.addWidget(row)
        layout.addWidget(group)

        self.exploded_toggle = QtWidgets.QCheckBox(
            "Explode layers vertically for inspection"
        )
        self.exploded_toggle.setChecked(False)
        self.exploded_toggle.toggled.connect(self._set_architecture_exploded)
        layout.addWidget(self.exploded_toggle)
        layout.addStretch(1)
        self._set_architecture_exploded(False)

    def _set_architecture_layer_visibility(
        self, layer: str, visible: bool
    ) -> None:
        for actor_key in self.architecture_layer_actors[layer]:
            self.actors[actor_key].SetVisibility(bool(visible))
        self.viewport.render()

    def _set_architecture_layer_opacity(
        self, layer: str, value: int
    ) -> None:
        for actor_key in self.architecture_layer_actors[layer]:
            self.actors[actor_key].GetProperty().SetOpacity(value / 100.0)
        self.viewport.render()

    def _set_architecture_exploded(self, exploded: bool) -> None:
        self.architecture_exploded = bool(exploded)
        gap = float(PARAMS["architecture_view"]["explode_spacing"])
        offsets = {
            "architecture_silica": gap,
            "architecture_sin": 2.0 * gap,
            "architecture_tfln": 3.0 * gap,
            "architecture_gold": 4.0 * gap,
            "architecture_fibers": 3.0 * gap,
        }
        for actor_key, offset in offsets.items():
            self.actors[actor_key].SetPosition(
                0.0, 0.0, offset if exploded else 0.0
            )

        old_couplers = self.actors["architecture_couplers"]
        opacity = old_couplers.GetProperty().GetOpacity()
        visible = bool(old_couplers.GetVisibility())
        self.viewport.remove_actor(
            "architecture_couplers",
            reset_camera=False,
            render=False,
        )
        design = PARAMS["architecture_view"]
        passive_z = float(design["passive_plane_z"])
        active_z = float(design["active_bounds"][0][4])
        if exploded:
            passive_z += 2.0 * gap
            active_z += 3.0 * gap
        couplers = self.viewport.add_mesh(
            build_interlayer_couplers(passive_z, active_z),
            color=design["layer_colors"]["coupler"],
            opacity=opacity,
            name="architecture_couplers",
            label="Vertical interlayer couplers (schematic)",
            ambient=0.25,
            diffuse=0.65,
            specular=0.25,
            smooth_shading=True,
        )
        self.actors["architecture_couplers"] = couplers
        layer_check = self.architecture_layer_checks.get("fiber_couplers")
        couplers.SetVisibility(
            bool(visible)
            if layer_check is None
            else layer_check.isChecked() and self.architecture_mode
        )

        if self.architecture_mode:
            self.viewport.remove_bounds_axes()
            self._show_scene_bounds(is_architecture=True)
            self.viewport.reset_camera_clipping_range()
        self.viewport.render()

    def _set_actor_visibility(self, key: str, visible: bool) -> None:
        actor = self.actors.get(key)
        if actor is None:
            return
        actor.SetVisibility(bool(visible))
        self.viewport.render()

    def _set_actor_opacity(self, key: str, value: int) -> None:
        actor = self.actors.get(key)
        if actor is None:
            return
        actor.GetProperty().SetOpacity(value / 100.0)
        self.viewport.render()

    def _replace_actor(self, key: str, mesh: pv.DataSet, **options: Any) -> Any:
        name = f"dashboard_{key}"
        if self.actors.get(key) is not None:
            self.viewport.remove_actor(name, reset_camera=False, render=False)
        actor = self.viewport.add_mesh(mesh, name=name, **options)
        self.actors[key] = actor
        checkbox = getattr(self, "layer_checks", {}).get(key)
        if checkbox is not None:
            actor.SetVisibility(checkbox.isChecked())
        return actor

    def _update_field_slice(self, *_args: Any) -> None:
        del _args
        origin, normal = self._field_slice_origin()
        sliced = self.grid.slice(normal=normal, origin=tuple(origin))
        self._replace_actor(
            "field_slice",
            sliced,
            scalars=NORMALIZED_FIELD,
            clim=(0.0, 1.0),
            cmap=PARAMS["display"]["field_colormap"],
            opacity=self._field_opacity_transfer(),
            scalar_bar_args=self._field_scalar_bar_args(),
        )
        self.viewport.render()

    def _update_field_opacity(self, value: int) -> None:
        del value
        self._update_field_slice()

    def _update_isosurface_threshold(self, value: int) -> None:
        surface = self.grid.contour(
            isosurfaces=[value / 100.0],
            scalars=NORMALIZED_FIELD,
        )
        if surface.n_points == 0:
            if self.actors.get("field_iso") is not None:
                self.viewport.remove_actor(
                    "dashboard_field_iso",
                    reset_camera=False,
                    render=False,
                )
            self.actors["field_iso"] = None
            self.viewport.render()
            return
        self._replace_actor(
            "field_iso",
            surface,
            color="#fff17a",
            opacity=self.iso_opacity.value() / 100.0,
            label="Normalized |Ez| isosurface",
            ambient=0.25,
            diffuse=0.65,
            specular=0.45,
            specular_power=28.0,
            smooth_shading=True,
        )
        self.viewport.render()

    def _update_iso_opacity(self, value: int) -> None:
        actor = self.actors.get("field_iso")
        if actor is not None:
            actor.GetProperty().SetOpacity(value / 100.0)
            self.viewport.render()

    def _update_material_threshold(self, value: float) -> None:
        epsilon = np.asarray(self.grid.point_data["epsilon"])
        core = self.grid.threshold(
            value=(float(value), float(np.max(epsilon))),
            scalars="epsilon",
        ).extract_surface(algorithm="dataset_surface")
        if core.n_points == 0:
            return
        self.core_mesh = core
        self._replace_actor(
            "core",
            core,
            color=PARAMS["display"]["core_color"],
            opacity=PARAMS["display"]["core_opacity"],
            label="SiN waveguide cores",
        )
        self.viewport.render()

    def _create_stage_overlay_checkbox(
        self, layout: QtWidgets.QVBoxLayout, stage: str
    ) -> None:
        checkbox = QtWidgets.QCheckBox(
            "Show this stage's metrics in the 3D viewport"
        )
        self.stage_overlay_checks[stage] = checkbox
        checkbox.toggled.connect(
            lambda visible, key=stage: self._set_stage_overlay(key, visible)
        )
        layout.addWidget(checkbox)

    def _set_stage_overlay(self, stage: str, visible: bool) -> None:
        self.stage_overlay_actors[stage].SetVisibility(bool(visible))
        self.viewport.render()

    def _add_stage_page(
        self,
        title: str,
        sections: list[tuple[str, list[tuple[str, str]]]],
        plot_filename: str,
        stage_key: str,
    ) -> None:
        layout = self._add_page(title)
        for section_title, rows in sections:
            create_metric_group(layout, section_title, rows)
        add_plot_preview(layout, WORKSPACE / plot_filename)
        self._create_stage_overlay_checkbox(layout, stage_key)
        layout.addStretch(1)

    def _create_step1_page(self) -> None:
        physical = self.step1["inputs"]["physical"]
        metrics = self.step1["metrics"]
        self._add_stage_page(
            "Step 1 — QuTiP time-bin CZ",
            [
                (
                    "Model inputs",
                    [
                        (
                            "Time-bin separation",
                            f"{physical['time_bin_separation_s'] * 1e9:.3f} ns",
                        ),
                        (
                            "Gate duration",
                            f"{physical['gate_duration_s'] * 1e9:.3f} ns",
                        ),
                        (
                            "Environmental phase noise",
                            f"σφ_env = {physical['phase_noise_sigma_max_rad']:.3f} rad",
                        ),
                        (
                            "Ideal CZ phase",
                            f"{physical['ideal_cz_phase_rad']:.6f} rad",
                        ),
                        (
                            "Noise model",
                            physical["phase_noise_model"],
                        ),
                    ],
                ),
                (
                    "Saved fidelity metrics",
                    [
                        (
                            "Ideal coupling, zero noise",
                            f"{metrics['fidelity_at_ideal_coupling_and_zero_noise']:.6f}",
                        ),
                        (
                            "Ideal coupling, σφ_env = 0.5 rad",
                            f"{metrics['fidelity_at_ideal_coupling_and_max_noise']:.6f}",
                        ),
                        (
                            "Best sweep point",
                            f"{metrics['best_grid_point']['average_gate_fidelity']:.6f}",
                        ),
                    ],
                ),
            ],
            PARAMS["files"]["step1_plot"],
            "step1",
        )

    def _create_step2_page(self) -> None:
        physical = self.step2["inputs"]["physical"]
        peak = self.step2["metrics"]["peak_group_index"]
        dispersion = self.step2["metrics"]["beta2_bounds_ps2_per_km"]
        derived = self.step2["derived_parameters"]
        self._add_stage_page(
            "Step 2 — SAX CROW dispersion",
            [
                (
                    "CROW inputs",
                    [
                        ("Ring count", str(physical["ring_count"])),
                        (
                            "Ring radius",
                            f"{physical['ring_radius_m'] * 1e6:.4f} µm",
                        ),
                        ("Effective index", f"{physical['effective_index']:.3f}"),
                        (
                            "Ring-to-ring field coupling",
                            f"{physical['ring_to_ring_field_coupling']:.4f}",
                        ),
                        (
                            "SiN propagation loss",
                            f"{physical['sin_waveguide_loss_db_per_m']:.3g} dB/m",
                        ),
                    ],
                ),
                (
                    "Saved dispersion and delay metrics",
                    [
                        (
                            "Peak group index",
                            f"{peak['value']:.3f} at {peak['wavelength_nm']:.2f} nm",
                        ),
                        (
                            "Transmission at peak",
                            f"{peak['crow_power_transmission']:.3f}",
                        ),
                        (
                            "β₂ bounds (transmission-qualified)",
                            f"{dispersion['minimum']:.3e} to "
                            f"{dispersion['maximum']:.3e} ps²/km",
                        ),
                        (
                            "Source-MZI group delay",
                            f"{derived['source_mzi_group_delay_s'] * 1e9:.3f} ns",
                        ),
                        (
                            "Source-MZI path difference",
                            f"{derived['source_mzi_path_difference_m']:.6f} m",
                        ),
                    ],
                ),
            ],
            PARAMS["files"]["step2_plot"],
            "step2",
        )

    def _create_step3_page(self) -> None:
        physical = self.step3["inputs"]["physical"]
        simulation = self.step3["inputs"]["simulation"]
        metrics = self.step3["metrics"]
        shape = self.step3["derived"]["field_array_shape_xyz"]
        self._add_stage_page(
            "Step 3 — Meep single-cell 3D FDTD",
            [
                (
                    "Saved model and grid",
                    [
                        ("Wavelength", f"{physical['wavelength_um']:.3f} µm"),
                        (
                            "Waveguide core index",
                            f"{physical['sin_core_index_illustrative']:.3f} (illustrative)",
                        ),
                        (
                            "Waveguide cross-section",
                            f"{physical['waveguide_width_um_illustrative']:.2f} × "
                            f"{physical['waveguide_height_um_illustrative']:.2f} µm",
                        ),
                        (
                            "Inter-waveguide gap",
                            f"{physical['waveguide_gap_um_illustrative']:.2f} µm (illustrative)",
                        ),
                        (
                            "Grid / resolution",
                            f"{' × '.join(str(value) for value in shape)}; "
                            f"{simulation['resolution_pixels_per_um']} px/µm",
                        ),
                    ],
                ),
                (
                    "Saved field metrics",
                    [
                        (
                            "Peak |Ez|",
                            f"{metrics['peak_abs_ez_arbitrary_units']:.3e} arbitrary units",
                        ),
                        (
                            "Relative permittivity range",
                            f"{metrics['epsilon_min']:.4f}–{metrics['epsilon_max']:.4f}",
                        ),
                        (
                            "Geometry scope",
                            "Single straight coupled-waveguide cell; not a full ring CROW.",
                        ),
                    ],
                ),
            ],
            PARAMS["files"]["step3_plot"],
            "step3",
        )

    def closeEvent(self, event: Any) -> None:
        self.viewport.close()
        super().closeEvent(event)


def main() -> None:
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")
    dashboard = PhotonicDashboard()
    combined_status = {key: [] for key in (
        "PASS",
        "FAIL / BELOW TARGET",
        "BOTTLENECK / ASSUMPTION",
    )}
    for stage_name, report in (
        ("QuTiP", dashboard.step1),
        ("SAX", dashboard.step2),
        ("Meep", dashboard.step3),
    ):
        for key, items in report.get("status", {}).items():
            if key in combined_status:
                combined_status[key].extend(
                    f"{stage_name}: {item}" for item in items
                )
    own_status = status_report(
        ["Dashboard loaded saved stage artifacts; no simulations were rerun."],
        [
            "A dashboard display is not a physical acceptance test; missing or "
            "unverified stage targets remain unverified."
        ],
        [
            "The architecture and interlayer routing view is schematic and not "
            "simulation geometry or a GDS-derived layout."
        ],
    )
    for key, items in own_status.items():
        combined_status[key].extend(items)
    if not any(
        report.get("status")
        for report in (dashboard.step1, dashboard.step2, dashboard.step3)
    ):
        combined_status["FAIL / BELOW TARGET"].append(
            "One or more saved summaries have no explicit stage status report."
        )
    print_status(combined_status)
    dashboard.show()
    app.exec_()


if __name__ == "__main__":
    main()
