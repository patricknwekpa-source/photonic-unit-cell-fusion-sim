from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

from tools.simulate_sin300_3d_curved_coupler import (
    centerline_offset_um,
    centerline_slope,
    load_inputs,
    validate_inputs,
)

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "results" / "sin300_3d_curved_coupler_fdtd.json"


class SiN300Finite3DCurvedCouplerGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.materials, cls.model = load_inputs()
        cls.geometry = cls.model["geometry"]

    def test_material_and_geometry_are_pinned_to_sin300_profile(self) -> None:
        validate_inputs(self.materials, self.model)
        self.assertEqual(self.model["pdk_commit"], self.materials["provenance"]["pdk_commit"])
        self.assertEqual(self.geometry["ring_radius_um"], 80.0)
        self.assertEqual(self.geometry["core_width_um"], 1.2)
        self.assertEqual(self.geometry["core_thickness_um"], 0.3)
        simulation = self.model["simulation"]
        self.assertGreater(simulation["mode_monitor_span_y_um"], 3.5 * self.geometry["core_width_um"])
        mode_z_min = self.geometry["core_center_z_um"] - 0.5 * simulation["mode_monitor_span_z_um"]
        mode_z_max = self.geometry["core_center_z_um"] + 0.5 * simulation["mode_monitor_span_z_um"]
        substrate_top = self.geometry["core_center_z_um"] - 0.5 * self.geometry["core_thickness_um"] - self.geometry["box_thickness_um"]
        top_oxide = self.geometry["core_center_z_um"] + 0.5 * self.geometry["core_thickness_um"] + self.geometry["top_cladding_thickness_um"]
        self.assertGreater(mode_z_min, substrate_top, "MPB port supercell must not cut through the silicon substrate.")
        self.assertGreaterEqual(mode_z_max - top_oxide, 0.75, "MPB port supercell needs upper-cladding padding.")
        ring_port_x = (
            self.geometry["arc_half_length_um"]
            + self.geometry["tangent_transition_length_um"]
            + self.geometry["port_extension_um"]
        )
        ring_port_y = centerline_offset_um(ring_port_x, self.geometry)
        bus_upper_edge = self.geometry["bus_center_y_um"] + 0.5 * self.geometry["core_width_um"]
        ring_lower_edge = ring_port_y - 0.5 * self.geometry["core_width_um"]
        monitor_half_y = 0.5 * simulation["mode_monitor_span_y_um"]
        self.assertGreater(ring_port_y - monitor_half_y, bus_upper_edge)
        self.assertLess(
            float(self.geometry["bus_center_y_um"]) + monitor_half_y,
            ring_lower_edge,
        )
        self.assertLess(
            ring_port_y + monitor_half_y,
            0.5 * simulation["cell_size_y_um"] - simulation["pml_thickness_um"],
        )
        self.assertLess(
            abs(simulation["input_monitor_x_um"]),
            0.5 * simulation["cell_size_x_um"] - simulation["pml_thickness_um"],
        )
        self.assertGreaterEqual(
            abs(simulation["input_monitor_x_um"] - simulation["source_x_um"]),
            3.5,
            "Reference source must be separated from its input monitor to avoid near-source normalization.",
        )
        self.assertLess(
            abs(simulation["source_x_um"]),
            0.5 * simulation["cell_size_x_um"] - simulation["pml_thickness_um"],
        )
        self.assertLess(
            simulation["output_monitor_x_um"],
            0.5 * simulation["cell_size_x_um"] - simulation["pml_thickness_um"],
        )
        self.assertLess(
            0.5 * simulation["mode_monitor_span_z_um"],
            0.5 * simulation["cell_size_z_um"] - simulation["pml_thickness_um"],
        )

    def test_nominal_edge_gap_is_preserved_at_tangency(self) -> None:
        offset = centerline_offset_um(0.0, self.geometry)
        edge_gap = offset - self.geometry["bus_center_y_um"] - self.geometry["core_width_um"]
        self.assertAlmostEqual(edge_gap, self.geometry["bus_ring_edge_gap_um"], places=9)

    def test_local_curvature_matches_the_requested_ring_radius(self) -> None:
        h = 0.05
        second_difference = (
            centerline_offset_um(h, self.geometry)
            + centerline_offset_um(-h, self.geometry)
            - 2.0 * centerline_offset_um(0.0, self.geometry)
        ) / h**2
        self.assertAlmostEqual(second_difference, 1.0 / self.geometry["ring_radius_um"], delta=2e-5)

    def test_transition_is_smooth_and_straight_at_modal_ports(self) -> None:
        end = self.geometry["arc_half_length_um"] + self.geometry["tangent_transition_length_um"]
        self.assertAlmostEqual(centerline_slope(end, self.geometry), 0.0, places=8)
        self.assertAlmostEqual(centerline_slope(end + 1.0, self.geometry), 0.0, places=8)
        self.assertGreater(centerline_offset_um(end, self.geometry), centerline_offset_um(0.0, self.geometry))

    def test_finite_box_and_top_cladding_are_specified(self) -> None:
        self.assertEqual(self.geometry["box_thickness_um"], 3.0)
        self.assertEqual(self.geometry["top_cladding_thickness_um"], 2.0)
        self.assertFalse(self.model["substrate"]["pdk_supplied"])
        self.assertGreater(
            self.model["simulation"]["mode_monitor_span_z_um"],
            self.geometry["box_thickness_um"] + self.geometry["core_thickness_um"],
        )
        self.assertLess(
            self.model["simulation"]["mode_monitor_span_z_um"],
            self.model["simulation"]["cell_size_z_um"] - 2 * self.model["simulation"]["pml_thickness_um"],
        )

    def test_profile_does_not_cross_the_bus(self) -> None:
        base = self.geometry["bus_center_y_um"] + self.geometry["core_width_um"] + self.geometry["bus_ring_edge_gap_um"]
        for x_um in [i * 0.25 for i in range(0, 80)]:
            self.assertGreaterEqual(centerline_offset_um(x_um, self.geometry), base)
        self.assertTrue(math.isfinite(centerline_offset_um(0.0, self.geometry)))


