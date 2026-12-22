"""Integration-output checks for the pinned FEMWELL full-vector run."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "results" / "sin300_full_vector_fem_screen.json"


@unittest.skipUnless(REPORT.is_file(), "Full-vector report is generated in the dedicated FEM job.")
class FullVectorFEMReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_report_is_explicitly_non_fabrication_ready(self) -> None:
        self.assertFalse(self.report["fabrication_ready"])
        self.assertIn("FULL_VECTOR_2D_FEM", self.report["status"])

    def test_single_guide_fundamental_mode_is_bounded(self) -> None:
        mode = self.report["single_guide"]
        n_core = mode["material_index_1550"]["sin"]
        n_clad = mode["material_index_1550"]["sio2"]
        neff = mode["effective_index_1550"]
        self.assertGreater(neff, n_clad)
        self.assertLess(neff, n_core)
        self.assertGreater(mode["group_index_1550"], neff)
        self.assertGreater(mode["te_fraction_1550"], 0.5)

    def test_bent_mode_was_solved_at_the_design_radius(self) -> None:
        bent = self.report["bent_single_guide"]
        self.assertEqual(bent["bend_radius_um"], 80.0)
        self.assertGreater(bent["bent_neff_real"], 1.0)

    def test_straight_pair_has_two_te_supermodes_and_positive_splitting(self) -> None:
        pair = self.report["straight_parallel_pair"]
        self.assertEqual(len(pair["pair_neff_1550"]), 2)
        self.assertGreater(pair["delta_neff_two_te_supermodes"], 0.0)
        self.assertGreater(pair["spatial_coupling_coefficient_per_m"], 0.0)
        self.assertGreater(pair["half_transfer_length_3db_um_approx"], 0.0)

    def test_mesh_and_domain_sensitivity_is_reported(self) -> None:
        import math

        convergence = self.report["mesh_domain_convergence"]
        self.assertIn(
            convergence["status"],
            {"PASS_1_PERCENT_NUMERICAL_SCREEN", "REVIEW_NUMERICAL_SENSITIVITY"},
        )
        self.assertEqual(convergence["relative_change_tolerance"], 0.01)
        self.assertGreater(convergence["fine_mesh"]["single_guide_node_count"], 0)
        self.assertGreater(convergence["fine_mesh"]["pair_node_count"], 0)
        self.assertGreater(convergence["expanded_domain"]["single_guide_node_count"], 0)
        self.assertEqual(convergence["fine_mesh"]["core_mesh_target_um"], 0.02)
        self.assertEqual(convergence["expanded_domain"]["domain_um"], [-9.0, -8.0, 9.0, 8.0])
        for change in convergence["relative_changes"].values():
            self.assertTrue(math.isfinite(change))
            self.assertGreaterEqual(change, 0.0)

    def test_solver_and_geometry_are_pinned(self) -> None:
        solver = self.report["solver"]
        self.assertEqual(solver["source_commit"], "be2c54763f6215757fd2dac543c9385a82ca5b26")
        self.assertEqual(solver["finite_element_order"], 2)
        self.assertEqual(self.report["cross_section"]["edge_gap_um"], 0.5)


if __name__ == "__main__":
    unittest.main()
