#!/usr/bin/env python3
"""Verify the pinned CORNERSTONE SiN300 source-to-project layer contract.

This checks source integrity and layer metadata. It is not a GDS DRC,
optical qualification, thermal qualification, LVS or foundry approval.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROFILE_PATH = ROOT / "config" / "open_pdk_target.yaml"
ARCHITECTURE_PATH = ROOT / "config" / "open_pdk_architecture.yaml"
LANDSCAPE_PATH = ROOT / "config" / "pdk_landscape.yaml"
OUTPUT_PATH = ROOT / "results" / "sin300_pdk_layer_contract_audit.json"


def git_blob_sha(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def close(a: float, b: float, tolerance: float = 1e-9) -> bool:
    return abs(float(a) - float(b)) <= tolerance


def read_yaml(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected YAML mapping in {path}")
    return value


def layer_id(value: Any) -> tuple[int, int]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"Invalid GDS layer/datatype pair: {value!r}")
    return int(value[0]), int(value[1])


def drc_rules(source_rule: Any) -> list[dict[str, float]]:
    if source_rule is None:
        return []
    records = source_rule if isinstance(source_rule, list) else [source_rule]
    return [
        {str(k): float(v) for k, v in record.items() if isinstance(v, (int, float))}
        for record in records
        if isinstance(record, dict)
    ]


def audit(
    process_overview_path: Path,
    layer_properties_path: Path,
    drc_rules_path: Path,
    cross_sections_path: Path,
) -> dict[str, Any]:
    profile = read_yaml(PROFILE_PATH)
    architecture_root = read_yaml(ARCHITECTURE_PATH)
    landscape = read_yaml(LANDSCAPE_PATH)
    process_cfg = profile["process"]
    checks: list[dict[str, Any]] = []
    warnings: list[dict[str, str]] = []

    def record(code: str, passed: bool, detail: str) -> None:
        checks.append(
            {"check": code, "status": "PASS" if passed else "FAIL", "detail": detail}
        )

    source_files = {
        "process_overview": process_overview_path,
        "layer_properties": layer_properties_path,
        "drc_rules": drc_rules_path,
        "cross_sections": cross_sections_path,
    }
    source_hashes: dict[str, dict[str, str]] = {}
    for key, path in source_files.items():
        if not path.is_file():
            raise FileNotFoundError(f"Missing pinned PDK source file: {path}")
        data = path.read_bytes()
        actual = git_blob_sha(data)
        expected = str(process_cfg["source_files"][key]["blob_sha"])
        source_hashes[key] = {
            "expected_git_blob_sha": expected,
            "actual_git_blob_sha": actual,
        }
        record(
            f"source_hash_{key}",
            actual == expected,
            f"{path.name}: expected {expected}, got {actual}.",
        )

    source = read_yaml(process_overview_path)
    cross_sections = yaml.safe_load(cross_sections_path.read_text(encoding="utf-8"))
    if not isinstance(cross_sections, list):
        raise ValueError("Expected a list in the pinned cross_sections.yaml.")

    record(
        "process_identity",
        source.get("process_name") == "SiN300"
        and source.get("foundry") == "CORNERSTONE"
        and bool(source.get("is_public")),
        "Pinned source must identify the public CORNERSTONE SiN300 process.",
    )
    record(
        "process_features",
        bool(source.get("includes_heaters"))
        and not bool(source.get("includes_rf_layers")),
        "SiN300 source must include heaters and declare no RF layers.",
    )

    upstream_layers = source.get("gds_layers", [])
    local_layers = profile.get("layers", [])
    upstream_by_name = {str(item["name"]): item for item in upstream_layers}
    local_by_name = {str(item["name"]): item for item in local_layers}
    upstream_names = set(upstream_by_name)
    local_names = set(local_by_name)
    record(
        "layer_name_set",
        upstream_names == local_names,
        "Upstream/local layer names match."
        if upstream_names == local_names
        else f"Upstream-only={sorted(upstream_names-local_names)}; local-only={sorted(local_names-upstream_names)}.",
    )

    layer_property_ids: set[tuple[int, int]] = set()
    xml_root = ET.parse(layer_properties_path).getroot()
    for element in xml_root.iter():
        if element.tag not in {"properties", "group-members"}:
            continue
        source_value = (element.findtext("source") or "").strip()
        match = re.match(r"^(\d+)/(\d+)@", source_value)
        if match:
            layer_property_ids.add((int(match.group(1)), int(match.group(2))))

    drc_root = ET.parse(drc_rules_path).getroot()
    macro_text = drc_root.findtext("text") or ""
    drc_macro_ids = {
        (int(layer), int(datatype))
        for layer, datatype in re.findall(
            r"\binput\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)", macro_text
        )
    }

    layer_reports: list[dict[str, Any]] = []
    all_layer_ids_match = True
    drc_metadata_match = True
    properties_complete = True
    for name in sorted(upstream_names | local_names):
        upstream = upstream_by_name.get(name)
        local = local_by_name.get(name)
        if upstream is None or local is None:
            continue
        remote_id = layer_id(upstream["layer"])
        local_id = layer_id(local["layer"])
        id_match = remote_id == local_id
        all_layer_ids_match &= id_match
        lyp_present = remote_id in layer_property_ids
        properties_complete &= lyp_present
        is_info = bool(upstream.get("is_info_only", False))
        macro_present = remote_id in drc_macro_ids
        macro_required = not is_info or remote_id == (99, 0)
        rules = drc_rules(upstream.get("drc"))
        local_drc = local.get("drc", {})
        this_drc_match = True
        if rules:
            source_features = [rule["min_feature_size"] for rule in rules if "min_feature_size" in rule]
            source_gaps = [rule["min_gap"] for rule in rules if "min_gap" in rule]
            if "minimum_feature_um" in local_drc:
                this_drc_match &= any(
                    close(local_drc["minimum_feature_um"], value) for value in source_features
                )
            if "minimum_gap_um" in local_drc:
                this_drc_match &= any(
                    close(local_drc["minimum_gap_um"], value) for value in source_gaps
                )
            if "extended_feature_minimum_width_um" in local_drc:
                this_drc_match &= any(
                    close(local_drc["extended_feature_minimum_width_um"], value)
                    for value in source_features
                )
            if "extended_gap_um" in local_drc:
                this_drc_match &= any(
                    close(local_drc["extended_gap_um"], value) for value in source_gaps
                )
            if "extended_feature_length_threshold_um" in local_drc:
                source_lengths = [rule["max_feature_length"] for rule in rules if "max_feature_length" in rule]
                this_drc_match &= any(
                    close(local_drc["extended_feature_length_threshold_um"], value)
                    for value in source_lengths
                )
        elif local_drc and not is_info:
            this_drc_match = False
        drc_metadata_match &= this_drc_match
        layer_reports.append(
            {
                "name": name,
                "layer": [remote_id[0], remote_id[1]],
                "local_layer_id_match": id_match,
                "information_only": is_info,
                "layer_properties_present": lyp_present,
                "drc_macro_references_layer": macro_present,
                "drc_macro_reference_required": macro_required,
                "local_drc_metadata_matches_source": this_drc_match,
                "source_drc": rules,
                "local_drc": local_drc,
                "source_description": upstream.get("description", ""),
            }
        )

    record("layer_id_map", all_layer_ids_match, "Every upstream GDS layer/datatype matches the local layer register.")
    record("klayout_layer_properties", properties_complete, "Every upstream layer is represented in the pinned KLayout .lyp file.")
    macro_missing = [
        item["name"]
        for item in layer_reports
        if item["drc_macro_reference_required"] and not item["drc_macro_references_layer"]
    ]
    record(
        "drc_macro_layer_coverage",
        not macro_missing,
        "Every manufacturing/control layer expected by the contract is referenced by the pinned macro."
        if not macro_missing
        else f"DRC macro does not reference: {macro_missing}.",
    )
    record("drc_metadata_match", drc_metadata_match, "Local minimum/extended dimensions agree with upstream process_overview DRC data.")

    selected_waveguide_layers = [
        layer_id(item["layer"])
        for item in local_layers
        if item.get("selected_for_reference_library")
    ]
    record(
        "single_waveguide_mask_polarity",
        selected_waveguide_layers == [(203, 0)],
        f"Selected optical layer(s): {selected_waveguide_layers}; exactly 203/0 must be active.",
    )

    optical_reference = profile["optical_reference"]
    strip = next((item for item in cross_sections if item.get("name") == "strip_1550nm"), None)
    strip_ok = bool(
        strip
        and close(strip.get("width", -1), optical_reference["nominal_waveguide_width_um"])
        and close(strip.get("minimum_bend_radius", -1), optical_reference["minimum_bend_radius_um"])
        and any(layer_id(item["layer"]) == (203, 0) for item in strip.get("layers", []))
    )
    record(
        "1550nm_optical_cross_section",
        strip_ok,
        "Pinned strip_1550nm cross-section must match local width, bend-radius reference and selected layer 203/0.",
    )

    stack_source = {str(item["name"]): item for item in source.get("layer_stack", [])}
    stack_checks = [
        ("BOX", "substrate_box", 3.0, None),
        ("Waveguide", "core", 0.3, 0.015),
        ("TOX", "top_cladding", 2.0, 0.2),
        ("Heater_filament", "heater", 0.22, 0.01),
        ("Contact_pads", "heater_contact", 0.22, 0.01),
    ]
    stack_ok = True
    for source_name, target_name, nominal, tolerance in stack_checks:
        remote = stack_source.get(source_name)
        target = profile["stack"].get(target_name)
        if not remote or not target:
            stack_ok = False
            continue
        stack_ok &= close(remote["thickness"]["value"], target["thickness_um"])
        if tolerance is not None:
            stack_ok &= close(remote["thickness"].get("tol", -1), target["thickness_tolerance_um"])
    record("physical_stack_values", stack_ok, "BOX, SiN, top oxide, TiN and Al nominal thickness/tolerance agree with the pinned process overview.")

    architecture = architecture_root.get("architecture", {})
    heater = architecture.get("heater_design", {})
    photonic_function = architecture.get("photonic_function", {})
    cladding = architecture.get("cladding", {})
    architecture_ok = (
        layer_id(heater.get("filament_layer")) == (39, 0)
        and layer_id(heater.get("contact_layer")) == (41, 0)
        and layer_id(cladding.get("opening_layer")) == (22, 0)
        and cladding.get("geometry_status") == "NO_OPENINGS_BY_DESIGN_EMPTY_LAYER_22_CANDIDATE"
        and photonic_function.get("monolithic_tfln") is False
        and photonic_function.get("on_chip_rf_modulator") is False
    )
    record(
        "architecture_layer_use",
        architecture_ok,
        "Architecture uses 39/0 and 41/0 heater masks, keeps 22/0 empty, and does not claim unsupported TFLN/RF layers.",
    )

    pdk_records = landscape.get("pdks", {})
    cmos_separation_ok = all(
        pdk_records.get(name, {}).get("photonic_core_qualified_in_public_pdk") is False
        and pdk_records.get(name, {}).get("role") == "companion_electronics_only"
        for name in ("SKY130", "GF180MCU")
    )
    record(
        "cmos_photonics_separation",
        cmos_separation_ok,
        "SKY130 and GF180MCU are explicitly excluded from the optical mask set.",
    )

    label = upstream_by_name.get("Label_Etch_DF", {})
    label_description = str(label.get("description", "")).lower()
    label_macro_check = (100, 0) in drc_macro_ids and re.search(
        r"label\.(?:width|space)\(", macro_text
    ) is not None
    if "not be checked in drc" in label_description and label_macro_check:
        warnings.append(
            {
                "code": "LABEL_100_DRC_SOURCE_CONFLICT",
                "detail": "process_overview.yaml says labels are not checked in DRC, while drc_rules.lydrc runs 0.25 um width/space checks on layer 100/0. Obtain CORNERSTONE clarification.",
            }
        )

    status = "PDK_LAYER_CONTRACT_PASS_NOT_MASK_QUALIFICATION" if all(
        item["status"] == "PASS" for item in checks
    ) else "PDK_LAYER_CONTRACT_FAIL"
    return {
        "status": status,
        "fabrication_ready": False,
        "current_gds_compatible": False,
        "foundry": process_cfg["foundry"],
        "platform": process_cfg["platform"],
        "pdk_commit": process_cfg["pdk_commit"],
        "pdk_revision": process_cfg["process_revision"],
        "source_hashes": source_hashes,
        "checks": checks,
        "layers": layer_reports,
        "warnings": warnings,
        "summary": {
            "layer_count": len(layer_reports),
            "pass_count": sum(item["status"] == "PASS" for item in checks),
            "fail_count": sum(item["status"] == "FAIL" for item in checks),
            "warning_count": len(warnings),
        },
        "interpretation": (
            "PASS means the local PDK register agrees with the pinned public source files. "
            "It does not mean the candidate GDS passes DRC, optical/thermal/electrical "
            "qualification, LVS/connectivity review, full foundry DRC or fabrication approval."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--process-overview", type=Path, required=True)
    parser.add_argument("--layer-properties", type=Path, required=True)
    parser.add_argument("--drc-rules", type=Path, required=True)
    parser.add_argument("--cross-sections", type=Path, required=True)
    parser.add_argument("--require-pass", action="store_true")
    args = parser.parse_args()

    report = audit(
        args.process_overview,
        args.layer_properties,
        args.drc_rules,
        args.cross_sections,
    )
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"{report['status']}: {report['summary']['pass_count']} checks passed, "
        f"{report['summary']['fail_count']} failed, {report['summary']['warning_count']} warnings."
    )
    for warning in report["warnings"]:
        print(f"WARNING {warning['code']}: {warning['detail']}")
    for check in report["checks"]:
        print(f"{check['status']} {check['check']}: {check['detail']}")
    if args.require_pass and report["status"] != "PDK_LAYER_CONTRACT_PASS_NOT_MASK_QUALIFICATION":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
