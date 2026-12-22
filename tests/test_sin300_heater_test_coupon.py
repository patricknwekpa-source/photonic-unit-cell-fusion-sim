"""Tests for the CORNERSTONE SiN300 official heater-reference coupon."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import audit_sin300_heater_test_coupon as heater_audit  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"


class SiN300HeaterReferenceCouponTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = heater_audit.audit()
        cls.manifest = json.loads(
            (OUT_DIR / "sin300_heater_test_coupon_manifest.json").read_text(encoding="utf-8")
        )

    def test_coupon_is_structure_pass_not_fabrication_ready(self) -> None:
        self.assertEqual(self.report["status"], "HEATER_REFERENCE_COUPON_STRUCTURE_PASS")
        self.assertFalse(self.report["fabrication_ready"])
        self.assertFalse(self.manifest["fabrication_ready"])

    def test_eight_official_heater_references_use_correct_layers(self) -> None:
        self.assertEqual(self.report["heater_reference_instances"], 8)
        self.assertEqual(self.report["layers"]["39/0"], 8)
        self.assertEqual(self.report["layers"]["41/0"], 16)

    def test_official_heater_source_is_pinned(self) -> None:
        source = self.manifest["source_standard_component"]
        self.assertEqual(
            source["expected_git_blob_sha"],
            "354dbeae9cbbf9a6c99065137fc5b3db0259448d",
        )
        self.assertEqual(source["actual_git_blob_sha"], source["expected_git_blob_sha"])

    def test_contact_pads_overlap_heater_filament(self) -> None:
        self.assertEqual(self.report["contact_pad_overlap_count"], 16)

    def test_same_layer_clearances_meet_five_micrometres(self) -> None:
        self.assertGreaterEqual(self.report["minimum_39_layer_spacing_um"], 5.0)
        self.assertGreaterEqual(self.report["minimum_41_layer_spacing_um"], 5.0)

    def test_reference_cell_is_not_misrepresented_as_per_ring_heater(self) -> None:
        not_generated = " ".join(self.manifest["not_generated"])
        self.assertIn("Per-ring curved TiN heaters", not_generated)
        self.assertIn("NOT_RING_HEATER", self.manifest["status"])


if __name__ == "__main__":
    unittest.main()
