"""Tests for the FEMwell full-vector and thermal cross-section CI report."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "results" / "sin300_femwell_full_vector_thermal.json"


class FemwellValidationReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not REPORT.is_file():
            raise FileNotFoundError(
                "Run tools/femwell/run_sin300_femwell_validation.py before these tests."
            )
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_report_is_not_fabrication_release(self) -> None:
        self.assertFalse(self.report["fabrication_ready"])
        self.assertIn("NOT_FABRICATION_QUALIFICATION", self.report["status"])

    def test_full_vector_single_and_pair_modes_are_physical(self) -> None:
        optical = self.report["optical"]
        single = optical["single_guide"]
        self.assertGreater(single["effective_index_1550"], 1.448)
        self.assertLess(single["effective_index_1550"], 2.063)
        self.assertGreater(single["group_index_1550"], 1.448)
        self.assertGreater(single["ring_fsr_ghz"], 0.0)
        self.assertGreater(single["spectral_modes"][1]["te_fraction"], 0.5)
        pair = optical["straight_parallel_pair"]
        self.assertGreater(pair["delta_neff_even_odd"], 0.0)
        self.assertGreater(pair["spatial_coupling_coefficient_per_m"], 0.0)
        self.assertGreater(pair["approx_3db_transfer_length_um"], 0.0)

    def test_radius_aware_bent_guide_mode_is_finite(self) -> None:
        bent = self.report["optical"]["single_guide"]["radius_aware_bent_guide_neff_1550"]
        self.assertTrue(1.448 < bent < 2.063)

    def test_thermal_solver_produces_positive_temperature_and_resistance(self) -> None:
        nominal = self.report["electrothermal"]["nominal"]
        self.assertGreater(nominal["core_average_temperature_rise_k"], 0.0)
        self.assertGreater(nominal["heater_average_temperature_rise_k"], 0.0)
        self.assertGreater(nominal["thermal_impedance_core_k_m_per_w"], 0.0)
        self.assertGreater(
            nominal["implied_cross_section_ring_thermal_resistance_k_per_w"], 0.0
        )

    def test_thermal_conductivity_scenarios_bracket_nominal(self) -> None:
        nominal = self.report["electrothermal"]["nominal"][
            "thermal_impedance_core_k_m_per_w"
        ]
        corners = self.report["electrothermal"]["conductivity_corner_sensitivity"]
        self.assertEqual(len(corners), 2)
        values = [item["thermal_impedance_core_k_m_per_w"] for item in corners]
        self.assertTrue(all(value > 0.0 for value in values))
        self.assertLessEqual(min(values), nominal * 1.25)
        self.assertGreaterEqual(max(values), nominal * 0.8)

    def test_full_vector_thermo_optic_shift_is_finite(self) -> None:
        shift = self.report["electrothermal"]["full_vector_thermo_optic_perturbation"][
            "resonance_wavelength_shift_pm_per_unit_w_m_scenario"
        ]
        self.assertTrue(abs(shift) < 1e6)
        self.assertGreater(
            len(self.report["qualification_blockers"]), 0
        )


if __name__ == "__main__":
    unittest.main()
