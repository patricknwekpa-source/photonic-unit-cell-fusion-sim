from __future__ import annotations

import json
import unittest
from pathlib import Path

from tools.analyze_sin300_bend_measurements import analyze_measurements
from tools.analyze_sin300_cutback_measurements import load_plan


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "gds" / "open_pdk_sin300" / "sin300_bend_loss_coupon_manifest.json"


def base_row(device_id: str, structure_type: str, length_mm: float, loss_db: float, run_id: str = "run-A") -> dict[str, str]:
    return {
        "run_id": run_id,
        "device_id": device_id,
        "structure_type": structure_type,
        "die_id": "die-A",
        "wafer_or_lot_id": "lot-A",
        "measurement_date_utc": "2026-12-25T12:00:00Z",
        "wavelength_nm": "1550",
        "polarization": "TE",
        "chip_temperature_c": "25.0",
        "input_power_dbm": "0.0",
        "output_power_dbm": f"{-loss_db:.8f}",
        "insertion_loss_db": f"{loss_db:.8f}",
        "waveguide_length_mm": f"{length_mm:.9f}",
        "bend_radius_um": "",
        "bend_angle_deg": "",
        "bend_count": "",
        "bend_path_configuration": "",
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


class Sin300BendMeasurementAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plan = load_plan()
        if not MANIFEST.is_file():
            raise FileNotFoundError("Run the bend-coupon generator before this test.")
        cls.manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    def make_cutback_rows(self) -> list[dict[str, str]]:
        rows = []
        for length in self.plan["structures"]["waveguide_cutback"]["straight_lengths_mm"]:
            length_cm = float(length) / 10.0
            for repeat, jitter in enumerate((-0.01, 0.0, 0.01)):
                loss = 9.5 + 0.60 * length_cm + jitter
                rows.append(base_row(f"CUT-{length}-{repeat}", "waveguide_cutback", float(length), loss))
        return rows

    def make_bend_rows(self, omit_one: bool = False) -> list[dict[str, str]]:
        rows = []
        for device in self.manifest["devices"]:
            row = base_row(
                str(device["device_id"]),
                "bend_loss",
                float(device["waveguide_centerline_length_mm"]),
                9.5 + 0.60 * float(device["waveguide_centerline_length_mm"]) / 10.0 + 0.14,
            )
            row["bend_radius_um"] = str(device["bend_radius_um"])
            row["bend_angle_deg"] = str(device["bend_angle_deg"])
            row["bend_count"] = str(device["bend_count"])
            row["bend_path_configuration"] = str(device["bend_path_configuration"])
            rows.append(row)
        if omit_one:
            rows.pop(0)
        return rows

    def test_recovers_excess_loss_per_bend_from_matched_cutback(self) -> None:
        report = analyze_measurements(
            self.make_bend_rows(), self.make_cutback_rows(), self.plan, self.manifest
        )
        self.assertEqual(report["status"], "BEND_ANALYSIS_COMPLETE")
        self.assertEqual(report["analysed_bend_device_count"], 24)
        values = [
            item["excess_loss_db_per_bend"]
            for item in report["device_results"]
        ]
        for value in values:
            self.assertAlmostEqual(value, 0.07, places=5)
        self.assertFalse(report["physical_measurement_provenance_verified"])

    def test_missing_repeats_are_flagged(self) -> None:
        report = analyze_measurements(
            self.make_bend_rows(omit_one=True), self.make_cutback_rows(), self.plan, self.manifest
        )
        self.assertEqual(report["status"], "BEND_ANALYSIS_COMPLETE_WITH_REPLICATE_GAPS")
        self.assertEqual(len(report["replicate_gaps"]), 1)

    def test_rejects_length_that_does_not_match_generated_gds(self) -> None:
        rows = self.make_bend_rows()
        rows[0]["waveguide_length_mm"] = "0.75"
        with self.assertRaises(ValueError):
            analyze_measurements(rows, self.make_cutback_rows(), self.plan, self.manifest)

    def test_refuses_to_extrapolate_outside_measured_cutback_lengths(self) -> None:
        cutback_rows = [
            row for row in self.make_cutback_rows()
            if float(row["waveguide_length_mm"]) > 0.5
        ]
        with self.assertRaisesRegex(ValueError, "refusing to extrapolate"):
            analyze_measurements(
                self.make_bend_rows(), cutback_rows, self.plan, self.manifest
            )

    def test_requires_matching_cutback_measurement_context(self) -> None:
        bend_rows = self.make_bend_rows()
        bend_rows[0]["run_id"] = "different-run"
        with self.assertRaises(ValueError):
            analyze_measurements(bend_rows, self.make_cutback_rows(), self.plan, self.manifest)

    def test_rejects_wrong_bend_count(self) -> None:
        rows = self.make_bend_rows()
        rows[0]["bend_count"] = "1"
        with self.assertRaises(ValueError):
            analyze_measurements(rows, self.make_cutback_rows(), self.plan, self.manifest)


if __name__ == "__main__":
    unittest.main()
