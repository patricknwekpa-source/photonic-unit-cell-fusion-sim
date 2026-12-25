#!/usr/bin/env python3
"""Generate an optical cutback/grating-repeatability test-coupon candidate.

The candidate uses the official CORNERSTONE SiN300 grating-coupler geometry
unchanged. Channels are intended for individual two-fibre probing; they are
not laid out for simultaneous fixed-pitch fibre-array packaging.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
import urllib.request
from pathlib import Path
from typing import Any

import gdstk
import yaml

ROOT = Path(__file__).resolve().parents[1]
PROCESS_PATH = ROOT / "config" / "open_pdk_target.yaml"
PLAN_PATH = ROOT / "config" / "sin300_optical_characterization.yaml"
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"

UPSTREAM_COMMIT = "8ee990c9cfe779afababc51a16a87ba64b7daee1"
GC_PATH = "SiN300/components/SiN300_1550nm_TE_strip_GC.gds"
GC_YAML_PATH = "SiN300/components/SiN300_1550nm_TE_strip_GC.yaml"
GC_NAME = "SiN300_1550nm_TE_strip_GC"
GC_GIT_BLOB_SHA = "0be67914a4907d61f5765d9fce91ec383782cd35"
GC_YAML_GIT_BLOB_SHA = "1670da633f32c875691099163861a6dc0067bc3a"
UPSTREAM_ROOT = (
    "https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/"
    f"{UPSTREAM_COMMIT}/"
)
GRID_UM = 0.001

MASTER_NAME = "Cell0_INSTITUTION_PENDING_OPTICAL_TEST_COUPON"
MASTER_FILE = OUT_DIR / f"{MASTER_NAME}.gds"
L203_FILE = OUT_DIR / "layer_203_optical_test_coupon_candidate.gds"
L204_FILE = OUT_DIR / "layer_204_optical_test_coupon_candidate.gds"
MANIFEST_FILE = OUT_DIR / "sin300_optical_test_coupon_manifest.json"
REPORT_FILE = OUT_DIR / "sin300_optical_test_coupon_audit.json"


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def fetch_verified(path: str, expected_sha: str, destination: Path) -> tuple[bytes, dict[str, Any]]:
    url = UPSTREAM_ROOT + path
    request = urllib.request.Request(
        url, headers={"User-Agent": "photonic-unit-cell-fusion-sim/optical-test-coupon"}
    )
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                data = response.read()
            actual = git_blob_sha(data)
            if actual != expected_sha:
                raise RuntimeError(
                    f"Upstream Git blob SHA mismatch for {path}: "
                    f"expected {expected_sha}, got {actual}."
                )
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            return data, {
                "path": path,
                "url": url,
                "upstream_commit": UPSTREAM_COMMIT,
                "expected_git_blob_sha": expected_sha,
                "actual_git_blob_sha": actual,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
            }
        except RuntimeError:
            raise
        except Exception as exc:
            last_error = exc
            if attempt < 3:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Could not fetch pinned upstream component {path}.") from last_error


def add_rectangle(cell: gdstk.Cell, box: tuple[float, float, float, float], layer: int) -> None:
    cell.add(gdstk.rectangle((box[0], box[1]), (box[2], box[3]), layer=layer, datatype=0))


def export_layer(polygons: list[gdstk.Polygon], layer: int, name: str, path: Path) -> int:
    lib = gdstk.Library(f"SIN300_OPTICAL_TEST_LAYER_{layer}", unit=1e-6, precision=1e-9)
    cell = lib.new_cell(name)
    selected = [p.copy() for p in polygons if p.layer == layer and p.datatype == 0]
    if not selected:
        raise RuntimeError(f"No polygons found for layer {layer}/0.")
    cell.add(*selected)
    lib.write_gds(path)
    roundtrip = gdstk.read_gds(path)
    tops = roundtrip.top_level()
    if len(tops) != 1:
        raise RuntimeError(f"{path.name}: expected exactly one exported top cell.")
    actual_layers = {(p.layer, p.datatype) for p in tops[0].polygons}
    if actual_layers != {(layer, 0)}:
        raise RuntimeError(f"{path.name}: unexpected layer content {sorted(actual_layers)}.")
    return len(tops[0].polygons)


def load_settings() -> tuple[dict[str, Any], dict[str, Any]]:
    process_doc = yaml.safe_load(PROCESS_PATH.read_text(encoding="utf-8"))
    plan_doc = yaml.safe_load(PLAN_PATH.read_text(encoding="utf-8"))
    process = process_doc["process"]
    plan = plan_doc["plan"]
    if process["pdk_commit"] != UPSTREAM_COMMIT or plan["process_reference"]["pdk_commit"] != UPSTREAM_COMMIT:
        raise RuntimeError("Process profile, optical plan and component pin must use the same PDK commit.")
    return process_doc, plan


def build() -> dict[str, Any]:
    process_doc, plan = load_settings()
    process = process_doc["process"]
    layout = plan["candidate_layout"]
    cfg = plan["process_reference"]
    optical = plan["official_grating_coupler"]
    if layout["status"] != "CANDIDATE_LAYOUT_NOT_PACKAGE_ALIGNED":
        raise RuntimeError("Candidate layout status must remain explicitly not package-aligned.")
    if layout["fibre_array_pitch_assumed"] is not False:
        raise RuntimeError("Do not assume a package fibre-array pitch for this individually probed coupon.")
    if layout["external_fibre_stage_angle_deg"] is not None:
        raise RuntimeError("External fibre-stage angle must remain unset pending foundry confirmation.")

    width_mm, height_mm = (float(v) for v in cfg["user_cell_area_mm"])
    user_width, user_height = width_mm * 1000.0, height_mm * 1000.0
    row_pitch = float(layout["device_row_pitch_um"])
    waveguide_width = float(cfg["waveguide_width_um"])
    input_x = float(layout["input_grating_port_x_um"])
    reference_length_mm = float(plan["structures"]["grating_coupler_repeatability"]["reference_path_length_mm"])
    reference_repeats = int(plan["structures"]["grating_coupler_repeatability"]["repeated_devices"])
    cutback_lengths = [float(v) for v in plan["structures"]["waveguide_cutback"]["straight_lengths_mm"]]
    cutback_repeats = int(plan["structures"]["waveguide_cutback"]["repeats_per_length"])
    if reference_repeats < 3 or cutback_repeats < 3:
        raise ValueError("At least three repeats are required for every measurement class.")
    if row_pitch < float(process_doc["mpw14"]["coupling_guidance"]["recommended_minimum_spacing_between_unrelated_waveguides_um"]):
        raise ValueError("Device row pitch is below the MPW #14 unrelated-waveguide spacing recommendation.")
    if not math.isclose(waveguide_width, float(plan["structures"]["waveguide_cutback"]["waveguide_width_um"]), abs_tol=1e-12):
        raise ValueError("Cutback width differs from pinned SiN300 strip reference.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache = OUT_DIR / "upstream_cache"
    gds_bytes, gds_source = fetch_verified(
        GC_PATH, optical["gds_git_blob_sha"], cache / "SiN300_1550nm_TE_strip_GC.gds"
    )
    yaml_bytes, yaml_source = fetch_verified(
        GC_YAML_PATH, optical["yaml_git_blob_sha"], cache / "SiN300_1550nm_TE_strip_GC.yaml"
    )
    metadata = yaml.safe_load(yaml_bytes.decode("utf-8"))
    if metadata.get("name") != GC_NAME or metadata.get("component_type") != "GratingCoupler1D":
        raise RuntimeError("Pinned official grating metadata identity/type mismatch.")
    ports = {str(p.get("name")): p for p in metadata.get("ports", [])}
    if set(ports) != {"vertical_1", "o1"}:
        raise RuntimeError(f"Unexpected official grating ports: {sorted(ports)}.")
    fibre = ports["vertical_1"]
    optical_port = ports["o1"]
    fibre_center = [float(v) for v in fibre["center"]]
    optical_center = [float(v) for v in optical_port["center"]]
    if (
        fibre.get("port_type") != "vertical_te"
        or fibre_center != [-200.342, 0.0]
        or float(fibre.get("orientation", -1)) != 180.0
        or float(fibre.get("width", -1)) != 10.0
        or optical_center != [0.0, 0.0]
        or float(optical_port.get("orientation", -1)) != 0.0
        or optical_port.get("cross_section") != "strip_1550nm"
    ):
        raise RuntimeError("Pinned grating port geometry differs from the expected SiN300 component contract.")
    fibre_modes = fibre.get("fibre_modes", [])
    if not any(m.get("fibre_type") == "SMF-28" and int(m.get("wavelength", -1)) == 1550 for m in fibre_modes):
        raise RuntimeError("Pinned grating fibre port is not identified as SMF-28 at 1550 nm.")
    if not any(
        m.get("mode_numbers") == [0, 0]
        and m.get("polarisation") == "TE"
        and int(m.get("wavelength", -1)) == 1550
        for m in optical_port.get("modes", [])
    ):
        raise RuntimeError("Pinned grating on-chip port is not TE00 at 1550 nm.")

    source_lib = gdstk.read_gds(cache / "SiN300_1550nm_TE_strip_GC.gds")
    if not math.isclose(source_lib.unit, 1e-6, rel_tol=0, abs_tol=1e-15):
        raise RuntimeError(f"Unexpected official grating user unit: {source_lib.unit}.")
    source_cells = [c for c in source_lib.cells if c.name == GC_NAME]
    if len(source_cells) != 1:
        raise RuntimeError(f"Expected one source cell named {GC_NAME}.")
    source_gc = source_cells[0]
    source_counts: dict[str, int] = {}
    for poly in source_gc.polygons:
        key = f"{poly.layer}/{poly.datatype}"
        source_counts[key] = source_counts.get(key, 0) + 1
    if source_counts != {"203/0": 1, "204/0": 30} or source_gc.paths or source_gc.references:
        raise RuntimeError(f"Unexpected or unsupported official grating geometry: {source_counts}.")

    # Five identical short paths provide a repeated official-GC reference set.
    # The cutback series independently covers five lengths with three repeats.
    devices: list[dict[str, Any]] = []
    for index in range(reference_repeats):
        devices.append({
            "device_id": f"GC_REF_{index + 1:02d}",
            "structure_type": "grating_repeatability_reference",
            "waveguide_length_mm": reference_length_mm,
        })
    for length_mm in cutback_lengths:
        for repeat in range(cutback_repeats):
            devices.append({
                "device_id": f"CB_{int(round(length_mm * 1000)):05d}_R{repeat + 1:02d}",
                "structure_type": "waveguide_cutback",
                "waveguide_length_mm": length_mm,
            })

    expected_device_count = reference_repeats + len(cutback_lengths) * cutback_repeats
    if len(devices) != expected_device_count:
        raise RuntimeError("Device count does not match the optical characterization configuration.")

    grid = float(cfg["manufacturing_grid_nm"]) / 1000.0
    if not math.isclose(GRID_UM, grid, abs_tol=1e-12):
        raise RuntimeError("Generator grid and MPW #14 grid differ.")
    span_y = (len(devices) - 1) * row_pitch
    first_y = (user_height - span_y) / 2.0
    if not math.isclose(first_y / GRID_UM, round(first_y / GRID_UM), abs_tol=1e-9):
        raise RuntimeError("Device row origin is not on the 1 nm manufacturing grid.")

    library = gdstk.Library("CORNERSTONE_SIN300_OPTICAL_TEST_COUPON", unit=1e-6, precision=1e-9)
    top = library.new_cell(MASTER_NAME)
    gc_cell = library.new_cell(GC_NAME)
    gc_cell.add(*(p.copy() for p in source_gc.polygons))

    y_positions: list[float] = []
    for index, device in enumerate(devices):
        length_um = round(float(device["waveguide_length_mm"]) * 1000.0 / GRID_UM) * GRID_UM
        if length_um <= 0:
            raise ValueError("Waveguide length must be positive.")
        x_out = input_x + length_um
        y = first_y + index * row_pitch
        input_fibre_x = input_x + fibre_center[0]
        output_fibre_x = x_out - fibre_center[0]  # output GC is rotated by 180 degrees
        component_margin = 100.0
        if input_fibre_x < component_margin or output_fibre_x > user_width - component_margin:
            raise ValueError(
                f"{device['device_id']}: grating/fibre port falls outside the user-cell margin."
            )
        if y < 100.0 or y > user_height - 100.0:
            raise ValueError(f"{device['device_id']}: row falls outside the user-cell margin.")
        add_rectangle(
            top,
            (input_x, y - waveguide_width / 2.0, x_out, y + waveguide_width / 2.0),
            203,
        )
        top.add(gdstk.Reference(gc_cell, origin=(input_x, y)))
        top.add(gdstk.Reference(gc_cell, origin=(x_out, y), rotation=math.pi))
        top.add(gdstk.Label(device["device_id"], (input_x + 10.0, y + 8.0), layer=100, texttype=0))
        y_positions.append(y)
        device.update({
            "repeat_index": index + 1,
            "input_grating_port_um": [input_x, y],
            "output_grating_port_um": [x_out, y],
            "waveguide_centerline_length_um": length_um,
            "waveguide_centerline_length_mm": length_um / 1000.0,
            "input_fibre_port_x_um": input_fibre_x,
            "output_fibre_port_x_um": output_fibre_x,
        })

    add_rectangle(top, (0.0, 0.0, user_width, user_height), 99)
    top.add(gdstk.Label(
        "OPTICAL TEST COUPON CANDIDATE - INDIVIDUAL FIBRE PROBING - NOT FOUNDRY APPROVED",
        (100.0, user_height - 100.0), layer=100, texttype=0
    ))
    library.write_gds(MASTER_FILE)

    all_polygons = top.get_polygons()
    l203_count = export_layer(all_polygons, 203, "L203_OPTICAL_TEST_WAVEGUIDES", L203_FILE)
    l204_count = export_layer(all_polygons, 204, "L204_OFFICIAL_GRATING_FEATURES", L204_FILE)
    manifest = {
        "status": "OPTICAL_TEST_COUPON_GDS_CANDIDATE_NOT_FOUNDRY_APPROVED",
        "fabrication_ready": False,
        "package_aligned": False,
        "manual_two_fibre_probe_required": True,
        "fibre_array_pitch_assumed": False,
        "external_fibre_stage_angle_deg": None,
        "foundry": process["foundry"],
        "platform": process["platform"],
        "pdk_commit": UPSTREAM_COMMIT,
        "top_cell": MASTER_NAME,
        "master_file": str(MASTER_FILE.relative_to(ROOT)),
        "layer_203_file": str(L203_FILE.relative_to(ROOT)),
        "layer_204_file": str(L204_FILE.relative_to(ROOT)),
        "user_cell_um": [user_width, user_height],
        "manufacturing_grid_nm": 1,
        "cross_section": "strip_1550nm",
        "wavelength_nm": 1550,
        "polarization": "TE",
        "waveguide_width_um": waveguide_width,
        "device_row_pitch_um": row_pitch,
        "device_row_pitch_is_fibre_array_pitch": False,
        "official_grating_component": {
            "name": GC_NAME,
            "gds_source": gds_source,
            "yaml_source": yaml_source,
            "source_polygon_counts": source_counts,
            "optical_port": "o1",
            "fibre_port": "vertical_1",
            "fibre_port_center_um": fibre_center,
            "fibre_port_coupling_angle_cladding_deg": float(fibre["coupling_angle_cladding"]),
            "external_fibre_stage_angle_deg": None,
            "external_angle_note": "Confirm the fibre-stage/reference convention with CORNERSTONE before packaging."
        },
        "device_count": len(devices),
        "grating_coupler_instance_count": 2 * len(devices),
        "cutback_lengths_mm": cutback_lengths,
        "cutback_repeats_per_length": cutback_repeats,
        "grating_repeatability_reference_length_mm": reference_length_mm,
        "grating_repeatability_reference_repeats": reference_repeats,
        "device_rows_um": y_positions,
        "devices": devices,
        "polygon_counts": {
            "layer_203_0": l203_count,
            "layer_204_0": l204_count,
            "layer_99_0": len([p for p in all_polygons if p.layer == 99 and p.datatype == 0]),
        },
        "sha256": {
            "master": hashlib.sha256(MASTER_FILE.read_bytes()).hexdigest(),
            "layer_203": hashlib.sha256(L203_FILE.read_bytes()).hexdigest(),
            "layer_204": hashlib.sha256(L204_FILE.read_bytes()).hexdigest(),
        },
        "open_release_blockers": [
            "This is an individual-probe test coupon, not a simultaneous fibre-array-aligned package layout.",
            "Confirm external fibre-stage angle and packaging pitch with CORNERSTONE/PHIX.",
            "The cutback paths are candidate geometry and have not been optically measured.",
            "The repeated grating paths measure pair-level repeatability; they do not independently extract one grating's absolute coupling loss without suitable calibration.",
            "Public pre-DRC and full foundry design review are still required.",
        ],
    }
    MANIFEST_FILE.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    manifest = build()
    print("CORNERSTONE SiN300 optical test coupon generated.")
    print(f"Master: {manifest['master_file']}")
    print(f"Devices: {manifest['device_count']}; grating couplers: {manifest['grating_coupler_instance_count']}")
    print(f"Layer 203 polygons: {manifest['polygon_counts']['layer_203_0']}")
    print(f"Layer 204 polygons: {manifest['polygon_counts']['layer_204_0']}")
    print("Status: candidate only; individual probing and foundry review remain required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
