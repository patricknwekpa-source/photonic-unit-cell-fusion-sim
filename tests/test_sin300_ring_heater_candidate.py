"""Tests for the candidate SiN300 curved ring-heater geometry and layer audit."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from shapely.geometry import LineString

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import generate_sin300_ring_heater_candidate as heater_gen  # noqa: E402
import audit_sin300_ring_heater_candidate as heater_audit  # noqa: E402


class SiN300RingHeaterCandidateTests(unittest.TestCase):
    def test_arc_and_leads_form_one_continuous_trace(self) -> None:
        points, pads = heater_gen.heater_centerline((100.0, 200.0), 77.0, "bottom")
        self.assertEqual(len(pads), 2)
        trace = LineString(points)
        self.assertTrue(trace.is_simple)
        self.assertGreater(trace.length, 450.0)

    def test_top_and_bottom_routing_are_distinct(self) -> None:
        _, bottom_pads = heater_gen.heater_centerline((0.0, 0.0), 77.0, "bottom")
        _, top_pads = heater_gen.heater_centerline((0.0, 0.0), 77.0, "top")
        self.assertLess(max(y for _, y in bottom_pads), 0.0)
        self.assertGreater(min(y for _, y in top_pads), 0.0)

    def test_model_width_uses_mpw14_recommendation(self) -> None:
        import yaml
        config = yaml.safe_load((ROOT / "config" / "open_pdk_architecture.yaml").read_text())
        self.assertEqual(config["architecture"]["heater_design"]["candidate_filament_width_um"], 2.0)

    def test_generated_candidate_passes_geometric_pre_audit(self) -> None:
        # CI generates the upstream optical candidate and ring-heater candidate
        # before running this suite.
        report = heater_audit.audit()
        self.assertEqual(report["ring_heater_count"], 8)
        self.assertEqual(report["contact_pad_count"], 16)
        self.assertEqual(report["pad_to_heater_overlap_count"], 16)
        self.assertEqual(report["contacts_per_heater"], [2] * 8)
        self.assertEqual(len(set(report["pad_to_heater_indices"])), 8)
        self.assertGreaterEqual(report["minimum_contact_overlap_um"], 2.0)
        self.assertEqual(report["recommended_contact_overlap_um"], 2.0)
        self.assertEqual(report["contact_pad_size_um"], 20.0)
        self.assertGreaterEqual(report["minimum_layer_39_spacing_um"], 5.0)
        self.assertGreaterEqual(report["minimum_layer_41_spacing_um"], 5.0)
        self.assertGreaterEqual(report["projected_heater_to_waveguide_clearance_um"], 1.0)
        self.assertTrue(report["heater_leads_route_inward"])
        self.assertEqual(report["layer_22_opening_count"], 0)
        self.assertFalse(report["fabrication_ready"])


if __name__ == "__main__":
    unittest.main()
