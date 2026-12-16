"""Mode-profile preflight; deliberately does not fabricate a mode solution."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config.project_status import load_baseline, print_status, status_report


def main() -> dict[str, Any]:
    baseline = load_baseline(PROJECT_ROOT)
    mode_inputs = baseline["mode_profile"]
    missing_geometry = [
        name
        for name in ("cross_section_file", "gds_file")
        if not mode_inputs[name]
    ]
    missing_materials = [
        name
        for name in ("core_material", "cladding_material", "substrate_material")
        if not mode_inputs[name]
    ]
    summary = {
        "model": {
            "description": (
                "Mode-profile starter preflight only. No eigenmode solver is "
                "invoked and no effective index or confinement is estimated."
            ),
            "inputs": mode_inputs,
        },
        "metrics": {
            "effective_index": None,
            "mode_confinement": None,
            "propagation_loss_db_per_m": None,
        },
        "status": status_report(
            ["Baseline YAML parsed and mode-profile input fields were inspected."],
            [
                "No mode simulation was run; geometry inputs are missing: "
                f"{', '.join(missing_geometry) or 'none'}.",
                "No mode-profile target or solver-backed metric is configured.",
            ],
            [
                "Core, cladding, and substrate material definitions are missing: "
                f"{', '.join(missing_materials) or 'none'}.",
                "Provide a dimensioned cross-section or GDS, dispersive material data, "
                "and a named/validated mode solver before reporting effective index, "
                "confinement, or loss.",
            ],
        ),
    }
    results_dir = PROJECT_ROOT / "results" / "01_mode_profile"
    results_dir.mkdir(parents=True, exist_ok=True)
    summary_path = results_dir / "mode_profile_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print_status(summary["status"])
    print(f"Summary: {summary_path}")
    return summary


if __name__ == "__main__":
    main()
