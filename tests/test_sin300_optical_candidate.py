"""Tests for the generated CORNERSTONE SiN300 optical GDS candidate."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import audit_sin300_layer203_candidate as candidate_audit  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "gds" / "open_pdk_sin300"


class SiN300OpticalCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = candidate_audit.audit()
        cls.manifest = json.loads(
            (OUT_DIR / "sin300_optical_candidate_manifest.json").read_text(encoding="utf-8")
        )

    def test_candidate_gds_has_expected_status_and_not_fabrication_ready(self) -> None:
        self.assertEqual(self.report["status"], "CANDIDATE_GDS_STRUCTURE_PASS")
        self.assertFalse(self.report["fabrication_ready"])
        self.assertFalse(self.manifest["fabrication_ready"])

    def test_eight_rings_and_two_official_grating_couplers(self) -> None:
        self.assertEqual(self.report["ring_count"], 8)
        self.assertEqual(self.report["official_grating_couplers"], 2)

    def test_only_optical_and_information_layers_are_present(self) -> None:
        self.assertGreater(self.report["layers"]["203/0"], 0)
        self.assertGreater(self.report["layers"]["204/0"], 0)
        self.assertEqual(set(self.report["layers"]), {"203/0", "204/0", "99/0"})

    def test_heater_and_cladding_masks_are_not_claimed_as_generated(self) -> None:
        not_generated = " ".join(self.manifest["not_generated"])
        self.assertIn("39/0", not_generated)
        self.assertIn("41/0", not_generated)
        self.assertIn("22/0", not_generated)

    def test_official_component_is_pinned_and_hash_verified(self) -> None:
        source = self.manifest["source_standard_component"]
        self.assertEqual(
            source["expected_git_blob_sha"],
            "0be67914a4907d61f5765d9fce91ec383782cd35",
        )
        self.assertEqual(source["actual_git_blob_sha"], source["expected_git_blob_sha"])

    def test_official_component_yaml_ports_are_pinned_and_verified(self) -> None:
        metadata = self.manifest["source_component_metadata"]
        self.assertEqual(metadata["expected_git_blob_sha"], "1670da633f32c875691099163861a6dc0067bc3a")
        self.assertEqual(metadata["actual_git_blob_sha"], metadata["expected_git_blob_sha"])
        self.assertEqual(metadata["component_type"], "GratingCoupler1D")
        self.assertEqual(metadata["ports"]["vertical_1"]["fibre_type"], "SMF-28")
        self.assertEqual(metadata["ports"]["vertical_1"]["center_um"], [-200.342, 0.0])
        self.assertEqual(metadata["ports"]["vertical_1"]["width_um"], 10.0)
        self.assertEqual(metadata["ports"]["vertical_1"]["orientation_deg"], 180.0)
        self.assertEqual(metadata["ports"]["vertical_1"]["coupling_angle_cladding_deg"], 13.7)
        self.assertEqual(metadata["ports"]["o1"]["center_um"], [0.0, 0.0])
        self.assertEqual(metadata["ports"]["o1"]["orientation_deg"], 0.0)
        self.assertAlmostEqual(self.manifest["fibre_port_edge_guard_um"], 201.342, places=6)
        self.assertEqual(metadata["ports"]["o1"]["cross_section"], "strip_1550nm")
        self.assertEqual(metadata["ports"]["o1"]["mode"], "TE00")


if __name__ == "__main__":
    unittest.main()
