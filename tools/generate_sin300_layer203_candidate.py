#!/usr/bin/env python3
"""Generate a candidate CORNERSTONE SiN300 optical-only GDS.

The official CORNERSTONE 1550 nm grating coupler is fetched from the pinned
upstream PDK commit and verified by its Git blob SHA before use. This script
does not generate the unfinished heater or cladding-opening masks and does
not claim optical coupling or foundry DRC sign-off.
"""

from __future__ import annotations

import hashlib
import json
import math
import urllib.request
from pathlib import Path

import gdstk
import yaml

ROOT = Path(__file__).resolve().parents[1]
PROCESS_PATH = ROOT / "config" / "open_pdk_target.yaml"
ARCH_PATH = ROOT / "config" / "open_pdk_architecture.yaml"
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"

GC_PATH = "SiN300/components/SiN300_1550nm_TE_strip_GC.gds"
GC_METADATA_PATH = "SiN300/components/SiN300_1550nm_TE_strip_GC.yaml"
GC_CELL_NAME = "SiN300_1550nm_TE_strip_GC"
GC_GIT_BLOB_SHA = "0be67914a4907d61f5765d9fce91ec383782cd35"
GC_METADATA_GIT_BLOB_SHA = "1670da633f32c875691099163861a6dc0067bc3a"
UPSTREAM_COMMIT = "8ee990c9cfe779afababc51a16a87ba64b7daee1"
UPSTREAM_ROOT_URL = (
    "https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/"
    f"{UPSTREAM_COMMIT}/"
)
UPSTREAM_RAW_URL = UPSTREAM_ROOT_URL + GC_PATH
UPSTREAM_METADATA_URL = UPSTREAM_ROOT_URL + GC_METADATA_PATH

MASTER_NAME = "Cell0_INSTITUTION_PENDING_CANDIDATE"
MASTER_FILE = OUT_DIR / f"{MASTER_NAME}.gds"
L203_FILE = OUT_DIR / "layer_203_sin_waveguides_candidate.gds"
L204_FILE = OUT_DIR / "layer_204_grating_features_candidate.gds"
MANIFEST_FILE = OUT_DIR / "sin300_optical_candidate_manifest.json"

GRID_UM = 0.001  # MPW #14 manufacturing grid: 1 nm.


