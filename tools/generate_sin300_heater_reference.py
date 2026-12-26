#!/usr/bin/env python3
"""Fetch and package the pinned CORNERSTONE SiN300 standard heater reference.

This is a reference-cell package only. It is not an eight-ring heater layout,
not a thermal model, and not a foundry DRC or fabrication sign-off.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import gdstk
import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "gds" / "open_pdk_sin300" / "heater_reference"

UPSTREAM_COMMIT = "8ee990c9cfe779afababc51a16a87ba64b7daee1"
GDS_PATH = "SiN300/components/Heater.gds"
YAML_PATH = "SiN300/components/Heater.yaml"
GDS_BLOB_SHA = "354dbeae9cbbf9a6c99065137fc5b3db0259448d"
YAML_BLOB_SHA = "76480c5bef340d0ac64f11ab0aa88ff9bf86f6a7"
ROOT_URL = (
    "https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/"
    f"{UPSTREAM_COMMIT}"
)

GDS_SOURCE = OUT_DIR / "upstream_cache" / "Heater.gds"
YAML_SOURCE = OUT_DIR / "upstream_cache" / "Heater.yaml"
COMPONENT_COPY = OUT_DIR / "heater_reference_component_CANDIDATE.gds"
L39_EXPORT = OUT_DIR / "layer_39_tin_heater_reference.gds"
L41_EXPORT = OUT_DIR / "layer_41_al_contacts_reference.gds"
MANIFEST = OUT_DIR / "heater_reference_manifest.json"
GRID_UM = 0.001


def git_blob_sha(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def _contents_api_url(upstream_path: str) -> str:
    return (
        "https://api.github.com/repos/cornerstone-uos/cornerstone-pdk/contents/"
        f"{upstream_path}?ref={UPSTREAM_COMMIT}"
    )


def _decode_contents_api_response(response_payload: bytes) -> bytes:
    try:
        metadata = json.loads(response_payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("GitHub Contents API returned invalid JSON.") from exc

    if metadata.get("type") != "file" or metadata.get("encoding") != "base64":
        raise RuntimeError("GitHub Contents API did not return a Base64 file record.")

    encoded = "".join(str(metadata.get("content", "")).split())
    try:
        payload = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise RuntimeError("GitHub Contents API returned invalid Base64 content.") from exc

    expected_size = metadata.get("size")
    if not isinstance(expected_size, int) or len(payload) != expected_size:
        raise RuntimeError(
            "GitHub Contents API file size mismatch: "
            f"expected {expected_size!r}, received {len(payload)} bytes."
        )
    return payload


def fetch(
    url: str,
    path: Path,
    expected_sha: str,
    upstream_path: str,
) -> dict[str, Any]:
    """Fetch a pinned PDK file, falling back to the commit-pinned Contents API."""
    raw_request = urllib.request.Request(
        url, headers={"User-Agent": "photonic-unit-cell-fusion-sim/PDK-audit"}
    )
    payload: bytes | None = None
    raw_error: Exception | None = None
    raw_attempts = 0

    for attempt in range(3):
        raw_attempts += 1
        try:
            with urllib.request.urlopen(raw_request, timeout=30) as response:
                payload = response.read()
            break
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raw_error = exc
            if attempt < 2:
                time.sleep(attempt + 1)

    fetch_method = "raw_github"
    api_attempts = 0
    if payload is None:
        api_url = _contents_api_url(upstream_path)
        api_request = urllib.request.Request(
            api_url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "photonic-unit-cell-fusion-sim/PDK-audit",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        api_error: Exception | None = None
        for attempt in range(2):
            api_attempts += 1
            try:
                with urllib.request.urlopen(api_request, timeout=30) as response:
                    payload = _decode_contents_api_response(response.read())
                fetch_method = "github_contents_api"
                break
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                api_error = exc
                if attempt == 1:
                    raise RuntimeError(
                        f"Could not fetch pinned PDK source {url} from raw GitHub "
                        "or the GitHub Contents API."
                    ) from api_error
                time.sleep(attempt + 1)

        if payload is None:
            raise RuntimeError(
                f"GitHub Contents API returned no payload for {upstream_path}."
            ) from raw_error

    actual = git_blob_sha(payload)
    if actual != expected_sha:
        raise RuntimeError(
            f"Upstream SHA mismatch for {upstream_path}: expected {expected_sha}, got {actual}"
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(path.name + ".tmp")
    temporary_path.write_bytes(payload)
    temporary_path.replace(path)
    return {
        "path": url,
        "upstream_path": upstream_path,
        "upstream_commit": UPSTREAM_COMMIT,
        "expected_git_blob_sha": expected_sha,
        "actual_git_blob_sha": actual,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "bytes": len(payload),
        "fetch_method": fetch_method,
        "raw_attempts": raw_attempts,
        "api_attempts": api_attempts,
    }


def export_layer(
    polygons: list[gdstk.Polygon],
    layer: int,
    output_path: Path,
    unit: float,
    precision: float,
) -> int:
    library = gdstk.Library(
        f"CORNERSTONE_SIN300_LAYER_{layer}_HEATER_REFERENCE",
        unit=unit,
        precision=precision,
    )
    cell = library.new_cell(f"LAYER_{layer}_HEATER_REFERENCE")
    selected = [
        polygon.copy()
        for polygon in polygons
        if polygon.layer == layer and polygon.datatype == 0
    ]
    if not selected:
        raise RuntimeError(f"No heater reference polygons found on layer {layer}/0.")
    cell.add(*selected)
    library.write_gds(output_path)
    reread = gdstk.read_gds(output_path)
    tops = reread.top_level()
    if len(tops) != 1:
        raise RuntimeError(f"{output_path.name}: expected one top cell after serialization.")
    return len(tops[0].polygons)


def bbox_of(polygons: list[gdstk.Polygon]) -> list[float]:
    points = [point for polygon in polygons for point in polygon.points]
    xs = [float(point[0]) for point in points]
    ys = [float(point[1]) for point in points]
    return [min(xs), min(ys), max(xs), max(ys)]


def build() -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    gds_info = fetch(f"{ROOT_URL}/{GDS_PATH}", GDS_SOURCE, GDS_BLOB_SHA, GDS_PATH)
    yaml_info = fetch(f"{ROOT_URL}/{YAML_PATH}", YAML_SOURCE, YAML_BLOB_SHA, YAML_PATH)

    component = yaml.safe_load(YAML_SOURCE.read_text(encoding="utf-8"))
    library = gdstk.read_gds(GDS_SOURCE)
    cells = [cell for cell in library.cells if cell.name == "Heater"]
    if len(cells) != 1:
        raise RuntimeError(f"Expected one Heater cell, found {len(cells)}.")
    cell = cells[0]

    counts: dict[str, int] = {}
    for polygon in cell.polygons:
        key = f"{polygon.layer}/{polygon.datatype}"
        counts[key] = counts.get(key, 0) + 1
    if counts != {"41/0": 2, "39/0": 1}:
        raise RuntimeError(f"Unexpected official Heater layer content: {counts}.")
    if cell.paths or cell.references:
        raise RuntimeError("Official Heater reference contains paths or subcell references.")

    ports = [
        {
            "name": port["name"],
            "port_type": port["port_type"],
            "center_um": port["center"],
            "orientation_deg": port["orientation"],
            "cross_section": port["cross_section"],
        }
        for port in component["ports"]
    ]
    if {port["name"] for port in ports} != {"e1", "e2"}:
        raise RuntimeError(f"Unexpected Heater port names: {ports}.")

    # Preserve the upstream reference GDS byte-for-byte as a separate component.
    COMPONENT_COPY.write_bytes(GDS_SOURCE.read_bytes())
    l39 = export_layer(cell.polygons, 39, L39_EXPORT, library.unit, library.precision)
    l41 = export_layer(cell.polygons, 41, L41_EXPORT, library.unit, library.precision)

    manifest = {
        "status": "REFERENCE_COMPONENT_ONLY_NOT_INTEGRATED_OR_FOUNDRY_APPROVED",
        "foundry": "CORNERSTONE",
        "platform": "SiN300",
        "upstream_pdk_commit": UPSTREAM_COMMIT,
        "component_name": "Heater",
        "source_gds": gds_info,
        "source_yaml": yaml_info,
        "component_cell": cell.name,
        "gds_unit_m": library.unit,
        "gds_precision_m": library.precision,
        "manufacturing_grid_um": GRID_UM,
        "polygon_counts_by_layer": counts,
        "component_bbox_um": bbox_of(cell.polygons),
        "ports": ports,
        "outputs": {
            "component_reference": str(COMPONENT_COPY.relative_to(ROOT)),
            "layer_39_reference": str(L39_EXPORT.relative_to(ROOT)),
            "layer_41_reference": str(L41_EXPORT.relative_to(ROOT)),
            "manifest": str(MANIFEST.relative_to(ROOT)),
        },
        "serialized_polygon_counts": {"39/0": l39, "41/0": l41},
        "sha256": {
            "component_reference": hashlib.sha256(COMPONENT_COPY.read_bytes()).hexdigest(),
            "layer_39": hashlib.sha256(L39_EXPORT.read_bytes()).hexdigest(),
            "layer_41": hashlib.sha256(L41_EXPORT.read_bytes()).hexdigest(),
        },
        "integration_status": "NOT_INTEGRATED_WITH_THE_EIGHT_CROW_RINGS",
        "not_validated": [
            "Per-ring heater placement and optical-to-heater spacing.",
            "Heater resistance and electrical power at the intended operating point.",
            "Temperature rise, tuning efficiency, thermal crosstalk and long-term reliability.",
            "Whether this standard heater test component is the correct topology for the CROW.",
            "KLayout pre-DRC, CORNERSTONE pre-DRC and full foundry DRC on the project design.",
        ],
        "fabrication_ready": False,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    manifest = build()
    print("CORNERSTONE SiN300 heater reference package generated.")
    print(f"Layer 39/0 boundaries: {manifest['serialized_polygon_counts']['39/0']}")
    print(f"Layer 41/0 boundaries: {manifest['serialized_polygon_counts']['41/0']}")
    print("Status: reference only; not integrated into the CROW.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
