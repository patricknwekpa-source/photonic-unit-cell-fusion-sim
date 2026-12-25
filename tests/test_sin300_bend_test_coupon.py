from __future__ import annotations

import unittest

from tools.audit_sin300_bend_test_coupon import audit


class Sin300BendLossCouponTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = audit()

    def test_expected_path_and_grating_counts(self) -> None:
        self.assertEqual(self.report["device_count"], 24)
        self.assertEqual(self.report["grating_coupler_count"], 48)

    def test_radius_angle_repeat_matrix(self) -> None:
        self.assertEqual(self.report["bend_radii_um"], [30.0, 50.0, 80.0, 120.0])
        self.assertEqual(self.report["bend_angles_deg"], [90.0, 180.0])
        self.assertEqual(self.report["repeats_per_radius_angle"], 3)
        self.assertEqual(self.report["bend_count_per_path"], 2)

    def test_uses_cutback_compatible_grating_orientation(self) -> None:
        self.assertFalse(self.report["package_aligned"])
        self.assertFalse(self.report["device_row_pitch_is_fibre_array_pitch"])

    def test_candidate_is_not_fabrication_ready(self) -> None:
        self.assertFalse(self.report["fabrication_ready"])

    def test_grating_core_overlap_is_recorded(self) -> None:
        self.assertEqual(self.report["grating_core_overlap_um"], 1.0)

    def test_layer_polygon_counts(self) -> None:
        self.assertGreaterEqual(self.report["polygon_counts"]["layer_203_0"], 72)
        self.assertEqual(self.report["minimum_layer_203_polygon_count"], 72)
        self.assertEqual(self.report["polygon_counts"]["layer_204_0"], 1440)
        self.assertEqual(self.report["polygon_counts"]["layer_99_0"], 1)


if __name__ == "__main__":
    unittest.main()
