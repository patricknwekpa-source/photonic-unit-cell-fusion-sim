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

    def test_historical_ligentec_gate_is_separated_from_active_sin300_route(self) -> None:
        config = complete_evidence_config()
        config["target"]["selection_status"] = (
            "SUPERSEDED_HISTORICAL_CANDIDATE_OPEN_PDK_WORKSTREAM_ACTIVE"
        )
        active_target = {
            "process": {
                "foundry": "CORNERSTONE",
                "platform": "SiN300",
                "pdk_commit": "8ee990c9cfe779afababc51a16a87ba64b7daee1",
                "schedule": {"mpw_call": "SiN 300nm MPW #14"},
                "access": {"pdk_open_access": True},
            },
            "stack": {
                "tfln": {"supported_by_this_standard_process": False},
                "rf_electrodes": {"supported_by_this_standard_process": False},
            },
            "optical_reference": {
                "nominal_waveguide_width_um": 1.2,
                "recommended_bend_radius_um": 80.0,
            },
            "qualification": {"release_ready": False},
        }
        report = readiness.evaluate_readiness(config, {"status": "PASS"}, active_target)

        self.assertEqual(report["evaluated_route_scope"], "HISTORICAL_SUPERSEDED_ROUTE_ONLY")
        self.assertEqual(report["evaluated_route_selection_status"], config["target"]["selection_status"])
        self.assertEqual(report["foundry"], "LIGENTEC")
        self.assertEqual(report["status"], "BLOCKED")
        self.assertFalse(report["fabrication_ready"])
        self.assertTrue(any("profile is superseded" in item for item in report["blockers"]))
        self.assertEqual(report["active_process_route"]["foundry"], "CORNERSTONE")
        self.assertEqual(report["active_process_route"]["platform"], "SiN300")
        self.assertEqual(report["active_process_route"]["offering"], "SiN 300nm MPW #14")
        self.assertFalse(report["active_process_route"]["tfln_supported_by_standard_process"])
        self.assertFalse(report["active_process_route"]["rf_electrodes_supported_by_standard_process"])
        self.assertFalse(report["active_process_route"]["release_ready_in_config"])
        self.assertIn("does not qualify the active CORNERSTONE SiN300 process", report["active_route_scope_note"])

    def test_strict_cli_exits_nonzero_when_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "fabrication_target.yaml"
            active_path = root / "open_pdk_target.yaml"
            audit_path = root / "gds_audit.json"
            output_path = root / "fabrication_readiness.json"
            config = complete_evidence_config()
            config["pdk_access"]["status"] = "NOT_ACQUIRED"
            config["target"]["selection_status"] = (
                "SUPERSEDED_HISTORICAL_CANDIDATE_OPEN_PDK_WORKSTREAM_ACTIVE"
            )
            active_target = {
                "process": {
                    "foundry": "CORNERSTONE",
                    "platform": "SiN300",
                    "pdk_commit": "8ee990c9cfe779afababc51a16a87ba64b7daee1",
                    "schedule": {"mpw_call": "SiN 300nm MPW #14"},
                    "access": {"pdk_open_access": True},
                },
                "stack": {
                    "tfln": {"supported_by_this_standard_process": False},
                    "rf_electrodes": {"supported_by_this_standard_process": False},
                },
                "optical_reference": {
                    "nominal_waveguide_width_um": 1.2,
                    "recommended_bend_radius_um": 80.0,
                },
                "qualification": {"release_ready": False},
            }
            config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
            active_path.write_text(yaml.safe_dump(active_target), encoding="utf-8")
            audit_path.write_text(json.dumps({"status": "PASS"}), encoding="utf-8")

            with (
                patch.object(readiness, "CONFIG", config_path),
                patch.object(readiness, "ACTIVE_TARGET_CONFIG", active_path),
                patch.object(readiness, "GEOMETRY_AUDIT", audit_path),
                patch.object(readiness, "OUTPUT", output_path),
            ):
                self.assertEqual(readiness.main([]), 0)
                self.assertEqual(readiness.main(["--require-ready"]), 2)

            written = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(written["status"], "BLOCKED")
            self.assertEqual(written["evaluated_route_scope"], "HISTORICAL_SUPERSEDED_ROUTE_ONLY")
            self.assertEqual(written["active_process_route"]["foundry"], "CORNERSTONE")


if __name__ == "__main__":
    unittest.main()
