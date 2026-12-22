"""Checks the SAX scenario model is geometrically aligned with SiN300 without overstating calibration."""

from __future__ import annotations

import math
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class SiN300SAXBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.baseline = yaml.safe_load(
            (ROOT / "config" / "baseline_params.yaml").read_text(encoding="utf-8")
        )
        cls.architecture = yaml.safe_load(
            (ROOT / "config" / "open_pdk_architecture.yaml").read_text(encoding="utf-8")
        )
        cls.process = yaml.safe_load(
            (ROOT / "config" / "open_pdk_target.yaml").read_text(encoding="utf-8")
        )

    def test_sax_ring_geometry_matches_active_sin300_candidate(self) -> None:
        physical = self.baseline["crow_circuit"]["physical"]
        optical = self.architecture["architecture"]["optical_geometry"]
        self.assertEqual(physical["ring_count"], optical["ring_count"])
        self.assertTrue(
            math.isclose(
                physical["ring_radius_m"] * 1e6,
                optical["ring_centerline_radius_um"],
                rel_tol=0.0,
                abs_tol=1e-9,
            )
        )
        self.assertEqual(physical["ring_count"], 8)
        self.assertEqual(physical["ring_radius_m"], 8.0e-5)

    def test_loss_scenario_is_traceable_to_mpw14_reference_not_claimed_as_measurement(self) -> None:
        physical = self.baseline["crow_circuit"]["physical"]
        reference_db_per_cm = self.process["mpw14"]["optical_performance_reference"]["strip_waveguide_te_loss_target_db_per_cm"]
        self.assertAlmostEqual(
            physical["sin_waveguide_loss_db_per_m"],
            reference_db_per_cm * 100.0,
        )
        provenance = self.baseline["crow_circuit"]["parameter_provenance"]
        self.assertIn("not measured", provenance["sin_waveguide_loss_db_per_m"])

    def test_unvalidated_indices_and_couplings_are_explicitly_flagged(self) -> None:
        model = self.baseline["crow_circuit"]
        self.assertEqual(
            model["model_status"],
            "GEOMETRY_REBASED_TO_SIN300_R80UM; OPTICAL_PARAMETERS_UNCALIBRATED_SCENARIO_ONLY",
        )
        provenance = model["parameter_provenance"]
        for key in (
            "effective_index",
            "unloaded_group_index",
            "ring_to_ring_field_coupling",
            "bus_to_end_ring_power_coupling",
        ):
            self.assertIn("ASSUMED", provenance[key])

    def test_fdtd_template_geometry_matches_sin300_cross_section_and_gap(self) -> None:
        fdtd = self.baseline["fdtd_coupler"]
        optical = self.architecture["architecture"]["optical_geometry"]
        self.assertEqual(fdtd["waveguide_width_um_illustrative"], optical["waveguide_width_um"])
        self.assertEqual(fdtd["waveguide_height_um_illustrative"], 0.3)
        self.assertEqual(fdtd["waveguide_gap_um_illustrative"], optical["ring_to_ring_edge_gap_um"])
        self.assertIsNone(fdtd["step2_ring_to_ring_field_coupling_reference"])
        self.assertIn("NOT_RUN", fdtd["calibration_status"])


if __name__ == "__main__":
    unittest.main()
