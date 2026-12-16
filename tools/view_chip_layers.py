"""Show baseline-derived XY layer outlines in OCP CAD Viewer; not a mask."""

from __future__ import annotations

import sys
from pathlib import Path

from build123d import (
    Align,
    Box,
    Compound,
    Cylinder,
    FontStyle,
    Pos,
    Text,
    TextAlign,
    Torus,
)
from ocp_vscode import (
    Camera,
    StudioBackground,
    StudioEnvironment,
    StudioToneMapping,
    show,
)
from threejs_materials import PbrProperties, PbrValues
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config.project_status import print_status, status_report


LAYER_NAMES = (
    "Layer_1_SiO2_Buffer",
    "Layer_2_Si3N4_CROW_Bus",
    "Layer_3_TFLN_Active_Logic",
    "Layer_4_RF_Electrodes",
)
BUFFER_COLOR = "#C2DDE0"
CROW_COLOR = "#0E8A8A"
TFLN_COLOR = "#6D5DF6"
ELECTRODE_COLOR = "#D4AF37"
DISCLAIMER_COLOR = "#D1E0E5"
LAYER_COLORS = (BUFFER_COLOR, CROW_COLOR, TFLN_COLOR, ELECTRODE_COLOR)
LAYER_OPACITIES = (0.28, 1.0, 0.65, 1.0)
DISCLAIMER_NAME = "DISPLAY DISCLAIMER"
DISCLAIMER_TEXT = (
    "Z thicknesses / separation: illustrative display values only\n"
    "Not a fabrication mask or verified simulation."
)
DISCLAIMER_MARGIN_UM = 8.0
CAMERA_EDGE_COLOR = "#536B73"
DISPLAY_Z = {
    "buffer": 0.0,
    "crow": 4.0,
    "tfln": 8.0,
    "electrodes": 12.0,
}
DISPLAY_THICKNESS_UM = {
    "buffer": 1.0,
    "tfln": 1.0,
    "electrodes": 0.8,
}


def pbr_material(
    name: str,
    color: tuple[float, float, float],
    *,
    opacity: float = 1.0,
    metalness: float = 0.0,
    roughness: float = 0.5,
    **properties: float | list[float],
) -> PbrProperties:
    return PbrProperties(
        id=name,
        name=name,
        source="project-visual",
        url="",
        license="",
        values=PbrValues(
            color=list(color),
            metalness=metalness,
            roughness=roughness,
            opacity=opacity,
            transparent=opacity < 1.0,
            **properties,
        ),
    )


BUFFER_MATERIAL = pbr_material(
    "Illustrative SiO2 glass",
    (0.761, 0.867, 0.878),
    opacity=0.28,
    roughness=0.18,
    ior=1.46,
    transmission=0.2,
)
CROW_MATERIAL = pbr_material(
    "Illustrative Si3N4 teal",
    (0.055, 0.541, 0.541),
    metalness=0.42,
    roughness=0.2,
    clearcoat=0.35,
    clearcoat_roughness=0.16,
    iridescence=0.18,
    iridescence_thickness_range=[100.0, 360.0],
)
TFLN_MATERIAL = pbr_material(
    "Illustrative TFLN violet",
    (0.427, 0.365, 0.965),
    opacity=0.65,
    roughness=0.24,
    clearcoat=0.2,
    clearcoat_roughness=0.2,
)
ELECTRODE_MATERIAL = pbr_material(
    "Illustrative RF gold",
    (0.831, 0.686, 0.216),
    metalness=0.88,
    roughness=0.28,
    anisotropy=0.3,
    clearcoat=0.4,
    clearcoat_roughness=0.14,
)
LAYER_MATERIALS = (
    BUFFER_MATERIAL,
    CROW_MATERIAL,
    TFLN_MATERIAL,
    ELECTRODE_MATERIAL,
)
DISCLAIMER_MATERIAL = pbr_material(
    "Display-only disclaimer",
    (0.82, 0.88, 0.91),
    roughness=0.7,
)


def load_layout_baseline() -> dict:
    config_path = PROJECT_ROOT / "config" / "baseline_params.yaml"
    with config_path.open("r", encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)
    return config["initial_layout_baseline"]


