"""Tests for the reduced local-supermode finite-curvature coupler screen."""

from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "results" / "sin300_curved_coupler_screen.json"


@unittest.skipUnless(REPORT.is_file(), "The local-supermode coupler report is generated in the FEM CI job.")
class CurvedCouplerScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_report_is_explicitly_not_full_3d_or_fabrication_qualified(self) -> None:
        self.assertIn(
            self.report["status"],
            {"LOCAL_SUPERMODE_CURVED_COUPLER_SCREEN_COMPLETE", "REVIEW_LOCAL_SUPERMODE_CURVED_COUPLER_SCREEN"},
        )
        self.assertFalse(self.report["fabrication_ready"])
        self.assertFalse(self.report["full_3d_curved_coupler_validated"])

    def test_local_supermode_sweep_uses_exact_nominal_geometry(self) -> None:
        solver = self.report["solver"]
        self.assertEqual(solver["femwell_commit"], "be2c54763f6215757fd2dac543c9385a82ca5b26")
        self.assertEqual(solver["wavelength_nm"], 1550.0)
        self.assertEqual(solver["core_width_um"], 1.2)
        self.assertEqual(solver["radius_um"], 80.0)
        self.assertEqual(solver["nominal_edge_gap_um"], 0.5)
        gaps = [item["edge_gap_um"] for item in self.report["local_supermode_samples"]]
        self.assertEqual(gaps, [0.5, 0.75, 1.1, 1.7, 2.8, 4.5])
        self.assertTrue(all(item["delta_neff"] > 0.0 for item in self.report["local_supermode_samples"]))

    def test_ring_ring_and_bus_ring_integrals_are_finite(self) -> None:
        results = self.report["finite_interaction_screens"]
        self.assertEqual(set(results), {"ring_ring", "bus_ring"})
        for result in results.values():
            self.assertGreater(result["coupling_phase_integral_rad"], 0.0)
            self.assertGreater(result["effective_interaction_length_um"], 0.0)
            self.assertGreaterEqual(result["ideal_lossless_cross_power_fraction"], 0.0)
            self.assertLessEqual(result["ideal_lossless_cross_power_fraction"], 1.0)
            self.assertTrue(math.isfinite(result["tail_upper_bound_fraction_conditional_on_monotonic_decay"]))
            self.assertGreaterEqual(result["tail_upper_bound_fraction_conditional_on_monotonic_decay"], 0.0)

    def test_ring_ring_geometry_opens_gap_twice_as_fast_as_bus_ring(self) -> None:
        from importlib.util import spec_from_file_location, module_from_spec

        spec = spec_from_file_location(
            "curved_coupler_screen",
            ROOT / "tools" / "analyze_sin300_curved_couplers.py",
        )
        module = module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        import numpy as np

        y = np.asarray([0.0, 2.0, 4.0])
        rr = module.curved_gap_um(y, 80.0, 0.5, "ring_ring")
        br = module.curved_gap_um(y, 80.0, 0.5, "bus_ring")
        self.assertAlmostEqual(float(rr[0]), 0.5)
        self.assertAlmostEqual(float(br[0]), 0.5)
        self.assertGreater(float(rr[-1] - 0.5), float(br[-1] - 0.5))
        self.assertAlmostEqual(float(rr[-1] - 0.5), 2.0 * float(br[-1] - 0.5), places=10)


if __name__ == "__main__":
    unittest.main()

