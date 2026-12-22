"""Unit tests for parameterized SiN300 optical and electrothermal models."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import analyze_sin300_heater_electrothermal as thermal  # noqa: E402
import analyze_sin300_crow_supermodes as crow  # noqa: E402


class SiN300ParameterizedPhysicsTests(unittest.TestCase):
    def test_heater_resistance_and_power_are_positive(self) -> None:
        result = thermal.estimate_electrical(
            radius_um=77.0,
            sweep_deg=300.0,
            lead_um=40.0,
            width_um=2.0,
            thickness_um=0.22,
            resistivity_ohm_m=1e-6,
            voltages_v=[1.0, 2.0],
        )
        self.assertGreater(result["resistance_ohm_excluding_contacts"], 0)
        self.assertAlmostEqual(
            result["voltage_sweep"][1]["power_mw"],
            4.0 * result["voltage_sweep"][0]["power_mw"],
            places=9,
        )

    def test_thermal_impedance_matrix_maps_power_to_crosstalk(self) -> None:
        matrix = [[0.0] * 8 for _ in range(8)]
        for i in range(8):
            matrix[i][i] = 1000.0
            if i > 0:
                matrix[i][i - 1] = 100.0
            if i < 7:
                matrix[i][i + 1] = 100.0
        report = thermal.estimate_temperature_rise([0.01] * 8, matrix)
        self.assertAlmostEqual(report["temperature_rise_k"][3], 12.0)
        self.assertTrue(report["crosstalk_included"])

    def test_supermode_split_extracts_coupling_rate(self) -> None:
        rate = crow.coupling_rate_from_supermodes(193.1e12, 193.0e12)
        self.assertAlmostEqual(rate, 3.141592653589793e11, delta=1.0)

    def test_eight_ring_chain_has_eight_eigenfrequencies(self) -> None:
        modes = crow.crow_eigenfrequencies_rad_s([0.0] * 8, [2.0] * 7)
        self.assertEqual(len(modes), 8)
        self.assertAlmostEqual(sum(modes), 0.0, places=8)

    def test_fsr_requires_actual_group_index(self) -> None:
        fsr = crow.ring_fsr_hz(80.0, 1.9)
        self.assertGreater(fsr, 0.0)


if __name__ == "__main__":
    unittest.main()
