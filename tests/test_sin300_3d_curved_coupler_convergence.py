from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.run_sin300_3d_coupler_convergence import (
    assemble_study_report,
    build_plan,
    compare_reports,
    load_study,
    run_study,
    _comparison_design_check,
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
        mesh_cases = [case for case in cases if case["case_id"].startswith("mesh_")]
        self.assertEqual(
            [86_400_000, 168_750_000, 291_600_000, 463_050_000],
            [case["estimated_yee_grid_points"] for case in mesh_cases],
        )
        for case in cases:
            self.assertEqual(
                case["estimated_yee_grid_points"],
                __import__("math").prod(case["estimated_yee_grid_dimensions"]),
            )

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
        fake_results = {}
        for case in cases:
            item = self.report()
            item["solver"] = {
                "dimensions": 3,
                "resolution_pixels_per_um": case["resolution_pixels_per_um"],
            }
            item["convergence_case"] = {
                "case_id": case["case_id"],
                "pml_thickness_um": case["pml_thickness_um"],
                "cell_sizes_um": case["cell_sizes_um"],
            }
            fake_results[case["case_id"]] = item
        report = assemble_study_report(study, "mesh", cases, comparisons, fake_results, {})
        self.assertEqual("PARTIAL_STUDY_PASSED_NOT_FULL_CONVERGENCE", report["status"])
        self.assertFalse(report["qualification"]["full_numerical_convergence_established"])
        self.assertFalse(report["fabrication_ready"])
        self.assertFalse(report["promotion_to_circuit_model_allowed"])



class SiN300ConvergenceResumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.materials, cls.model = load_inputs()

    def fake_report(self, materials, model, *, resolution):
        return {
            "fabrication_ready": False,
            "solver": {
                "dimensions": 3,
                "resolution_pixels_per_um": resolution,
            },
            "material_model": {"pdk_commit": model["pdk_commit"]},
            "ports": {
                "s_parameters": {
                    "S11_bus_reflection": {"real": 0.10, "imag": 0.02},
                    "S21_bus_through": {"real": 0.80, "imag": 0.10},
                    "S21_curved_guide_cross": {"real": 0.30, "imag": -0.05},
                    "S21_straight_reference": {"real": 0.999, "imag": 0.0},
                }
            },
            "power_fractions": {
                "bus_reflection": 0.010,
                "bus_through": 0.650,
                "curved_guide_cross": 0.090,
                "straight_reference_bus_through": 0.999,
                "straight_reference_flux_transmission": 0.996,
            },
        }

    def test_completed_checkpoint_resumes_without_repeating_cases(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "mesh.json"
            with patch(
                "tools.run_sin300_3d_coupler_convergence.run_fdtd",
                side_effect=self.fake_report,
            ) as solver:
                first = run_study("mesh", output)
                self.assertEqual(4, solver.call_count)
                self.assertEqual("COMPLETE", first["run_state"])
            with patch(
                "tools.run_sin300_3d_coupler_convergence.run_fdtd",
                side_effect=AssertionError("completed case was rerun"),
            ):
                resumed = run_study("mesh", output, resume=True)
            self.assertEqual(4, resumed["completed_case_count"])
            self.assertEqual("COMPLETE", resumed["run_state"])

    def test_interrupted_run_reuses_completed_case_and_retries_failed_case(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "mesh.json"
            calls = {"count": 0}

            def stop_after_one(materials, model, *, resolution):
                calls["count"] += 1
                if calls["count"] == 2:
                    raise RuntimeError("simulated interruption")
                return self.fake_report(materials, model, resolution=resolution)

            with patch(
                "tools.run_sin300_3d_coupler_convergence.run_fdtd",
                side_effect=stop_after_one,
            ):
                with self.assertRaisesRegex(RuntimeError, "simulated interruption"):
                    run_study("mesh", output)
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual("FAILED", saved["run_state"])
            self.assertEqual(1, saved["completed_case_count"])

            with patch(
                "tools.run_sin300_3d_coupler_convergence.run_fdtd",
                side_effect=RuntimeError("second interruption"),
            ):
                with self.assertRaisesRegex(RuntimeError, "second interruption"):
                    run_study("mesh", output, resume=True)
            saved_again = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual("FAILED", saved_again["run_state"])
            self.assertTrue(saved_again["resume_history"])

            with patch(
                "tools.run_sin300_3d_coupler_convergence.run_fdtd",
                side_effect=self.fake_report,
            ) as solver:
                resumed = run_study("mesh", output, resume=True)
            self.assertEqual(3, solver.call_count)
            self.assertEqual(4, resumed["completed_case_count"])
            self.assertEqual("COMPLETE", resumed["run_state"])
            self.assertGreaterEqual(len(resumed["resume_history"]), 2)

    def test_resume_rejects_a_checkpoint_for_different_plan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "mesh.json"
            with patch(
                "tools.run_sin300_3d_coupler_convergence.run_fdtd",
                side_effect=self.fake_report,
            ):
                run_study("mesh", output)
            saved = json.loads(output.read_text(encoding="utf-8"))
            saved["plan_fingerprint"] = "not-the-current-plan"
            output.write_text(json.dumps(saved), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "does not match"):
                run_study("mesh", output, resume=True)

    def test_mesh_comparison_rejects_changed_physical_domain(self) -> None:
        reference = {
            "solver": {"resolution_pixels_per_um": 20},
            "convergence_case": {
                "pml_thickness_um": 1.0,
                "cell_sizes_um": [50.0, 13.5, 16.0],
            },
        }
        candidate = {
            "solver": {"resolution_pixels_per_um": 25},
            "convergence_case": {
                "pml_thickness_um": 1.0,
                "cell_sizes_um": [52.0, 13.5, 16.0],
            },
        }
        result = _comparison_design_check("mesh", reference, candidate)
        self.assertFalse(result["passed"])
        self.assertEqual("mesh_pair_must_refine_resolution_only", result["reason"])



if __name__ == "__main__":
    unittest.main()
