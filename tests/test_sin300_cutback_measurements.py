from __future__ import annotations

import unittest

from tools.analyze_sin300_cutback_measurements import analyze_rows, load_plan


def measurement_row(device_id: str, length_mm: float, loss_db: float, run_id: str = "run-A") -> dict[str, str]:
    return {
        "run_id": run_id,
        "device_id": device_id,
        "structure_type": "waveguide_cutback",
        "die_id": "die-A",
        "wafer_or_lot_id": "lot-A",
        "measurement_date_utc": "2026-12-25T12:00:00Z",
        "wavelength_nm": "1550",
        "polarization": "TE",
        "chip_temperature_c": "25.0",
        "input_power_dbm": "0.0",
        "output_power_dbm": f"{-loss_db:.8f}",
        "insertion_loss_db": f"{loss_db:.8f}",
        "waveguide_length_mm": f"{length_mm:.6f}",
        "bend_radius_um": "",
        "bend_angle_deg": "",
        "bus_gap_um": "",
        "resonance_wavelength_nm": "",
        "fsr_ghz": "",
        "loaded_quality_factor": "",
        "intrinsic_quality_factor": "",
        "external_quality_factor": "",
        "extinction_ratio_db": "",
        "fit_r_squared": "",
        "fit_residual_db": "",
        "raw_spectrum_file": f"raw/{device_id}.csv",
        "calibration_reference": "cal-001",
        "fibre_alignment": "individually optimized",
        "operator_notes": "synthetic unit-test fixture only",
    }


class Sin300CutbackMeasurementAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plan = load_plan()

    def make_dataset(self, run_id: str = "run-A", repeats: int = 3) -> list[dict[str, str]]:
        rows = []
        for length in self.plan["structures"]["waveguide_cutback"]["straight_lengths_mm"]:
            for repeat in range(repeats):
                # A deterministic 0.60 dB/cm line with small symmetric repeat noise.
                length_cm = float(length) / 10.0
                jitter = (-0.01, 0.0, 0.01)[repeat % 3]
                loss = 9.5 + 0.60 * length_cm + jitter
                rows.append(measurement_row(f"{run_id}-{length}-{repeat}", float(length), loss, run_id))
        return rows

    def test_recovers_propagation_loss_and_keeps_intercept_combined(self) -> None:
        report = analyze_rows(self.make_dataset(), self.plan)
        self.assertEqual(report["status"], "CUTBACK_ANALYSIS_COMPLETE")
        self.assertEqual(report["quality_assessment_reference_db_per_cm"], 0.6)
        self.assertFalse(report["quality_assessment_reference_is_guarantee"])
        fit = report["results"][0]["fit"]
        self.assertAlmostEqual(fit["propagation_loss_db_per_cm"], 0.60, places=6)
        self.assertAlmostEqual(fit["fit_intercept_db"], 9.5, places=6)
        self.assertGreater(fit["r_squared"], 0.99)
        self.assertIn("both grating couplers", fit["intercept_interpretation"])
        self.assertFalse(report["physical_measurement_provenance_verified"])

    def test_polarization_case_is_normalized_before_grouping(self) -> None:
        rows = self.make_dataset()
        rows[0]["polarization"] = "te"
        report = analyze_rows(rows, self.plan)
        self.assertEqual(report["group_count"], 1)
        self.assertEqual(report["status"], "CUTBACK_ANALYSIS_COMPLETE")

    def test_groups_runs_separately(self) -> None:
        rows = self.make_dataset("run-A") + self.make_dataset("run-B")
        report = analyze_rows(rows, self.plan)
        self.assertEqual(report["group_count"], 2)
        self.assertEqual({r["context"]["run_id"] for r in report["results"]}, {"run-A", "run-B"})

    def test_under_replicated_lengths_are_flagged_without_hiding_fit(self) -> None:
        rows = self.make_dataset(repeats=2)
        report = analyze_rows(rows, self.plan)
        self.assertEqual(report["status"], "CUTBACK_ANALYSIS_COMPLETE_WITH_REPLICATE_GAPS")
        result = report["results"][0]
        self.assertEqual(result["status"], "CUTBACK_FIT_WITH_REPEAT_GAPS")
        self.assertTrue(result["flags"])

    def test_rejects_unplanned_length(self) -> None:
        rows = self.make_dataset()
        rows[0]["waveguide_length_mm"] = "3.0"
        with self.assertRaises(ValueError):
            analyze_rows(rows, self.plan)

    def test_rejects_wavelength_outside_measurement_band(self) -> None:
        rows = self.make_dataset()
        rows[0]["wavelength_nm"] = "1700"
        with self.assertRaises(ValueError):
            analyze_rows(rows, self.plan)

    def test_rejects_wrong_polarization(self) -> None:
        rows = self.make_dataset()
        rows[0]["polarization"] = "TM"
        with self.assertRaises(ValueError):
            analyze_rows(rows, self.plan)

    def test_rejects_missing_provenance(self) -> None:
        rows = self.make_dataset()
        rows[0]["raw_spectrum_file"] = ""
        with self.assertRaises(ValueError):
            analyze_rows(rows, self.plan)


if __name__ == "__main__":
    unittest.main()
