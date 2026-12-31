import copy
import json
import tempfile
import unittest
from pathlib import Path
from shapely.geometry import Point, box, GeometryCollection
from shapely.ops import unary_union
import yaml
from tools.build_sin300_r1_external_contact import (
    build_masks,
    verify_metal,
    ROOT,
    checked_blob,
)


class R1MaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = yaml.safe_load(
            (ROOT / "config/sin300_r1_external_contact.yaml").read_text()
        )["architecture"]
        cls.centers = [(161.7 * i, 0) for i in range(8)]
        cls.optical = unary_union(
            [
                Point(x, y)
                .buffer(80.6, quad_segs=256)
                .difference(Point(x, y).buffer(79.4, quad_segs=256))
                for x, y in cls.centers
            ]
            + [
                box(-250, 81.1, 40, 82.3),
                box(7 * 161.7 - 40, -82.3, 7 * 161.7 + 250, -81.1),
            ]
        )
        cls.boundary = box(-600, -600, 1800, 600)

    def test_contact_route_contract(self):
        sets = build_masks(self.centers, self.cfg)
        report = verify_metal(
            sets, self.optical, GeometryCollection(), self.cfg, self.boundary
        )
        self.assertEqual(report["contact_count"], 16)
        self.assertEqual(report["heater_count"], 8)
        self.assertEqual(report["metal_optical_projected_overlaps"], 0)
        self.assertGreater(report["tin_min_spacing_um"], 10)
        self.assertGreater(report["al_min_spacing_um"], 10)
        self.assertGreater(report["min_own_contact_overlap_area_over_width_um"], 4.99)
        for s in sets:
            self.assertAlmostEqual(
                s["centerline_length_um"], 83 * 3.141592653589793 / 2 + 24, places=2
            )
            self.assertEqual(s["ports"][0]["pad_um"], [80, 80])

    def test_wrong_orientation_rejected(self):
        c = copy.deepcopy(self.cfg)
        c["heater"]["orientations"][0] = "top"
        with self.assertRaises(ValueError):
            build_masks(self.centers, c)

    def test_optical_clearance_regression_rejected(self):
        c = copy.deepcopy(self.cfg)
        c["heater"]["centerline_radius_um"] = 80
        s = build_masks(self.centers, c)
        with self.assertRaises(ValueError):
            verify_metal(s, self.optical, GeometryCollection(), c, self.boundary)

    def test_short_contact_overlap_rejected(self):
        c = copy.deepcopy(self.cfg)
        c["external_contacts"]["overlap_length_um"] = 0.5
        with self.assertRaises(ValueError):
            build_masks(self.centers, c)

    def test_large_landing_collision_rejected(self):
        c = copy.deepcopy(self.cfg)
        c["external_contacts"]["pad_width_um"] = 120
        s = build_masks(self.centers, c)
        with self.assertRaises(ValueError):
            verify_metal(s, self.optical, GeometryCollection(), c, self.boundary)

    def test_cladding_and_floorplan_rejected(self):
        s = build_masks(self.centers, self.cfg)
        with self.assertRaises(ValueError):
            verify_metal(s, self.optical, box(0, 0, 20, 20), self.cfg, self.boundary)
        with self.assertRaises(ValueError):
            verify_metal(
                s, self.optical, GeometryCollection(), self.cfg, box(-5, -5, 5, 5)
            )

    def test_source_pin_rejects_changed_bytes(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "pdk.yaml"
            p.write_text("changed")
            with self.assertRaises(ValueError):
                checked_blob(p, "0" * 40)

    def test_release_not_promoted(self):
        r = self.cfg["release"]
        self.assertEqual(r["gate_fidelity_target"], 0.99)
        for k in [
            "architecture_promoted_to_active",
            "r0_optical_calibration_reusable_as_r1",
            "r0_thermal_calibration_reusable_as_r1",
            "thermal_validated",
            "coupling_validated",
            "metal_absorption_validated",
            "package_verified",
            "fabrication_ready",
            "physical_gate_fidelity_verified",
        ]:
            self.assertFalse(r[k])


if __name__ == "__main__":
    unittest.main()