def build_layers(
    baseline: dict | None = None,
) -> tuple[Compound, Compound, Compound, Compound]:
    """Build four independent visual objects using baseline XY dimensions."""
    baseline = baseline or load_layout_baseline()
    footprint = baseline["buffer_footprint"]
    crow = baseline["sin_crow_bus_geometry"]
    tfln = baseline["tfln_active_logic_geometry"]
    electrodes = baseline["rf_electrode_geometry"]

    origin_x_um, origin_y_um = (float(value) for value in baseline["origin_um"])
    footprint_width_um = float(footprint["width_um"])
    footprint_height_um = float(footprint["height_um"])
    center_x_um = origin_x_um + footprint_width_um / 2.0
    center_y_um = origin_y_um + footprint_height_um / 2.0
    ring_count = int(baseline["ring_count"])
    if int(crow["ring_count"]) != ring_count:
        raise ValueError("Viewer and CROW layout ring counts do not match.")

    first_ring_x_um = center_x_um - (
        (ring_count - 1) * float(crow["ring_center_pitch_um"]) / 2.0
    )
    ring_centers_x_um = [
        first_ring_x_um + index * float(crow["ring_center_pitch_um"])
        for index in range(ring_count)
    ]

    buffer_layer = Compound(
        children=[
            Pos(center_x_um, center_y_um, DISPLAY_Z["buffer"])
            * Box(
                footprint_width_um,
                footprint_height_um,
                DISPLAY_THICKNESS_UM["buffer"],
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )
        ]
    )

    radius_um = float(crow["ring_radius_um"])
    waveguide_width_um = float(crow["waveguide_width_um"])
    ring_z_um = DISPLAY_Z["crow"] + waveguide_width_um / 2.0
    rings = [
        Pos(x_um, center_y_um, ring_z_um)
        * Torus(radius_um, waveguide_width_um / 2.0)
        for x_um in ring_centers_x_um
    ]
    bus_offset_um = (
        radius_um
        + waveguide_width_um
        + float(crow["bus_to_ring_edge_gap_um"])
    )
    buses = [
        Pos(center_x_um, center_y_um + y_sign * bus_offset_um, ring_z_um)
        * Cylinder(
            waveguide_width_um / 2.0,
            float(crow["bus_length_um"]),
            align=(Align.CENTER, Align.CENTER, Align.CENTER),
            rotation=(0, 90, 0),
        )
        for y_sign in (-1.0, 1.0)
    ]
    crow_layer = Compound(children=[*rings, *buses])

    active_width_um = float(tfln["region_width_um"])
    active_height_um = float(tfln["region_height_um"])
    active_regions = [
        Pos(x_um, center_y_um, DISPLAY_Z["tfln"])
        * Box(
            active_width_um,
            active_height_um,
            DISPLAY_THICKNESS_UM["tfln"],
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        )
        for x_um in ring_centers_x_um
    ]
    active_layer = Compound(children=active_regions)

    rail_width_um = float(electrodes["rail_width_um"])
    rail_length_um = float(electrodes["rail_length_um"])
    rail_left_um = center_x_um - rail_length_um / 2.0
    rail_right_um = center_x_um + rail_length_um / 2.0
    electrode_shapes = []
    for offset_um in electrodes["rail_center_offsets_from_cell_y_um"]:
        rail_center_y_um = center_y_um + float(offset_um)
        electrode_shapes.append(
            Pos(center_x_um, rail_center_y_um, DISPLAY_Z["electrodes"])
            * Box(
                rail_length_um,
                rail_width_um,
                DISPLAY_THICKNESS_UM["electrodes"],
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )
        )
        for pad_center_x_um in (
            rail_left_um - float(electrodes["end_pad_length_x_um"]) / 2.0,
            rail_right_um + float(electrodes["end_pad_length_x_um"]) / 2.0,
        ):
            electrode_shapes.append(
                Pos(
                    pad_center_x_um,
                    rail_center_y_um,
                    DISPLAY_Z["electrodes"],
                )
                * Box(
                    float(electrodes["end_pad_length_x_um"]),
                    float(electrodes["end_pad_width_y_um"]),
                    DISPLAY_THICKNESS_UM["electrodes"],
                    align=(Align.CENTER, Align.CENTER, Align.MIN),
                )
            )
    electrode_layer = Compound(children=electrode_shapes)
    return buffer_layer, crow_layer, active_layer, electrode_layer


