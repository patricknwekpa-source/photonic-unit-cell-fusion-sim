"""Write illustrative TFLN active-region windows on GDS layer 3/0 only."""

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
    crow = baseline["sin_crow_bus_geometry"]
    tfln = baseline["tfln_active_logic_geometry"]
    ring_count = int(baseline["ring_count"])
    if int(crow["ring_count"]) != ring_count:
        raise ValueError("Si3N4 CROW ring count differs from the initial layout baseline.")

    origin_x_um, origin_y_um = (float(value) for value in baseline["origin_um"])
    footprint_width_um = float(footprint["width_um"])
    footprint_height_um = float(footprint["height_um"])
    region_width_um = float(tfln["region_width_um"])
    region_height_um = float(tfln["region_height_um"])
    pitch_um = float(crow["ring_center_pitch_um"])
    dbu_um = float(baseline["gds_database_unit_um"])

    if min(
        footprint_width_um,
        footprint_height_um,
        region_width_um,
        region_height_um,
        pitch_um,
        dbu_um,
    ) <= 0.0:
        raise ValueError("Footprint, active-region, pitch, and DBU values must be positive.")
    if region_width_um > pitch_um:
        raise ValueError("Adjacent TFLN windows would overlap at the configured ring pitch.")

    center_x_um = origin_x_um + footprint_width_um / 2.0
    center_y_um = origin_y_um + footprint_height_um / 2.0
    first_ring_x_um = center_x_um - (ring_count - 1) * pitch_um / 2.0
    half_width_um = region_width_um / 2.0
    half_height_um = region_height_um / 2.0

    expected_boxes: list[tuple[float, float, float, float]] = []
    for index in range(ring_count):
        ring_x_um = first_ring_x_um + index * pitch_um
        expected_boxes.append(
            (
                ring_x_um - half_width_um,
                center_y_um - half_height_um,
                ring_x_um + half_width_um,
                center_y_um + half_height_um,
            )
        )
    if any(
        left < origin_x_um
        or right > origin_x_um + footprint_width_um
        or bottom < origin_y_um
        or top > origin_y_um + footprint_height_um
        for left, bottom, right, top in expected_boxes
    ):
        raise ValueError("A TFLN active region falls outside the configured footprint.")

    layout = kdb.Layout()
    layout.dbu = dbu_um
    cell = layout.create_cell("LAYER3_TFLN_ACTIVE_LOGIC")
    layer_index = layout.layer(
        int(tfln["gds_layer"]),
        int(tfln["gds_datatype"]),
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

    output_path = PROJECT_ROOT / tfln["gds_output"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    layout.write(str(output_path))

    saved_layout = kdb.Layout()
    saved_layout.read(str(output_path))
    layer_indexes = list(saved_layout.layer_indexes())
    if len(layer_indexes) != 1:
        raise RuntimeError(f"Expected exactly one GDS layer; found {len(layer_indexes)}.")
    saved_layer_info = saved_layout.get_info(layer_indexes[0])
    expected_layer = (int(tfln["gds_layer"]), int(tfln["gds_datatype"]))
    if (saved_layer_info.layer, saved_layer_info.datatype) != expected_layer:
        raise RuntimeError(
            "GDS layer mismatch: expected 3/0, found "
            f"{saved_layer_info.layer}/{saved_layer_info.datatype}."
        )

    top_cells = list(saved_layout.top_cells())
    if len(top_cells) != 1:
        raise RuntimeError(f"Expected one top cell; found {len(top_cells)}.")
    saved_shapes = list(top_cells[0].shapes(layer_indexes[0]).each())
    if len(saved_shapes) != ring_count or not all(shape.is_box() for shape in saved_shapes):
        raise RuntimeError(f"Expected exactly {ring_count} rectangular active regions.")
    actual_boxes = {
        (
            shape.box.left,
            shape.box.bottom,
            shape.box.right,
            shape.box.top,
        )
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
        raise RuntimeError("Read-back active-region bounds differ from the configured baseline.")

    print_status(
        status_report(
            [
                f"Wrote and read back {output_path.relative_to(PROJECT_ROOT)}.",
                f"Verified only GDS layer {saved_layer_info.layer}/{saved_layer_info.datatype}, "
                f"with {len(saved_shapes)} active-region rectangles.",
                f"All regions are within the illustrative "
                f"{footprint_width_um:g} x {footprint_height_um:g} um footprint.",
            ],
            [
                "No foundry DRC, verified optical coupling, vertical-stack alignment, "
                "electro-optic performance, or fabrication acceptance target was evaluated.",
            ],
            [
                baseline["status"],
                "The TFLN regions are illustrative XY windows over the Si3N4 ring centers; "
                "they do not imply a verified hybrid integration or optical mode overlap.",
                "This file contains TFLN active-region placeholders only on 3/0; it does "
                "not contain SiO2, Si3N4, or RF-electrode geometry.",
                "Simulation results and the existing 8-ring SAX baseline are unchanged.",
            ],
        )
    )
    return output_path


if __name__ == "__main__":
    generate_gds()
