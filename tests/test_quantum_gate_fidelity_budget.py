from __future__ import annotations

import math
import unittest
import yaml
from pathlib import Path

from tools.quantum_gate_fidelity_budget import (
    analyze,
    required_visibility,
    type1_fusion_cz_proxy,
    theta_for_helstrom_error,
    xpm_cavity_phase_rad,
)

ROOT = Path(__file__).resolve().parents[1]


class QuantumGateFidelityBudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = yaml.safe_load((ROOT / "config" / "quantum_gate_fidelity_gate.yaml").read_text())
        cls.cz = yaml.safe_load((ROOT / "config" / "cz_test_params.yaml").read_text())

    def test_acceptance_threshold_is_99_percent(self) -> None:
        self.assertEqual(self.config["acceptance"]["average_gate_fidelity_target"], 0.99)
        self.assertEqual(self.config["acceptance"]["heralded_success_probability_minimum"], 0.01)

    def test_reference_proxy_reproduces_current_94_percent_scenario(self) -> None:
        value = type1_fusion_cz_proxy(0.98, 0.01)
        self.assertAlmostEqual(value, 0.9417654872, places=9)
        self.assertLess(value, 0.99)

    def test_illustrative_budget_point_exceeds_99_percent_but_is_model_only(self) -> None:
        report = analyze(self.config, self.cz)
        scenario = report["type1_fusion_proxy"]["illustrative_99_percent_scenario"]
        self.assertGreaterEqual(scenario["conditional_cz_fidelity_proxy"], 0.99)
        self.assertEqual(scenario["data_class"], "ILLUSTRATIVE_MODEL_SCENARIO_NOT_MEASURED_DEVICE_DATA")
        self.assertFalse(report["physical_gate_fidelity_verified"])
        self.assertEqual(report["physical_process_tomography_gate"]["status"], "BLOCKED_NO_MEASURED_PROCESS_TOMOGRAPHY")

    def test_visibility_budget_boundary_is_exact(self) -> None:
        mu = 0.001
        visibility = required_visibility(0.99, mu)
        self.assertAlmostEqual(type1_fusion_cz_proxy(visibility, mu), 0.99, places=12)
        self.assertGreater(visibility, 0.99)
        self.assertLess(visibility, 1.0)

    def test_xpm_phase_shortfall_is_exposed_not_hidden(self) -> None:
        report = analyze(self.config, self.cz)
        self.assertAlmostEqual(xpm_cavity_phase_rad(self.cz), 5.2794067e-8, delta=1e-14)
        self.assertAlmostEqual(theta_for_helstrom_error(12.0, 0.01), 0.1498837, places=6)
        self.assertGreater(report["xpm_parity_readout_screen"]["phase_shortfall_factor"], 1e6)
        self.assertEqual(report["xpm_parity_readout_screen"]["status"], "BELOW_REQUIRED_PHASE")

    def test_budget_metrics_are_finite_and_bounded(self) -> None:
        report = analyze(self.config, self.cz)
        for scenario in (
            report["type1_fusion_proxy"]["reference_scenario"],
            report["type1_fusion_proxy"]["illustrative_99_percent_scenario"],
        ):
            self.assertTrue(math.isfinite(scenario["conditional_cz_fidelity_proxy"]))
            self.assertTrue(0.0 <= scenario["conditional_cz_fidelity_proxy"] <= 1.0)
            self.assertTrue(0.0 <= scenario["two_fusion_clean_herald_probability"] <= 1.0)


if __name__ == "__main__":
    unittest.main()