def build_disclaimer(baseline: dict) -> Text:
    """Place the viewer-only note below the slab and away from the origin edge."""
    footprint = baseline["buffer_footprint"]
    origin_x_um, origin_y_um = (float(value) for value in baseline["origin_um"])
    note = Text(
        DISCLAIMER_TEXT,
        font_size=4.0,
        font="Arial",
        font_style=FontStyle.BOLD,
        text_align=(TextAlign.LEFT, TextAlign.BOTTOM),
        align=(Align.MIN, Align.MIN),
    )
    note_bounds = note.bounding_box()
    note_x_um = (
        origin_x_um
        + float(footprint["width_um"])
        - note_bounds.size.X
        - DISCLAIMER_MARGIN_UM
    )
    note_y_um = origin_y_um - note_bounds.size.Y - DISCLAIMER_MARGIN_UM
    if note_x_um < origin_x_um:
        raise ValueError("Disclaimer text does not fit alongside the footprint.")

    return Pos(
        note_x_um,
        note_y_um,
        DISPLAY_Z["electrodes"] + DISPLAY_THICKNESS_UM["electrodes"] + 0.2,
    ) * note


def camera_target(baseline: dict) -> tuple[float, float, float]:
    """Aim at the footprint center and the midpoint of the display-only stack."""
    footprint = baseline["buffer_footprint"]
    origin_x_um, origin_y_um = (float(value) for value in baseline["origin_um"])
    min_z_um = DISPLAY_Z["buffer"]
    max_z_um = DISPLAY_Z["electrodes"] + DISPLAY_THICKNESS_UM["electrodes"]
    return (
        origin_x_um + float(footprint["width_um"]) / 2.0,
        origin_y_um + float(footprint["height_um"]) / 2.0,
        (min_z_um + max_z_um) / 2.0,
    )


def main() -> None:
    baseline = load_layout_baseline()
    layers = build_layers(baseline)
    disclaimer = build_disclaimer(baseline)
    if len(layers) != len(LAYER_NAMES):
        raise RuntimeError("The layer viewer must build exactly four named layers.")

    print_status(
        status_report(
            [
                "Four separate OCP objects were built from the saved 500 x 250 um "
                "XY footprint and illustrative 4-ring baseline, with a separate "
                "viewer-only disclaimer annotation."
            ],
            [
                "No mask checks, electromagnetic/RF simulation results, or hardware "
                "targets are evaluated by this viewer."
            ],
            [
                "The layer colors and PBR materials are visual styling only, not "
                "measured material properties.",
                "XY dimensions reflect the illustrative baseline only; displayed Z "
                "thicknesses and separation are arbitrary and do not represent "
                "physical vertical alignment or a validated layer stack.",
                "This is an interactive visual twin, not a fabrication mask or "
                "verified optical/RF simulation. The disclaimer annotation is not "
                "part of any GDS layer.",
                "OCP: <port>-DEBUG indicates the extension's visual-watch mode "
                "(watchByDefault); it does not disable normal show() rendering. "
                "Use Run Without Debugging for ordinary script execution.",
                "No per-layer KLayout GDS files are generated.",
            ],
        )
    )
    show(
        *layers,
        disclaimer,
        names=[*LAYER_NAMES, DISCLAIMER_NAME],
        colors=[*LAYER_COLORS, DISCLAIMER_COLOR],
        alphas=[*LAYER_OPACITIES, 1.0],
        materials=[*LAYER_MATERIALS, DISCLAIMER_MATERIAL],
        target=camera_target(baseline),
        reset_camera=Camera.RESET,
        axes=True,
        grid=True,
        center_grid=True,
        ortho=True,
        orbit_control=True,
        rotate_speed=0.85,
        pan_speed=0.9,
        zoom_speed=0.9,
        cursor_pivot=True,
        zoom_to_cursor=True,
        tree_width=360,
        studio_environment=StudioEnvironment.CLEAN_SOFTBOX,
        studio_background=StudioBackground.GRADIENT_DARK,
        studio_tone_mapping=StudioToneMapping.ACES,
        studio_env_intensity=1.15,
        studio_shadow_intensity=0.45,
        studio_shadow_softness=0.3,
        studio_ao_intensity=0.55,
        ambient_intensity=0.9,
        direct_intensity=1.15,
        default_edgecolor=CAMERA_EDGE_COLOR,
        deviation=0.02,
        angular_tolerance=0.08,
    )


if __name__ == "__main__":
    main()
