"""Write only the illustrative SiO2 buffer rectangle on GDS layer 1/0."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import sys

import klayout.db as kdb
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config.project_status import print_status, status_report


def _dbu_coordinate(value_um: float, dbu_um: float) -> int:
    """Convert microns to integer database units without silent rounding."""
    scaled = Decimal(str(value_um)) / Decimal(str(dbu_um))
    if scaled != scaled.to_integral_value():
        raise ValueError(
            f"Coordinate {value_um} um is not on the {dbu_um} um DBU grid."
        )
    return int(scaled)


def generate_gds() -> Path:
    """Create and read back a single-cell, single-shape GDS file."""
    config_path = PROJECT_ROOT / "config" / "baseline_params.yaml"
    with config_path.open("r", encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)

    baseline = config["initial_layout_baseline"]
    footprint = baseline["buffer_footprint"]
    if footprint["shape"] != "rectangle":
        raise ValueError("This script supports only the configured rectangle footprint.")

    x0_um, y0_um = (float(value) for value in baseline["origin_um"])
    width_um = float(footprint["width_um"])
    height_um = float(footprint["height_um"])
    dbu_um = float(baseline["gds_database_unit_um"])
    if width_um <= 0.0 or height_um <= 0.0 or dbu_um <= 0.0:
        raise ValueError("Footprint dimensions and GDS DBU must be positive.")

    left = _dbu_coordinate(x0_um, dbu_um)
    bottom = _dbu_coordinate(y0_um, dbu_um)
    right = _dbu_coordinate(x0_um + width_um, dbu_um)
    top = _dbu_coordinate(y0_um + height_um, dbu_um)

    layout = kdb.Layout()
    layout.dbu = dbu_um
    cell = layout.create_cell("LAYER1_SIO2_BUFFER")
    layer_index = layout.layer(
        int(footprint["gds_layer"]),
        int(footprint["gds_datatype"]),
    )
    cell.shapes(layer_index).insert(kdb.Box(left, bottom, right, top))

    output_path = PROJECT_ROOT / baseline["gds_output"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    layout.write(str(output_path))

    saved_layout = kdb.Layout()
    saved_layout.read(str(output_path))
    layer_indexes = list(saved_layout.layer_indexes())
    if len(layer_indexes) != 1:
        raise RuntimeError(f"Expected exactly one GDS layer; found {len(layer_indexes)}.")
    layer_info = saved_layout.get_info(layer_indexes[0])
    if (layer_info.layer, layer_info.datatype) != (
        int(footprint["gds_layer"]),
        int(footprint["gds_datatype"]),
    ):
        raise RuntimeError(
            "GDS layer mismatch: expected 1/0, found "
            f"{layer_info.layer}/{layer_info.datatype}."
        )

    top_cells = list(saved_layout.top_cells())
    if len(top_cells) != 1:
        raise RuntimeError(f"Expected one top cell; found {len(top_cells)}.")
    saved_cell = top_cells[0]
    saved_shapes = list(saved_cell.shapes(layer_indexes[0]).each())
    if len(saved_shapes) != 1 or not saved_shapes[0].is_box():
        raise RuntimeError("Expected exactly one rectangular shape in the GDS.")
    expected_box = kdb.Box(left, bottom, right, top)
    if saved_shapes[0].box != expected_box:
        raise RuntimeError(
            f"GDS bounds differ from configured footprint: {saved_shapes[0].box}."
        )

    print_status(
        status_report(
            [
                f"Wrote and read back {output_path.relative_to(PROJECT_ROOT)}.",
                f"Verified exactly one rectangle on GDS layer "
                f"{layer_info.layer}/{layer_info.datatype}, with bounds "
                f"({x0_um}, {y0_um}) to ({x0_um + width_um}, {y0_um + height_um}) um.",
            ],
            [
                "No foundry DRC, cross-layer clearance, optical performance, or "
                "fabrication acceptance target was evaluated.",
            ],
            [
                baseline["status"],
                "The 4-ring count and footprint are illustrative; no CROW bus, "
                "TFLN, or electrode geometry is present in this GDS.",
                "The existing 8-ring SAX simulation and its results are unchanged.",
            ],
        )
    )
    return output_path


if __name__ == "__main__":
    generate_gds()
