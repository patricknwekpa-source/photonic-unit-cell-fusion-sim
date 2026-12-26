"""Tests for the pinned CORNERSTONE SiN300 Heater reference package."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import audit_sin300_heater_reference as heater_audit  # noqa: E402

OUT_DIR = Path(__file__).resolve().parents[1] / "gds" / "open_pdk_sin300" / "heater_reference"


class SiN300HeaterReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = heater_audit.audit()
        cls.manifest = json.loads(
            (OUT_DIR / "heater_reference_manifest.json").read_text(encoding="utf-8")
        )

    def test_standard_heater_component_has_expected_layer_content(self) -> None:
        self.assertEqual(self.report["status"], "HEATER_REFERENCE_STRUCTURE_PASS")
        self.assertEqual(self.report["layers"], {"41/0": 2, "39/0": 1})

    def test_ports_match_reference_cell_definition(self) -> None:
        ports = {port["name"]: port for port in self.report["ports"]}
        self.assertEqual(ports["e1"]["center_um"], [160.0, 180.45])
        self.assertEqual(ports["e2"]["center_um"], [40.0, 180.45])
        self.assertEqual(ports["e1"]["port_type"], "electrical_dc")
        self.assertEqual(ports["e2"]["port_type"], "electrical_dc")

    def test_heater_reference_is_not_misrepresented_as_per_ring_integration(self) -> None:
        self.assertFalse(self.report["fabrication_ready"])
        self.assertEqual(
            self.manifest["integration_status"],
            "NOT_INTEGRATED_WITH_THE_EIGHT_CROW_RINGS",
        )
        self.assertIn(
            "Per-ring heater placement and optical-to-heater spacing.",
            self.manifest["not_validated"],
        )

    def test_official_component_blob_is_pinned(self) -> None:
        self.assertEqual(
            self.manifest["source_gds"]["expected_git_blob_sha"],
            "354dbeae9cbbf9a6c99065137fc5b3db0259448d",
        )
        self.assertEqual(
            self.manifest["source_yaml"]["expected_git_blob_sha"],
            "76480c5bef340d0ac64f11ab0aa88ff9bf86f6a7",
        )
        self.assertEqual(
            self.manifest["source_gds"]["actual_git_blob_sha"],
            "354dbeae9cbbf9a6c99065137fc5b3db0259448d",
        )
        self.assertEqual(
            self.manifest["source_yaml"]["actual_git_blob_sha"],
            "76480c5bef340d0ac64f11ab0aa88ff9bf86f6a7",
        )
        self.assertEqual(self.manifest["upstream_pdk_commit"], "8ee990c9cfe779afababc51a16a87ba64b7daee1")
        self.assertIn(self.manifest["source_gds"]["fetch_method"], {"raw_github", "github_contents_api"})
        self.assertIn(self.manifest["source_yaml"]["fetch_method"], {"raw_github", "github_contents_api"})


if __name__ == "__main__":
    unittest.main()
