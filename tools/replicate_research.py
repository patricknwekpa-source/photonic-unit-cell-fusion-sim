"""Independent checks of generated evidence. No imports from the screening code."""

import json, math, hashlib, sys
from pathlib import Path
import numpy as np, yaml

base = Path(__file__).resolve().parents[1]


def check(ok, why):
    if not ok:
        raise ValueError(why)


def main():
    d = json.loads((base / "results/research_screen.json").read_text())
    p = yaml.safe_load((base / "config/quantum_gate_fidelity.yaml").read_text())[
        "scenario"
    ]
    # Independently integrate the phase-error trace with Gauss-Hermite quadrature.
    x, w = np.polynomial.hermite.hermgauss(48)
    for row in d["quantum"]["phase_sweep"]:
        phase = p["phase_error_mean_rad"] + np.sqrt(2) * row["rms_rad"] * x
        f = np.dot(w, (abs(3 + np.exp(1j * phase)) ** 2 + 4) / 20) / np.sqrt(np.pi)
        for _ in range(2):
            f = 0.25 + (f - 0.25) * p["two_photon_visibility"] * math.exp(
                -2 * p["extra_pair_mean_per_source"]
            )
        check(abs(f - row["conditional_average"]) < 1e-11, "CZ trace mismatch")
    for key, design in d["designs"].items():
        therm = design["thermal"]
        m = np.asarray(therm["K_per_W"])
        check(
            m.shape == (8, 8) and np.all(m > 0) and np.all(np.isfinite(m)),
            "Response matrix",
        )
        check(np.isclose(np.trace(m) / 8, therm["mean_self_K_per_W"]), "Diagonal")
        check(
            np.isclose(
                max(m[i, j] / m[j, j] for i in range(8) for j in range(8) if i != j),
                therm["max_neighbor_over_self"],
            ),
            "Off-diagonal",
        )
        check(
            all(v["absolute_loss_dB_cm"] is None for v in design["metal"].values()),
            "Missing metal data",
        )
    gates = {}
    for name, prefix in [("R0", "sin300"), ("R1", "sin300_r1")]:
        path = base / f"results/{prefix}_cornerstone_pre_drc_summary.json"
        gates[name + "_public_screen"] = "NO_REPORT"
        if path.is_file():
            report = json.loads(path.read_text())
            check(
                report["status"] == "PUBLIC_PDK_PRE_DRC_ZERO_MARKERS"
                and report["marker_item_count"] == 0
                and report["scope"] == "full",
                "Public DRC",
            )
            gates[name + "_public_screen"] = "ZERO_MARKERS_IN_SUPPLIED_REPORT"
    for item in [
        "3D_mesh_PML_domain",
        "metal_complex_indices",
        "package_thermal_boundary",
        "contact_and_probe_review",
        "wafer_metrology",
        "foundry_full_DRC_and_connectivity",
        "foundry_release_authorization",
        "independent_experiment",
    ]:
        gates[item] = "EVIDENCE_REQUIRED"
    check(
        d["experimental_data"] is None
        and d["fabrication_ready"] is False
        and not d["numerically_qualified"],
        "Evidence promotion",
    )
    if "--ci" in sys.argv:
        check("NO_REPORT" not in gates.values(), "Missing DRC report")
    (base / "results/research_readiness.json").write_text(
        json.dumps(
            dict(
                fabrication_ready=False,
                gates=gates,
                checks="Phase quadrature and matrix summaries passed",
                report_sha256=hashlib.sha256(
                    (base / "results/research_screen.json").read_bytes()
                ).hexdigest(),
            ),
            indent=2,
        )
        + "\n"
    )
    print("Independent checks passed. Release blocked.")


if __name__ == "__main__":
    main()
