#!/usr/bin/env python3
"""Add CORNERSTONE's pinned standard heater as an isolated test coupon.

The upstream Heater cell is a straight thermo-optic phase-shifter reference.
This script places eight copies in a dedicated process-characterization area;
it does NOT claim that these cells are per-ring heaters or that the ring array
has been thermally tuned. The original optical-only candidate is preserved.
"""

from __future__ import annotations

import hashlib
import json
import math
import urllib.request
from pathlib import Path
from typing import Any

import gdstk
import yaml

ROOT = Path(__file__).resolve().parents[1]
PROCESS_PATH = ROOT / "config" / "open_pdk_target.yaml"
ARCH_PATH = ROOT / "config" / "open_pdk_architecture.yaml"
OPTICAL_MASTER = ROOT / "gds" / "open_pdk_sin300" / "Cell0_INSTITUTION_PENDING_CANDIDATE.gds"
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"

HEATER_PATH = "SiN300/components/Heater.gds"
HEATER_CELL_NAME = "Heater"
HEATER_GIT_BLOB_SHA = "354dbeae9cbbf9a6c99065137fc5b3db0259448d"
UPSTREAM_COMMIT = "8ee990c9cfe779afababc51a16a87ba64b7daee1"
HEATER_RAW_URL = (
    "https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/"
    f"{UPSTREAM_COMMIT}/{HEATER_PATH}"
)

MASTER_CELL_NAME = "Cell0_INSTITUTION_PENDING_HEATER_TEST_CANDIDATE"
MASTER_FILE = OUT_DIR / f"{MASTER_CELL_NAME}.gds"
L39_FILE = OUT_DIR / "layer_39_tin_heater_test_coupons_candidate.gds"
L41_FILE = OUT_DIR / "layer_41_al_contact_test_coupons_candidate.gds"
MANIFEST_FILE = OUT_DIR / "sin300_heater_test_coupon_manifest.json"
GRID_UM = 0.001


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def fetch_official_heater(destination: Path) -> dict[str, Any]:
    request = urllib.request.Request(
        HEATER_RAW_URL,
        headers={"User-Agent": "photonic-unit-cell-fusion-sim/PDK-audit"},
    )
    last_error: Exception | None = None
    for _attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                data = response.read()
            actual = git_blob_sha(data)
            if actual != HEATER_GIT_BLOB_SHA:
                raise RuntimeError(
                    "CORNERSTONE Heater.gds Git blob SHA mismatch: "
                    f"expected {HEATER_GIT_BLOB_SHA}, got {actual}."
                )
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            return {
                "path": HEATER_PATH,
                "url": HEATER_RAW_URL,
                "upstream_commit": UPSTREAM_COMMIT,
                "expected_git_blob_sha": HEATER_GIT_BLOB_SHA,
                "actual_git_blob_sha": actual,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
            }
        except Exception as exc:
            last_error = exc
            if isinstance(exc, RuntimeError):
                raise
    raise RuntimeError("Could not fetch the pinned CORNERSTONE Heater.gds.") from last_error


def export_layer(
    polygons: list[gdstk.Polygon],
    layer: int,
    cell_name: str,
    output_path: Path,
) -> int:
    library = gdstk.Library(
        f"CORNERSTONE_SIN300_LAYER_{layer}_HEATER_COUPON",
        unit=1e-6,
        precision=1e-9,
    )
    cell = library.new_cell(cell_name)
    selected = [
        polygon.copy()
        for polygon in polygons
        if polygon.layer == layer and polygon.datatype == 0
    ]
    if not selected:
        raise RuntimeError(f"No polygons found for layer {layer}/0.")
    cell.add(*selected)
    library.write_gds(output_path)
    roundtrip = gdstk.read_gds(output_path)
    tops = roundtrip.top_level()
    if len(tops) != 1:
        raise RuntimeError(f"{output_path.name}: expected exactly one top cell.")
    return len(tops[0].polygons)


def load_inputs() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    process = yaml.safe_load(PROCESS_PATH.read_text(encoding="utf-8"))
    architecture_document = yaml.safe_load(ARCH_PATH.read_text(encoding="utf-8"))
    arch = architecture_document["architecture"]
    # Coupon metadata is a top-level process addendum, separate from the
    # architecture object. Keep the two configuration namespaces explicit.
    coupon_settings = architecture_document["heater_reference_coupon"]
    if process["process"]["pdk_commit"] != UPSTREAM_COMMIT:
        raise RuntimeError("The process profile and heater component are not pinned to the same commit.")
    if not OPTICAL_MASTER.is_file():
        raise FileNotFoundError(
            f"Run tools/generate_sin300_layer203_candidate.py first: {OPTICAL_MASTER}"
        )
    return process, arch, coupon_settings


