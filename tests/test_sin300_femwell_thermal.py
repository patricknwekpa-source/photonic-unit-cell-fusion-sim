"""CI report checks for the FEMwell 2-D heater thermal cross-section."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "results" / "sin300_femwell_thermal_cross_section.json"


@unittest.skipUnless(REPORT.is_file(), "The optional FEMwell thermal report is generated in its dedicated CI job.")
class FemwellThermalCrossSectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_report_is_explicitly_not_fabrication_qualification(self) -> None:
        self.assertFalse(self.report["fabrication_ready"])
        self.assertIn("NOT_3D_ARRAY", self.report["status"])

    def test_thermal_fem_produces_positive_temperature_and_impedance(self) -> None:
        nominal = self.report["nominal"]
        self.assertGreater(nominal["core_average_temperature_rise_k"], 0.0)
        self.assertGreater(nominal["heater_average_temperature_rise_k"], 0.0)
        self.assertGreater(nominal["thermal_impedance_core_k_m_per_w"], 0.0)
        self.assertGreater(nominal["implied_arc_thermal_resistance_k_per_w_scenario"], 0.0)
        self.assertAlmostEqual(
            nominal["heater_arc_power_w_for_unit_w_m_scenario"],
            nominal["modeled_heater_arc_length_m"],
            delta=1e-12,
        )

    def test_material_conductivity_corners_and_mode_perturbation_are_finite(self) -> None:
        corners = self.report["conductivity_corner_sensitivity"]
        self.assertEqual(len(corners), 2)
        for case in [self.report["nominal"], *corners]:
            self.assertGreater(case["thermal_impedance_core_k_m_per_w"], 0.0)
        perturbation = self.report["full_vector_thermo_optic_perturbation"]
        self.assertGreater(perturbation["group_index_used"], 1.0)
        self.assertLess(abs(perturbation["resonance_wavelength_shift_pm_scenario"]), 1e6)

    def test_qualification_blockers_are_explicit(self) -> None:
        self.assertGreater(len(self.report["qualification_blockers"]), 0)


if __name__ == "__main__":
    unittest.main()
