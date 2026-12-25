from __future__ import annotations

import copy
import unittest

from tools.run_sin300_3d_coupler_convergence import (
    assemble_study_report,
    build_plan,
    compare_reports,
    load_study,
)
from tools.simulate_sin300_3d_curved_coupler import load_inputs


class SiN300ConvergencePlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.study = load_study()
        cls.materials, cls.model = load_inputs()

    def test_full_plan_contains_required_mesh_pml_and_domain_cases(self) -> None:
        cases, comparisons = build_plan(self.study, self.model, "all")
        self.assertEqual(
            [20, 25, 30, 35],
            [
                case["resolution_pixels_per_um"]
                for case in cases
                if case["case_id"].startswith("mesh_")
            ],
        )
        self.assertTrue(any(item["group"] == "mesh" for item in comparisons))
        self.assertTrue(any(item["group"] == "pml" for item in comparisons))
        self.assertEqual(4, sum(item["group"] == "domain" for item in comparisons))
        self.assertEqual(len(cases), len({case["case_id"] for case in cases}))
        self.assertEqual(10, len(cases))

    def test_pml_sweep_keeps_the_non_pml_domain_fixed(self) -> None:
        cases, _ = build_plan(self.study, self.model, "pml")
        base_inner = None
        for case in cases:
            pml = case["pml_thickness_um"]
            inner = tuple(size / 2.0 - pml for size in case["cell_sizes_um"])
            if base_inner is None:
                base_inner = inner
            for actual, expected in zip(inner, base_inner):
                self.assertAlmostEqual(actual, expected, places=8)

    def test_domain_sweep_expands_one_axis_at_a_time_and_combined_domain(self) -> None:
        cases, comparisons = build_plan(self.study, self.model, "domain")
        base = next(case for case in cases if "domain_base" in case["aliases"])
        base_sizes = base["cell_sizes_um"]
        variants = [
            case for case in cases
            if case["case_id"].startswith("domain_") and case is not base
        ]
        self.assertEqual(4, len(variants))
        self.assertTrue(any(
            c["cell_sizes_um"][0] > base_sizes[0]
            and c["cell_sizes_um"][1:] == base_sizes[1:]
            for c in variants
        ))
        self.assertTrue(any(
            c["cell_sizes_um"][1] > base_sizes[1]
            and c["cell_sizes_um"][0] == base_sizes[0]
            and c["cell_sizes_um"][2] == base_sizes[2]
            for c in variants
        ))
        self.assertTrue(any(
            c["cell_sizes_um"][2] > base_sizes[2]
            and c["cell_sizes_um"][:2] == base_sizes[:2]
            for c in variants
        ))
        self.assertTrue(any(
            all(a > b for a, b in zip(c["cell_sizes_um"], base_sizes))
            for c in variants
        ))
        self.assertEqual(4, sum(item["group"] == "domain" for item in comparisons))

    def test_plan_does_not_modify_base_model(self) -> None:
        before = copy.deepcopy(self.model)
        build_plan(self.study, self.model, "all")
        self.assertEqual(before, self.model)

    def test_plan_rejects_mesh_sweep_that_omits_qualification_resolution(self) -> None:
        modified = copy.deepcopy(self.study)
        modified["sweeps"]["mesh_resolution_pixels_per_um"] = [8, 12, 20]
        with self.assertRaises(ValueError):
            build_plan(modified, self.model, "mesh")


class SiN300ConvergenceComparatorTests(unittest.TestCase):
    metrics = {
        "complex_s_parameters": [
            "S11_bus_reflection",
            "S21_bus_through",
            "S21_curved_guide_cross",
            "S21_straight_reference",
        ],
        "power_fractions": [
            "bus_reflection",
            "bus_through",
            "curved_guide_cross",
            "straight_reference_bus_through",
            "straight_reference_flux_transmission",
        ],
    }
    tolerances = {
        "complex_absolute": 0.01,
        "complex_relative": 0.02,
        "phase_degrees": 2.0,
        "phase_comparison_floor": 0.05,
        "power_absolute": 0.01,
    }

    def report(self, shift: float = 0.0) -> dict:
        s = {
            "S11_bus_reflection": (0.10 + shift) + 0.02j,
            "S21_bus_through": (0.80 - shift) + 0.10j,
            "S21_curved_guide_cross": (0.30 + shift) - 0.05j,
            "S21_straight_reference": 0.999 + 0j,
        }
        powers = {
            "bus_reflection": 0.010,
            "bus_through": 0.650 - shift,
            "curved_guide_cross": 0.090 + shift,
            "straight_reference_bus_through": 0.999,
            "straight_reference_flux_transmission": 0.996,
        }
        return {
            "ports": {
                "s_parameters": {
                    name: {"real": value.real, "imag": value.imag}
                    for name, value in s.items()
                }
            },
            "power_fractions": powers,
        }

    def test_identical_reports_converge(self) -> None:
        result = compare_reports(self.report(), self.report(), self.tolerances, self.metrics)
        self.assertTrue(result["passed"])
        self.assertEqual(9, len(result["checks"]))

    def test_large_complex_or_power_change_fails(self) -> None:
        result = compare_reports(
            self.report(), self.report(shift=0.08), self.tolerances, self.metrics
        )
        self.assertFalse(result["passed"])
        self.assertTrue(any(not item["passed"] for item in result["checks"]))

    def test_small_parameter_phase_is_not_misclassified(self) -> None:
        reference = self.report()
        candidate = self.report()
        reference["ports"]["s_parameters"]["S11_bus_reflection"] = {"real": 1e-5, "imag": 0.0}
        candidate["ports"]["s_parameters"]["S11_bus_reflection"] = {"real": 0.0, "imag": 1e-5}
        result = compare_reports(reference, candidate, self.tolerances, self.metrics)
        item = next(c for c in result["checks"] if c["metric"] == "S11_bus_reflection")
        self.assertFalse(item["phase_check_applicable"])
        self.assertTrue(item["passed"])

    def test_partial_study_can_never_claim_full_convergence(self) -> None:
        study = load_study()
        materials, model = load_inputs()
        cases, comparisons = build_plan(study, model, "mesh")
        fake_results = {case["case_id"]: self.report() for case in cases}
        report = assemble_study_report(study, "mesh", cases, comparisons, fake_results, {})
        self.assertEqual("PARTIAL_STUDY_PASSED_NOT_FULL_CONVERGENCE", report["status"])
        self.assertFalse(report["qualification"]["full_numerical_convergence_established"])
        self.assertFalse(report["fabrication_ready"])
        self.assertFalse(report["promotion_to_circuit_model_allowed"])


if __name__ == "__main__":
    unittest.main()