@unittest.skipUnless(REPORT.is_file(), "3-D Meep FDTD report is generated by the dedicated CI job.")
class SiN300Finite3DCurvedCouplerReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_run_is_explicitly_three_dimensional_and_not_qualified(self) -> None:
        self.assertEqual(self.report["solver"]["dimensions"], 3)
        self.assertIn("FINITE_3D", self.report["status"])
        self.assertFalse(self.report["fabrication_ready"])
        self.assertEqual(self.report["qualification"]["status"], "NOT_QUALIFIED_SINGLE_MESH_PROTOTYPE")

    def test_complex_modal_scattering_coefficients_are_reported(self) -> None:
        scattering = self.report["ports"]["s_parameters"]
        for name in ["S11_bus_reflection", "S21_bus_through", "S21_curved_guide_cross"]:
            value = scattering[name]
            self.assertTrue(math.isfinite(value["real"]))
            self.assertTrue(math.isfinite(value["imag"]))
        self.assertFalse(self.report["ports"]["complex_s_parameters_complete"])

    def test_modal_power_and_reference_run_are_finite(self) -> None:
        power = self.report["power_fractions"]
        for name in ["bus_reflection", "bus_through", "curved_guide_cross", "straight_reference_bus_through"]:
            self.assertTrue(math.isfinite(power[name]))
        self.assertGreater(power["straight_reference_bus_through"], 0.1)
        self.assertGreater(power["straight_reference_flux_transmission"], 0.1)
        self.assertLess(power["straight_reference_bus_through"], 2.0)

    def test_reference_normalization_records_geometry_and_cross_check(self) -> None:
        normalization = self.report["ports"]["reference_normalization"]
        self.assertGreaterEqual(normalization["source_to_input_monitor_distance_um"], 3.5)
        self.assertTrue(normalization["mpb_mode_cross_section_excludes_silicon_substrate"])
        self.assertTrue(normalization["full_fdtd_geometry_includes_silicon_substrate"])
        self.assertGreater(normalization["modal_cross_section_z_min_um"], -3.0)
        self.assertAlmostEqual(normalization["input_to_output_monitor_distance_um"], 37.0, places=8)
        self.assertAlmostEqual(
            normalization["fundamental_mode_power_transmission"],
            self.report["power_fractions"]["straight_reference_bus_through"],
        )
        self.assertTrue(math.isfinite(normalization["fundamental_mode_capture_fraction_of_flux"]))

    def test_mesh_convergence_is_not_claimed(self) -> None:
        self.assertEqual(self.report["solver"]["mesh_convergence_status"], "NOT_RUN_SINGLE_RESOLUTION")
        self.assertGreaterEqual(
            self.report["solver"]["resolution_pixels_per_um"],
            8,
        )


if __name__ == "__main__":
    unittest.main()
