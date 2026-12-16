"""Write illustrative RF electrode rectangles on GDS layer 4/0 only."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import sys

import klayout.db as kdb
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config.project_status import print_status, status_report


def _dbu_coordinate(value_um: float, dbu_um: float) -> int:
    """Convert microns to the nearest integer GDS database unit."""
    scaled = Decimal(str(value_um)) / Decimal(str(dbu_um))
    return int(scaled.to_integral_value(rounding=ROUND_HALF_UP))


def generate_gds() -> Path:
    config_path = PROJECT_ROOT / "config" / "baseline_params.yaml"
    with config_path.open("r", encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)

    baseline = config["initial_layout_baseline"]
    footprint = baseline["buffer_footprint"]
    electrodes = baseline["rf_electrode_geometry"]
    rail_count = int(electrodes["rail_count"])
    if rail_count != 2:
        raise ValueError("This illustrative control-electrode layout expects two rails.")

    origin_x_um, origin_y_um = (float(value) for value in baseline["origin_um"])
    footprint_width_um = float(footprint["width_um"])
    footprint_height_um = float(footprint["height_um"])
    rail_length_um = float(electrodes["rail_length_um"])
    rail_width_um = float(electrodes["rail_width_um"])
    pad_length_x_um = float(electrodes["end_pad_length_x_um"])
    pad_width_y_um = float(electrodes["end_pad_width_y_um"])
    rail_offsets_um = [
        float(value)
        for value in electrodes["rail_center_offsets_from_cell_y_um"]
    ]
    dbu_um = float(baseline["gds_database_unit_um"])

    if len(rail_offsets_um) != rail_count:
        raise ValueError("The number of configured rail offsets must equal rail_count.")
    if min(
        footprint_width_um,
        footprint_height_um,
        rail_length_um,
        rail_width_um,
        pad_length_x_um,
        pad_width_y_um,
        dbu_um,
    ) <= 0.0:
        raise ValueError("Footprint, electrode, pad, and DBU dimensions must be positive.")
    if rail_length_um + 2.0 * pad_length_x_um > footprint_width_um:
        raise ValueError("Electrode rails and end pads exceed the footprint width.")

    cell_center_x_um = origin_x_um + footprint_width_um / 2.0
    cell_center_y_um = origin_y_um + footprint_height_um / 2.0
    rail_left_um = cell_center_x_um - rail_length_um / 2.0
    rail_right_um = cell_center_x_um + rail_length_um / 2.0
    expected_boxes: list[tuple[float, float, float, float]] = []
    for offset_um in rail_offsets_um:
        rail_center_y_um = cell_center_y_um + offset_um
        rail_bottom_um = rail_center_y_um - rail_width_um / 2.0
        rail_top_um = rail_center_y_um + rail_width_um / 2.0
        pad_bottom_um = rail_center_y_um - pad_width_y_um / 2.0
        pad_top_um = rail_center_y_um + pad_width_y_um / 2.0
        expected_boxes.extend(
            [
                (rail_left_um, rail_bottom_um, rail_right_um, rail_top_um),
                (
                    rail_left_um - pad_length_x_um,
                    pad_bottom_um,
                    rail_left_um,
                    pad_top_um,
                ),
                (
                    rail_right_um,
                    pad_bottom_um,
                    rail_right_um + pad_length_x_um,
                    pad_top_um,
                ),
            ]
        )

    if any(
        left < origin_x_um
        or right > origin_x_um + footprint_width_um
        or bottom < origin_y_um
        or top > origin_y_um + footprint_height_um
        for left, bottom, right, top in expected_boxes
    ):
        raise ValueError("Configured electrode geometry falls outside the footprint.")

    layout = kdb.Layout()
    layout.dbu = dbu_um
    cell = layout.create_cell("LAYER4_RF_ELECTRODES")
    layer_index = layout.layer(
        int(electrodes["gds_layer"]),
        int(electrodes["gds_datatype"]),
    )
    for left, bottom, right, top in expected_boxes:
        cell.shapes(layer_index).insert(
            kdb.Box(
                _dbu_coordinate(left, dbu_um),
                _dbu_coordinate(bottom, dbu_um),
                _dbu_coordinate(right, dbu_um),
                _dbu_coordinate(top, dbu_um),
            )
        )

    output_path = PROJECT_ROOT / electrodes["gds_output"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    layout.write(str(output_path))

    saved_layout = kdb.Layout()
    saved_layout.read(str(output_path))
    layer_indexes = list(saved_layout.layer_indexes())
    if len(layer_indexes) != 1:
        raise RuntimeError(f"Expected exactly one GDS layer; found {len(layer_indexes)}.")
    saved_layer_info = saved_layout.get_info(layer_indexes[0])
    expected_layer = (int(electrodes["gds_layer"]), int(electrodes["gds_datatype"]))
    if (saved_layer_info.layer, saved_layer_info.datatype) != expected_layer:
        raise RuntimeError(
            "GDS layer mismatch: expected 4/0, found "
            f"{saved_layer_info.layer}/{saved_layer_info.datatype}."
        )

    top_cells = list(saved_layout.top_cells())
    if len(top_cells) != 1:
        raise RuntimeError(f"Expected one top cell; found {len(top_cells)}.")
    saved_shapes = list(top_cells[0].shapes(layer_indexes[0]).each())
    if len(saved_shapes) != len(expected_boxes) or not all(
        shape.is_box() for shape in saved_shapes
    ):
        raise RuntimeError(
            f"Expected {len(expected_boxes)} rectangular electrode shapes."
        )
    actual_boxes = {
        (shape.box.left, shape.box.bottom, shape.box.right, shape.box.top)
        for shape in saved_shapes
    }
    expected_boxes_dbu = {
        (
            _dbu_coordinate(left, dbu_um),
            _dbu_coordinate(bottom, dbu_um),
            _dbu_coordinate(right, dbu_um),
            _dbu_coordinate(top, dbu_um),
        )
        for left, bottom, right, top in expected_boxes
    }
    if actual_boxes != expected_boxes_dbu:
        raise RuntimeError("Read-back electrode bounds differ from the configured baseline.")

    print_status(
        status_report(
            [
                f"Wrote and read back {output_path.relative_to(PROJECT_ROOT)}.",
                f"Verified only GDS layer {saved_layer_info.layer}/{saved_layer_info.datatype}, "
                f"with {len(saved_shapes)} electrode rail/pad rectangles.",
                f"All electrode shapes are within the illustrative "
                f"{footprint_width_um:g} x {footprint_height_um:g} um footprint.",
            ],
            [
                "No foundry DRC, RF impedance, electrical continuity test, vertical alignment, "
                "RF/optical performance, or fabrication acceptance target was evaluated.",
            ],
            [
                baseline["status"],
                "Rail and pad dimensions/positions are illustrative XY placeholders, not "
                "a verified electrode design or RF feed network.",
                "This file contains electrode placeholders only on 4/0; it does not contain "
                "SiO2, Si3N4, or TFLN geometry.",
                "Simulation results and GitHub are unchanged.",
            ],
        )
    )
    return output_path


if __name__ == "__main__":
    generate_gds()
