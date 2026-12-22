"""Unit tests for the fabrication-readiness release gate."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import fabrication_readiness as readiness  # noqa: E402


def complete_evidence_config() -> dict:
    return {
        "target": {
            "foundry": "LIGENTEC",
            "offering": "MPW-LN",
            "silicon_nitride_platform": "AN800",
            "target_wavelength_nm": 1550.0,
            "next_listed_mpw_ln_run": {"run_id": "LGT-MPW-LN-10"},
        },
        "pdk_access": {
            "status": "ACQUIRED",
            **{key: "verified-evidence-reference" for key in readiness.REQUIRED_PDK_EVIDENCE},
        },
        "qualification": {
            "layout_mapped_to_pdk": True,
            "pdk_approved_tfln_and_rf_components_used": True,
            "final_five_gds_regenerated": True,
            "final_gds_checksums_recorded": True,
            "foundry_drc": "PASS",
            "lvs_or_connectivity": "PASS",
            "foundry_review": "APPROVED",
        },
    }


class FabricationReadinessTests(unittest.TestCase):
    def test_internal_geometry_pass_does_not_imply_fabrication_ready(self) -> None:
        config = complete_evidence_config()
        config["pdk_access"]["status"] = "NOT_ACQUIRED"
        report = readiness.evaluate_readiness(config, {"status": "PASS"})
        self.assertEqual(report["internal_geometry_audit"], "PASS")
        self.assertEqual(report["status"], "BLOCKED")
        self.assertFalse(report["fabrication_ready"])
        self.assertTrue(any("PDK has not been acquired" in item for item in report["blockers"]))

    def test_missing_final_geometry_and_foundry_signoff_blocks_release(self) -> None:
        config = complete_evidence_config()
        config["qualification"]["layout_mapped_to_pdk"] = False
        config["qualification"]["foundry_drc"] = "NOT_RUN"
        report = readiness.evaluate_readiness(config, {"status": "PASS"})
        self.assertEqual(report["status"], "BLOCKED")
        self.assertTrue(any("mapped to the licensed PDK" in item for item in report["blockers"]))
        self.assertTrue(any("Foundry DRC" in item for item in report["blockers"]))

    def test_fully_documented_qualification_can_pass(self) -> None:
        report = readiness.evaluate_readiness(complete_evidence_config(), {"status": "PASS"})
        self.assertEqual(report["status"], "FABRICATION_READY")
        self.assertTrue(report["fabrication_ready"])
        self.assertEqual(report["internal_geometry_audit"], "PASS")

    def test_strict_cli_exits_nonzero_when_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "fabrication_target.yaml"
            audit_path = root / "gds_audit.json"
            output_path = root / "fabrication_readiness.json"
            config = complete_evidence_config()
            config["pdk_access"]["status"] = "NOT_ACQUIRED"
            config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
            audit_path.write_text(json.dumps({"status": "PASS"}), encoding="utf-8")

            with (
                patch.object(readiness, "CONFIG", config_path),
                patch.object(readiness, "GEOMETRY_AUDIT", audit_path),
                patch.object(readiness, "OUTPUT", output_path),
            ):
                self.assertEqual(readiness.main([]), 0)
                self.assertEqual(readiness.main(["--require-ready"]), 2)

            written = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(written["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
