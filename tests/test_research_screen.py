import unittest, math
import numpy as np
from tools import research_screen as r


class Screens(unittest.TestCase):
    def test_ideal_and_mixed(self):
        self.assertEqual(r.channel(1, 0, 0, 0, 0, 1)["conditional_average"], 1)
        self.assertEqual(r.channel(0, 0, 0, 0, 0, 1)["conditional_average"], 0.25)

    def test_trace_reference(self):
        phases = np.linspace(-0.4, 0.4, 7)
        for phi in phases:
            trace = np.trace(np.diag([1, 1, 1, np.exp(1j * phi)]))
            self.assertAlmostEqual(
                r.channel(1, 0, phi, 0, 0, 1)["conditional_average"],
                (abs(trace) ** 2 + 4) / 20,
            )

    def test_loss(self):
        a = r.channel(0.98, 0.01, 0, 0, 10, 0.8)
        self.assertAlmostEqual(a["single_photon_detection"], 0.08)
        self.assertAlmostEqual(
            a["conditional_average"], 0.25 + 0.75 * (0.98 * math.exp(-0.02)) ** 2
        )
        self.assertLess(
            r.channel(0.98, 0.01, 0, 0.2, 10, 0.8)["conditional_average"],
            a["conditional_average"],
        )

    def test_bad_inputs(self):
        for v in (1.1, -0.1, np.nan):
            with self.assertRaises(ValueError):
                r.channel(v, 0, 0, 0, 0, 1)

    def test_green_homogeneous(self):
        t = r.config("sin300_material_properties.yaml")["thermal"]
        t["silicon_k_w_mk_nominal"] = t["oxide_k_w_mk_nominal"]
        x, y = r.kernel(t)
        np.testing.assert_allclose(y, 1e6 / (2 * np.pi * 1.4 * np.hypot(x, 2.15)))

    def test_guides(self):
        o = r.config("sin300_material_properties.yaml")["optical"]
        self.assertGreater(r.splitting(o, 1.2, 0.3, 0.4), r.splitting(o, 1.2, 0.3, 0.6))

    def test_replay(self):
        s = r.config("research_screen.json")
        s["samples"] = 5
        o = r.config("sin300_material_properties.yaml")["optical"]
        self.assertEqual(r.optimize(o, s), r.optimize(o, s))

    def test_evidence(self):
        if not (r.ROOT / "results/research_screen.json").is_file():
            self.skipTest("Integration test runs after the field campaign")
        a = r.read(r.ROOT / "results/research_screen.json")
        self.assertFalse(
            a["fabrication_ready"]
            or a["numerically_qualified"]
            or a["quantum"]["verified"]
        )
        self.assertIsNone(a["experimental_data"])
        for d in a["designs"].values():
            mat = np.array(d["thermal"]["K_per_W"])
            self.assertEqual(mat.shape, (8, 8))
            self.assertTrue(np.all(mat > 0))
            self.assertTrue(np.all(mat.argmax(0) == np.arange(8)))
            for m in d["metal"].values():
                self.assertIsNone(m["absolute_loss_dB_cm"])
        for pair in a["shared_dielectric_patch"].values():
            self.assertEqual([x["px_um"] for x in pair], [10, 20])
            for x in pair:
                self.assertTrue(0 < x["cross_window_E2_fraction"] < 1)