def build() -> dict[str, Any]:
    process, arch, settings = load_inputs()
    coupon_settings = settings["coupon"]
    count = int(coupon_settings["instances"])
    origin_x, origin_y = (float(v) for v in coupon_settings["origin_um"])
    bbox_gap = float(coupon_settings["minimum_bbox_gap_um"])
    if count != 8:
        raise ValueError("The current test coupon is defined as eight repeated reference heaters.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cached_heater = OUT_DIR / "upstream_cache" / "CORNERSTONE_SiN300_Heater.gds"
    source_info = fetch_official_heater(cached_heater)
    source_lib = gdstk.read_gds(cached_heater)
    source_cells = [cell for cell in source_lib.cells if cell.name == HEATER_CELL_NAME]
    if len(source_cells) != 1:
        raise RuntimeError(
            f"Expected one source cell named {HEATER_CELL_NAME}; found {len(source_cells)}."
        )
    source_heater = source_cells[0]
    source_counts: dict[str, int] = {}
    for polygon in source_heater.polygons:
        key = f"{polygon.layer}/{polygon.datatype}"
        source_counts[key] = source_counts.get(key, 0) + 1
    if source_counts != {"41/0": 2, "39/0": 1}:
        raise RuntimeError(f"Unexpected official heater layer geometry: {source_counts}.")
    if source_heater.paths or source_heater.references or source_heater.labels:
        raise RuntimeError("Official Heater cell contains unsupported paths, references, or labels.")

    source_bbox = source_heater.bounding_box()
    (xmin, ymin), (xmax, ymax) = source_bbox
    component_width = float(xmax - xmin)
    component_height = float(ymax - ymin)
    horizontal_pitch = component_width + bbox_gap

    library = gdstk.read_gds(OPTICAL_MASTER)
    if not math.isclose(library.unit, 1e-6, rel_tol=0.0, abs_tol=1e-15):
        raise RuntimeError(f"Optical master has unexpected user unit: {library.unit}.")
    if not math.isclose(library.precision, 1e-9, rel_tol=0.0, abs_tol=1e-18):
        raise RuntimeError(f"Optical master has unexpected database precision: {library.precision}.")
    optical_tops = library.top_level()
    if len(optical_tops) != 1 or optical_tops[0].name != "Cell0_INSTITUTION_PENDING_CANDIDATE":
        raise RuntimeError("Expected the pinned optical-only candidate master as the sole input top cell.")
    optical_top = optical_tops[0]

    if any(cell.name == "CORNERSTONE_SIN300_HEATER_REFERENCE" for cell in library.cells):
        raise RuntimeError("Heater reference cell already exists in the optical library.")

    heater_cell = library.new_cell("CORNERSTONE_SIN300_HEATER_REFERENCE")
    for polygon in source_heater.polygons:
        heater_cell.add(polygon.copy())

    coupon = library.new_cell("CORNERSTONE_SIN300_HEATER_REFERENCE_ARRAY")
    placements: list[dict[str, float | int]] = []
    for index in range(count):
        x = origin_x + index * horizontal_pitch
        y = origin_y
        coupon.add(gdstk.Reference(heater_cell, origin=(x, y)))
        coupon.add(
            gdstk.Label(
                f"HTR_REF_{index + 1:02d}",
                (x + component_width / 2.0, y + component_height + 8.0),
                layer=100,
                texttype=0,
            )
        )
        placements.append({"index": index + 1, "x_um": x, "y_um": y})

    user_width = float(arch["gds"]["user_cell_area_mm"][0]) * 1000.0
    user_height = float(arch["gds"]["user_cell_area_mm"][1]) * 1000.0
    coupon_bounds = {
        "xmin_um": origin_x + xmin,
        "ymin_um": origin_y + ymin,
        "xmax_um": origin_x + (count - 1) * horizontal_pitch + xmax,
        "ymax_um": origin_y + ymax,
    }
    if (
        coupon_bounds["xmin_um"] < 0
        or coupon_bounds["ymin_um"] < 0
        or coupon_bounds["xmax_um"] > user_width
        or coupon_bounds["ymax_um"] > user_height
    ):
        raise ValueError(f"Heater coupon array exceeds the MPW user-cell area: {coupon_bounds}.")

    top = library.new_cell(MASTER_CELL_NAME)
    top.add(gdstk.Reference(optical_top))
    top.add(gdstk.Reference(coupon))
    top.add(
        gdstk.Label(
            "OFFICIAL SiN300 HEATER TEST COUPON - NOT PER-RING HEATERS",
            (origin_x, coupon_bounds["ymax_um"] + 15.0),
            layer=100,
            texttype=0,
        )
    )
    library.write_gds(MASTER_FILE)

    all_polygons = top.get_polygons()
    l39_count = export_layer(
        all_polygons, 39, "L39_TIN_HEATER_TEST_COUPONS", L39_FILE
    )
    l41_count = export_layer(
        all_polygons, 41, "L41_AL_CONTACT_TEST_COUPONS", L41_FILE
    )

    manifest = {
        "status": "HEATER_REFERENCE_COUPON_ONLY_NOT_RING_HEATER_OR_FABRICATION_APPROVED",
        "foundry": process["process"]["foundry"],
        "platform": process["process"]["platform"],
        "mpw_call": process["mpw14"]["call_name"],
        "pdk_commit": UPSTREAM_COMMIT,
        "source_standard_component": source_info,
        "source_cell_name": HEATER_CELL_NAME,
        "source_polygon_counts_by_layer": source_counts,
        "source_bbox_um": {
            "xmin": float(xmin),
            "ymin": float(ymin),
            "xmax": float(xmax),
            "ymax": float(ymax),
        },
        "component_size_um": [component_width, component_height],
        "master_cell": MASTER_CELL_NAME,
        "master_file": str(MASTER_FILE.relative_to(ROOT)),
        "layer_39_export": str(L39_FILE.relative_to(ROOT)),
        "layer_41_export": str(L41_FILE.relative_to(ROOT)),
        "user_cell_um": [user_width, user_height],
        "coupon": {
            "purpose": "Standalone PDK heater-process characterization structures; not placed on the CROW rings.",
            "instances": count,
            "origin_um": [origin_x, origin_y],
            "minimum_bbox_gap_um": bbox_gap,
            "horizontal_pitch_um": horizontal_pitch,
            "bounds_um": coupon_bounds,
            "placements": placements,
        },
        "heater_reference_design_review": {
            "observed_straight_filament_width_um": 0.9,
            "pdk_hard_minimum_width_um": float(process["mpw14"]["heater_guidance"]["minimum_filament_width_um"]),
            "mpw14_recommended_filament_width_um": float(process["mpw14"]["heater_guidance"]["recommended_filament_width_um"]),
            "note": (
                "The upstream reference uses a nominal 0.9 um straight filament. "
                "MPW #14 guidance recommends 2.0 um for heater filament width. "
                "This is a reference coupon only; obtain foundry clarification before "
                "using or resizing the heater for the ring array."
            ),
        },
        "polygon_counts": {
            "layer_39_0": l39_count,
            "layer_41_0": l41_count,
        },
        "sha256": {
            "master": hashlib.sha256(MASTER_FILE.read_bytes()).hexdigest(),
            "layer_39": hashlib.sha256(L39_FILE.read_bytes()).hexdigest(),
            "layer_41": hashlib.sha256(L41_FILE.read_bytes()).hexdigest(),
        },
        "not_generated": [
            "Per-ring curved TiN heaters and their electrical routing",
            "Layer 22/0 cladding openings",
            "A validated thermal resistance, tuning efficiency, maximum power, or thermal-crosstalk model",
            "A foundry-reviewed heater-to-waveguide spacing / overlay rule for custom ring heaters",
        ],
        "open_release_blockers": [
            "The reference Heater cell is a straight thermo-optic phase-shifter, not a ring heater.",
            "The 0.9 um reference filament is below the MPW #14 recommended 2.0 um width; obtain clarification before custom heater design.",
            "Per-ring heater power, temperature rise, thermal crosstalk, electrical resistance, and contact topology are unvalidated.",
            "No KLayout pre-DRC, CORNERSTONE pre-DRC, full foundry DRC, or foundry design review has been run on this combined candidate.",
        ],
        "fabrication_ready": False,
    }
    MANIFEST_FILE.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    manifest = build()
    print("CORNERSTONE SiN300 heater reference coupon generated.")
    print(f"Master: {manifest['master_file']}")
    print(f"39/0 TiN polygons: {manifest['polygon_counts']['layer_39_0']}")
    print(f"41/0 Al contact polygons: {manifest['polygon_counts']['layer_41_0']}")
    print("Status: reference coupon only; per-ring heaters and foundry qualification remain open.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
