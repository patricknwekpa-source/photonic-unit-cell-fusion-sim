from __future__ import annotations

import unittest

from tools.audit_sin300_optical_test_coupon import audit


class Sin300OpticalTestCouponTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = audit()

    def test_master_has_expected_device_and_grating_counts(self) -> None:
        self.assertEqual(self.report["device_count"], 20)
        self.assertEqual(self.report["grating_coupler_count"], 40)

    def test_cutback_lengths_and_repeats(self) -> None:
        self.assertEqual(self.report["cutback_lengths_mm"], [0.5, 1.0, 2.0, 4.0, 8.0])
        self.assertEqual(self.report["cutback_repeats_per_length"], 3)

    def test_grating_repeatability_has_five_references(self) -> None:
        self.assertEqual(self.report["grating_reference_repeats"], 5)

    def test_manual_probe_not_package_alignment(self) -> None:
        self.assertFalse(self.report["package_aligned"])
        self.assertFalse(self.report["device_row_pitch_is_fibre_array_pitch"])

    def test_candidate_is_not_fabrication_ready(self) -> None:
        self.assertFalse(self.report["fabrication_ready"])

    def test_expected_layer_polygon_counts(self) -> None:
        self.assertEqual(
            self.report["polygon_counts"],
            {"layer_203_0": 60, "layer_204_0": 1200, "layer_99_0": 1},
        )


if __name__ == "__main__":
    unittest.main()
