import json
import tempfile
import unittest
from pathlib import Path
import yaml
from tools.build_crow_layer_evidence import build, ROOT

class CrowLayerEvidenceTests(unittest.TestCase):
    def test_nominal_geometry_and_provenance(self):
        report=build()
        self.assertEqual(report["geometry"]["ring_count"],8)
        self.assertAlmostEqual(report["geometry"]["span_um"],1293.1)
        self.assertEqual(report["heater"]["pad_count"],16)
        self.assertAlmostEqual(report["heater"]["min_planar_clearance_um"],1.4)
        self.assertEqual(len(report["source_sha256"]),2)
        self.assertTrue(all(len(v)==64 for v in report["source_sha256"].values()))

    def test_published_report_matches_pinned_sources(self):
        committed=json.loads((ROOT/"docs/demo/crow_layer_evidence.json").read_text())
        self.assertEqual(committed,build())

    def test_layer_and_evidence_semantics(self):
        report=build()
        layers={x["name"]:x for x in report["physical_layers"]}
        self.assertIsNone(layers["Silicon handle"]["thickness_um"])
        self.assertEqual(layers["SiN core"]["thickness_um"],.3)
        self.assertEqual(layers["Buried SiO2"]["thickness_um"],3)
        self.assertEqual(layers["Top SiO2"]["thickness_um"],2)
        self.assertEqual(layers["TiN heater"]["thickness_um"],.22)
        self.assertEqual(layers["Al contact"]["thickness_um"],.22)
        self.assertIn("Intentionally empty",report["mask_roles"]["22/0"])
        self.assertIn("not another film",report["mask_roles"]["204/0"])
        self.assertFalse(any(report["evidence"].values()))

    def mutation(self, key, value):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"config").mkdir()
            a=yaml.safe_load((ROOT/"config/open_pdk_architecture.yaml").read_text())
            p=(ROOT/"config/open_pdk_target.yaml").read_text()
            d=a
            for k in key[:-1]: d=d[k]
            d[key[-1]]=value
            (root/"config/open_pdk_architecture.yaml").write_text(yaml.safe_dump(a))
            (root/"config/open_pdk_target.yaml").write_text(p)
            with self.assertRaises(ValueError): build(root)

    def test_rejects_geometry_drift(self):
        self.mutation(("architecture","optical_geometry","ring_pitch_um"),162)
        self.mutation(("architecture","heater_design","candidate_minimum_planar_edge_clearance_to_waveguide_um"),2)
    def test_rejects_release_and_layer_drift(self):
        self.mutation(("architecture","release","fabrication_ready"),True)
        self.mutation(("architecture","release","ring_coupling_validated"),True)
        self.mutation(("architecture","release","thermal_heaters_validated"),True)
        self.mutation(("architecture","heater_design","filament_layer"),[40,0])
        self.mutation(("architecture","cladding","geometry_status"),"OPEN_WINDOWS")
if __name__=="__main__": unittest.main()
