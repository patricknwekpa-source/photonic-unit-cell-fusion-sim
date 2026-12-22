"""Regression tests for the expanded SiN300 material/mode/thermal screens."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import solve_sin300_scalar_modes as optical  # noqa: E402
import analyze_sin300_thermal_line_source as thermal  # noqa: E402

MATERIALS = yaml.safe_load(
    (ROOT / "config" / "sin300_material_properties.yaml").read_text(encoding="utf-8")
)
HEATER = yaml.safe_load(
    (ROOT / "config" / "sin300_heater_model.yaml").read_text(encoding="utf-8")
)


class SiN300AdvancedValidationTests(unittest.TestCase):
    def test_pinned_pdk_material_indices_interpolate_at_1550(self) -> None:
        cfg = MATERIALS["optical"]
        n_sin = optical.linear_material_index(cfg["sin_refractive_index"], 1550.0)
        n_oxide = optical.linear_material_index(cfg["sio2_refractive_index"], 1550.0)
        self.assertAlmostEqual(n_sin, 2.0625534207, places=8)
        self.assertAlmostEqual(n_oxide, 1.4483527353, places=8)
        self.assertGreater(n_sin, n_oxide)

    def test_scalar_single_guide_mode_is_bound_between_cladding_and_core(self) -> None:
        cfg = MATERIALS["optical"]
        result = optical.solve_scalar_modes([0.0], 1550.0, cfg, mode_count=1)
        neff = result["effective_indices"][0]
        self.assertGreater(neff, result["n_cladding"])
        self.assertLess(neff, result["n_core"])
        self.assertGreater(result["core_intensity_fractions"][0], 0.0)
        self.assertLess(result["core_intensity_fractions"][0], 1.0)

    def test_pair_supermodes_produce_positive_straight_coupling_diagnostic(self) -> None:
        cfg = MATERIALS["optical"]
        sep = cfg["cross_section"]["guide_center_separation_um"]
        result = optical.solve_scalar_modes([-sep / 2, sep / 2], 1550.0, cfg, mode_count=2)
        split = result["effective_indices"][0] - result["effective_indices"][1]
        self.assertGreater(split, 0.0)
        self.assertLess(split, 0.1)

    def test_two_line_sources_are_energy_normalized_to_one_heater_power(self) -> None:
        path_m = 483.1710572e-6
        qprime = thermal.line_source_power_per_length(1.0, path_m, source_count=2)
        self.assertAlmostEqual(qprime * path_m * 2, 1.0, places=12)

    def test_thermal_impedance_decreases_when_layer_conductivity_increases(self) -> None:
        low = yaml.safe_load(
            (ROOT / "config" / "sin300_material_properties.yaml").read_text(encoding="utf-8")
        )
        high = yaml.safe_load(
            (ROOT / "config" / "sin300_material_properties.yaml").read_text(encoding="utf-8")
        )
        low["thermal"]["oxide_k_w_mk_nominal"] = 1.35
        low["thermal"]["sin_k_w_mk_nominal"] = 0.15
        low["thermal"]["silicon_k_w_mk_nominal"] = 130.0
        high["thermal"]["oxide_k_w_mk_nominal"] = 1.55
        high["thermal"]["sin_k_w_mk_nominal"] = 30.0
        high["thermal"]["silicon_k_w_mk_nominal"] = 160.0
        r_low = thermal.build_thermal_impedance_matrix(
            low, HEATER, samples=2048, domain_width_um=4000.0
        )
        r_high = thermal.build_thermal_impedance_matrix(
            high, HEATER, samples=2048, domain_width_um=4000.0
        )
        self.assertGreater(float(r_low.diagonal().mean()), float(r_high.diagonal().mean()))

    def test_thermal_line_source_returns_positive_8x8_matrix_and_crosstalk(self) -> None:
        matrix = thermal.build_thermal_impedance_matrix(
            MATERIALS, HEATER, samples=2048, domain_width_um=4000.0
        )
        self.assertEqual(matrix.shape, (8, 8))
        self.assertTrue((matrix > 0.0).all())
        fractions = (matrix.sum(axis=1) - matrix.diagonal()) / matrix.sum(axis=1)
        self.assertTrue((fractions > 0.0).all())
        self.assertTrue((fractions < 1.0).all())

    def test_electrical_scenario_range_is_ordered_and_no_safe_limit_is_inferred(self) -> None:
        scenarios = thermal.electrical_scenarios(HEATER)
        self.assertEqual(len(scenarios), 3)
        resistance = [item["resistance_ohm_excluding_contacts"] for item in scenarios]
        power_3v = [item["drive_sweep"][-1]["power_mw_estimate"] for item in scenarios]
        self.assertEqual(resistance, sorted(resistance))
        self.assertEqual(power_3v, sorted(power_3v, reverse=True))
        self.assertTrue(all("No safe voltage" in item["limits"] for item in scenarios))


if __name__ == "__main__":
    unittest.main()