def git_blob_sha(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def fetch_official_grating_coupler(destination: Path) -> dict:
    request = urllib.request.Request(
        UPSTREAM_RAW_URL,
        headers={"User-Agent": "photonic-unit-cell-fusion-sim/PDK-audit"},
    )
    last_error: Exception | None = None
    for _attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                data = response.read()
            actual_blob_sha = git_blob_sha(data)
            if actual_blob_sha != GC_GIT_BLOB_SHA:
                raise RuntimeError(
                    "Official CORNERSTONE grating-coupler Git blob SHA mismatch: "
                    f"expected {GC_GIT_BLOB_SHA}, got {actual_blob_sha}."
                )
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            return {
                "path": GC_PATH,
                "url": UPSTREAM_RAW_URL,
                "upstream_commit": UPSTREAM_COMMIT,
                "expected_git_blob_sha": GC_GIT_BLOB_SHA,
                "actual_git_blob_sha": actual_blob_sha,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
            }
        except Exception as exc:
            last_error = exc
            if isinstance(exc, RuntimeError):
                raise
    raise RuntimeError("Could not fetch pinned CORNERSTONE GDS component.") from last_error


def fetch_official_grating_coupler_metadata(destination: Path) -> dict:
    """Fetch and verify the authoritative YAML port definition for the pinned GDS cell."""
    request = urllib.request.Request(
        UPSTREAM_METADATA_URL,
        headers={"User-Agent": "photonic-unit-cell-fusion-sim/PDK-audit"},
    )
    last_error: Exception | None = None
    for _attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                data = response.read()
            actual_blob_sha = git_blob_sha(data)
            if actual_blob_sha != GC_METADATA_GIT_BLOB_SHA:
                raise RuntimeError(
                    "Official CORNERSTONE grating-coupler YAML blob SHA mismatch: "
                    f"expected {GC_METADATA_GIT_BLOB_SHA}, got {actual_blob_sha}."
                )
            metadata = yaml.safe_load(data.decode("utf-8"))
            if not isinstance(metadata, dict):
                raise RuntimeError("Official grating-coupler metadata is not a YAML mapping.")
            if metadata.get("name") != GC_CELL_NAME or metadata.get("component_type") != "GratingCoupler1D":
                raise RuntimeError("Official grating-coupler metadata identity/type does not match the pinned GDS cell.")
            ports = {str(port.get("name")): port for port in metadata.get("ports", [])}
            if set(ports) != {"vertical_1", "o1"}:
                raise RuntimeError(f"Unexpected official grating-coupler ports: {sorted(ports)}.")
            fibre = ports["vertical_1"]
            optical = ports["o1"]
            if (
                fibre.get("port_type") != "vertical_te"
                or list(map(float, fibre.get("center", []))) != [-200.342, 0.0]
                or float(fibre.get("orientation", float("nan"))) != 180.0
                or float(fibre.get("width", float("nan"))) != 10.0
                or float(fibre.get("coupling_angle_cladding", float("nan"))) != 13.7
            ):
                raise RuntimeError("Pinned vertical fibre port metadata does not match the expected 1550 nm TE reference.")
            fibre_modes = fibre.get("fibre_modes", [])
            if not any(
                mode.get("fibre_type") == "SMF-28"
                and int(mode.get("wavelength", -1)) == 1550
                for mode in fibre_modes
            ):
                raise RuntimeError("Pinned grating metadata does not identify its 1550 nm SMF-28 fibre mode.")
            modes = optical.get("modes", [])
            if (
                optical.get("port_type") != "optical"
                or list(map(float, optical.get("center", []))) != [0.0, 0.0]
                or float(optical.get("orientation", float("nan"))) != 0.0
                or optical.get("cross_section") != "strip_1550nm"
                or not any(
                    mode.get("mode_numbers") == [0, 0]
                    and mode.get("polarisation") == "TE"
                    and int(mode.get("wavelength", -1)) == 1550
                    for mode in modes
                )
            ):
                raise RuntimeError("Pinned on-chip optical port does not match the TE00 strip_1550nm reference.")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            return {
                "path": GC_METADATA_PATH,
                "url": UPSTREAM_METADATA_URL,
                "upstream_commit": UPSTREAM_COMMIT,
                "expected_git_blob_sha": GC_METADATA_GIT_BLOB_SHA,
                "actual_git_blob_sha": actual_blob_sha,
                "sha256": hashlib.sha256(data).hexdigest(),
                "name": metadata["name"],
                "component_type": metadata["component_type"],
                "ports": {
                    "vertical_1": {
                        "port_type": fibre["port_type"],
                        "center_um": [float(v) for v in fibre["center"]],
                        "orientation_deg": float(fibre["orientation"]),
                        "width_um": float(fibre["width"]),
                        "coupling_angle_cladding_deg": float(fibre["coupling_angle_cladding"]),
                        "fibre_type": "SMF-28",
                        "wavelength_nm": 1550,
                    },
                    "o1": {
                        "port_type": optical["port_type"],
                        "center_um": [float(v) for v in optical["center"]],
                        "orientation_deg": float(optical["orientation"]),
                        "cross_section": optical["cross_section"],
                        "mode": "TE00",
                        "wavelength_nm": 1550,
                    },
                },
            }
        except Exception as exc:
            last_error = exc
            if isinstance(exc, RuntimeError):
                raise
    raise RuntimeError("Could not fetch pinned CORNERSTONE grating-coupler metadata.") from last_error


def add_rectangle(
    cell: gdstk.Cell,
    box: tuple[float, float, float, float],
    layer: int,
    datatype: int = 0,
) -> None:
    cell.add(
        gdstk.rectangle(
            (box[0], box[1]),
            (box[2], box[3]),
            layer=layer,
            datatype=datatype,
        )
    )


def make_ring_cell(library: gdstk.Library, radius: float, width: float) -> gdstk.Cell:
    outer = gdstk.ellipse((0.0, 0.0), radius + width / 2.0, tolerance=GRID_UM)
    inner = gdstk.ellipse((0.0, 0.0), radius - width / 2.0, tolerance=GRID_UM)
    ring = library.new_cell("SIN300_CROW_RING_R80UM_W1P2UM")
    polygons = gdstk.boolean(
        [outer],
        [inner],
        "not",
        precision=GRID_UM,
        layer=203,
        datatype=0,
    )
    if not polygons:
        raise RuntimeError("Ring boolean returned no SiN polygon.")
    ring.add(*polygons)
    return ring


def export_layer(
    polygons: list[gdstk.Polygon],
    layer: int,
    datatype: int,
    cell_name: str,
    output_path: Path,
) -> int:
    library = gdstk.Library(
        f"CORNERSTONE_SIN300_LAYER_{layer}",
        unit=1e-6,
        precision=1e-9,
    )
    cell = library.new_cell(cell_name)
    selected = [
        polygon.copy()
        for polygon in polygons
        if polygon.layer == layer and polygon.datatype == datatype
    ]
    if not selected:
        raise RuntimeError(f"No polygons found for layer {layer}/{datatype}.")
    cell.add(*selected)
    library.write_gds(output_path)

    # Count the actual GDS boundaries after serialization. A hierarchical
    # reference may expand into more boundaries than the in-memory source list.
    roundtrip = gdstk.read_gds(output_path)
    roundtrip_tops = roundtrip.top_level()
    if len(roundtrip_tops) != 1:
        raise RuntimeError(f"{output_path.name}: expected one exported top cell.")
    return len(roundtrip_tops[0].polygons)


def load_settings() -> tuple[dict, dict]:
    process = yaml.safe_load(PROCESS_PATH.read_text(encoding="utf-8"))
    architecture = yaml.safe_load(ARCH_PATH.read_text(encoding="utf-8"))[
        "architecture"
    ]
    if process["process"]["pdk_commit"] != UPSTREAM_COMMIT:
        raise RuntimeError("Process profile PDK commit and component pin do not match.")
    return process, architecture


def build() -> dict:
    process, arch = load_settings()
    optical = arch["optical_geometry"]
    gds_cfg = arch["gds"]

    ring_count = int(optical["ring_count"])
    radius = float(optical["ring_centerline_radius_um"])
    width = float(optical["waveguide_width_um"])
    pitch = float(optical["ring_pitch_um"])
    edge_gap = float(optical["ring_to_ring_edge_gap_um"])
    bus_gap = float(optical["bus_to_end_ring_edge_gap_um"])
    outer_radius = radius + width / 2.0
    user_width_mm, user_height_mm = gds_cfg["user_cell_area_mm"]
    user_width = float(user_width_mm) * 1000.0
    user_height = float(user_height_mm) * 1000.0
    center_x, center_y = user_width / 2.0, user_height / 2.0

    expected_pitch = 2.0 * outer_radius + edge_gap
    if not math.isclose(pitch, expected_pitch, abs_tol=1e-9):
        raise ValueError(
            f"Ring pitch inconsistency: configured {pitch}, expected {expected_pitch}."
        )

    array_span = 2.0 * outer_radius + (ring_count - 1) * pitch
    left_edge = center_x - array_span / 2.0
    first_ring_x = left_edge + outer_radius
    ring_centers = [
        (first_ring_x + index * pitch, center_y)
        for index in range(ring_count)
    ]

    # Each I/O bus terminates after coupling to its end resonator. It does not
    # run alongside all eight rings and inadvertently couple to every ring.
    bus_center_offset = outer_radius + bus_gap + width / 2.0
    input_y = center_y + bus_center_offset
    output_y = center_y - bus_center_offset
    bus_coupling_extension = 40.0
    gc_port_offset = 250.0

    input_gc_port_x = ring_centers[0][0] - gc_port_offset
    input_bus_end_x = ring_centers[0][0] + bus_coupling_extension
    output_bus_start_x = ring_centers[-1][0] - bus_coupling_extension
    output_gc_port_x = ring_centers[-1][0] + gc_port_offset

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    downloaded_component = OUT_DIR / "upstream_cache" / "SiN300_1550nm_TE_strip_GC.gds"
    downloaded_metadata = OUT_DIR / "upstream_cache" / "SiN300_1550nm_TE_strip_GC.yaml"
    gc_source_info = fetch_official_grating_coupler(downloaded_component)
    gc_metadata_info = fetch_official_grating_coupler_metadata(downloaded_metadata)

    # Derive the die-edge guard from the pinned official fibre-port metadata,
    # rather than relying on a stale hard-coded grating length.
    fibre_port_x_um = float(gc_metadata_info["ports"]["vertical_1"]["center_um"][0])
    fibre_port_guard_um = abs(fibre_port_x_um) + 1.0
    if (
        input_gc_port_x + fibre_port_x_um - 1.0 < 0.0
        or output_gc_port_x - fibre_port_x_um + 1.0 > user_width
    ):
        raise ValueError(
            "Official grating-coupler fibre port extends beyond the user-cell boundary "
            f"(port x={fibre_port_x_um:.3f} um, guard={fibre_port_guard_um:.3f} um)."
        )

    source_library = gdstk.read_gds(downloaded_component)
    source_cells = [cell for cell in source_library.cells if cell.name == GC_CELL_NAME]
    if len(source_cells) != 1:
        raise RuntimeError(
            f"Expected one official GC cell named {GC_CELL_NAME}; found {len(source_cells)}."
        )
    source_gc = source_cells[0]
    source_layer_counts: dict[str, int] = {}
    for polygon in source_gc.polygons:
        key = f"{polygon.layer}/{polygon.datatype}"
        source_layer_counts[key] = source_layer_counts.get(key, 0) + 1
    if source_layer_counts.get("203/0") != 1 or source_layer_counts.get("204/0") != 30:
        raise RuntimeError(
            "Pinned standard GC has unexpected layer geometry: "
            f"{source_layer_counts}."
        )
    if source_gc.paths or source_gc.references:
        raise RuntimeError(
            "Pinned standard GC contains paths/references; review importer before use."
        )

    library = gdstk.Library(
        "CORNERSTONE_SIN300_MPW14_OPTICAL_CANDIDATE",
        unit=1e-6,
        precision=1e-9,
    )
    top = library.new_cell(MASTER_NAME)
    ring_template = make_ring_cell(library, radius, width)
    ring_array = library.new_cell("CROW_EIGHT_RING_ARRAY_CANDIDATE")
    for ring_x, ring_y in ring_centers:
        ring_array.add(gdstk.Reference(ring_template, origin=(ring_x, ring_y)))

    bus_cell = library.new_cell("CROW_END_RING_IO_BUSES_CANDIDATE")
    add_rectangle(
        bus_cell,
        (input_gc_port_x, input_y - width / 2.0, input_bus_end_x, input_y + width / 2.0),
        203,
    )
    add_rectangle(
        bus_cell,
        (output_bus_start_x, output_y - width / 2.0, output_gc_port_x, output_y + width / 2.0),
        203,
    )

    gc_cell = library.new_cell(GC_CELL_NAME)
    for polygon in source_gc.polygons:
        gc_cell.add(polygon.copy())

    top.add(gdstk.Reference(ring_array))
    top.add(gdstk.Reference(bus_cell))
    top.add(gdstk.Reference(gc_cell, origin=(input_gc_port_x, input_y)))
    top.add(
        gdstk.Reference(
            gc_cell,
            origin=(output_gc_port_x, output_y),
            rotation=math.pi,
        )
    )

    # MPW user-cell boundary (information-only layer 99/0).
    add_rectangle(top, (0.0, 0.0, user_width, user_height), 99)
    top.add(
        gdstk.Label(
            "CANDIDATE ONLY - NOT FOUNDRY DRC APPROVED",
            (50.0, user_height - 100.0),
            layer=100,
            texttype=0,
        )
    )
    library.write_gds(MASTER_FILE)

    all_polygons = top.get_polygons()
    l203_count = export_layer(
        all_polygons, 203, 0, "L203_SIN_WAVEGUIDES_CANDIDATE", L203_FILE
    )
    l204_count = export_layer(
        all_polygons, 204, 0, "L204_GRATING_FEATURES_CANDIDATE", L204_FILE
    )

    manifest = {
        "status": "CANDIDATE_ONLY_NOT_DRC_OR_FABRICATION_APPROVED",
        "foundry": process["process"]["foundry"],
        "platform": process["process"]["platform"],
        "mpw_call": process["mpw14"]["call_name"],
        "pdk_commit": UPSTREAM_COMMIT,
        "source_standard_component": gc_source_info,
        "source_component_metadata": gc_metadata_info,
        "fibre_port_edge_guard_um": fibre_port_guard_um,
        "source_gc_cell_name": GC_CELL_NAME,
        "source_gc_polygon_counts_by_layer": source_layer_counts,
        "master_cell": MASTER_NAME,
        "master_file": str(MASTER_FILE.relative_to(ROOT)),
        "layer_203_export": str(L203_FILE.relative_to(ROOT)),
        "layer_204_export": str(L204_FILE.relative_to(ROOT)),
        "database_unit_m": library.unit,
        "database_precision_m": library.precision,
        "manufacturing_grid_um": GRID_UM,
        "user_cell_um": [user_width, user_height],
        "ring_array": {
            "count": ring_count,
            "centerline_radius_um": radius,
            "waveguide_width_um": width,
            "outer_radius_um": outer_radius,
            "center_pitch_um": pitch,
            "ring_to_ring_edge_gap_um": edge_gap,
            "array_span_um": array_span,
            "centers_um": ring_centers,
        },
        "bus_io": {
            "bus_to_ring_edge_gap_um": bus_gap,
            "input_centerline_y_um": input_y,
            "output_centerline_y_um": output_y,
            "bus_waveguide_width_um": width,
            "input_bus_start_x_um": input_gc_port_x,
            "input_bus_end_x_um": input_bus_end_x,
            "output_bus_start_x_um": output_bus_start_x,
            "output_bus_end_x_um": output_gc_port_x,
            "grating_coupler_references": 2,
            "coupling_status": "UNVALIDATED_INTENTIONAL_CLOSE_COUPLING",
        },
        "polygon_counts": {
            "layer_203_0": l203_count,
            "layer_204_0": l204_count,
        },
        "sha256": {
            "master": hashlib.sha256(MASTER_FILE.read_bytes()).hexdigest(),
            "layer_203": hashlib.sha256(L203_FILE.read_bytes()).hexdigest(),
            "layer_204": hashlib.sha256(L204_FILE.read_bytes()).hexdigest(),
        },
        "not_generated": [
            "Layer 39/0 TiN heaters (heater topology and thermal model pending)",
            "Layer 41/0 aluminium contacts (heater topology pending)",
            "Layer 22/0 cladding openings (component-specific opening plan pending)",
        ],
        "open_release_blockers": [
            "Ring-ring and ring-bus finite curved-coupler transfer remains a local-supermode screen until full-wave 3-D validation is complete.",
            "The 0.5 um intentional close-coupling regions require foundry review.",
            "Heater resistance, electrical routing, tuning range, dissipated power and thermal crosstalk are not validated.",
            "The institution-specific MPW top-cell name has not been supplied.",
            "No CORNERSTONE pre-DRC or full foundry DRC has been run on this candidate.",
            "No foundry design review or tape-out approval has been obtained.",
        ],
        "fabrication_ready": False,
    }
    MANIFEST_FILE.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    manifest = build()
    print("CORNERSTONE SiN300 optical GDS candidate generated.")
    print(f"Master: {manifest['master_file']}")
    print(f"203/0 polygons: {manifest['polygon_counts']['layer_203_0']}")
    print(f"204/0 polygons: {manifest['polygon_counts']['layer_204_0']}")
    print("Status: candidate only; coupling, heaters and foundry DRC remain open.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
