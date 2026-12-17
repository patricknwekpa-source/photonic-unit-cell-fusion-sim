#!/usr/bin/env python3
"""Analyze tabletop fusion CSV data.

SYNTHETIC DEMO DATA is supported for pipeline demonstration only.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import curve_fit


PREDICTION = {
    "eta": 0.6018,
    "visibility": 0.98,
    "p_fusion": 0.1775,
    "p_cz": 0.0315,
    "fidelity_cz": 0.9418,
}


def read_rows(csv_path: Path) -> list[dict[str, str]]:
    rows = []
    with csv_path.open("r", encoding="utf-8") as handle:
        data_lines = [line for line in handle if not line.startswith("#")]
    reader = csv.DictReader(data_lines)
    for row in reader:
        if row and row.get("run_id"):
            rows.append(row)
    return rows


def float_value(row: dict[str, str], key: str) -> float:
    value = (row.get(key) or "").strip()
    return float(value) if value else float("nan")


def hom_model(delay, baseline, visibility, tau):
    # Three-parameter fit: baseline, visibility, and Gaussian width.
    return baseline * (1.0 - visibility * np.exp(-(np.asarray(delay) / tau) ** 2))


def analyze(csv_path: Path, mu: float) -> dict:
    rows = read_rows(csv_path)
    hom = [row for row in rows if row["kind"] == "hom_scan"]
    throughput = [row for row in rows if row["kind"] == "throughput"]
    fusion = [row for row in rows if row["kind"] == "fusion_trial"]

    if hom:
        delays = np.array([float_value(row, "delay_ps") for row in hom], dtype=float)
        counts = np.array([float_value(row, "counts_coinc") for row in hom], dtype=float)
        p0 = [1500.0, 0.96, 10.0]
        popt, pcov = curve_fit(
            hom_model,
            delays,
            counts,
            p0=p0,
            bounds=([0.0, 0.0, 1e-6],
                    [np.inf, 1.0, np.inf]),
            maxfev=10000,
        )
        uncertainty = np.sqrt(np.diag(pcov))
        v, tau = float(popt[1]), float(popt[2])
        v_unc, tau_unc = float(uncertainty[1]), float(uncertainty[2])
    else:
        v = tau = v_unc = tau_unc = float("nan")

    chip = [float_value(row, "eta_chip") for row in throughput
            if not math.isnan(float_value(row, "eta_chip"))]
    detector = [float_value(row, "eta_det") for row in throughput
                if not math.isnan(float_value(row, "eta_det"))]
    eta_chip = float(np.mean(chip)) if chip else float("nan")
    eta_det = float(np.mean(detector)) if detector else float("nan")
    eta = eta_chip * eta_det

    predicted_p_fusion = 0.5 * eta * eta * math.exp(-2.0 * mu)
    predicted_fidelity = (0.25 + 0.75 * v * math.exp(-2.0 * mu)) ** 2
    p_cz = predicted_p_fusion ** 2

    observed = []
    for row in fusion:
        counts_a = float_value(row, "counts_a")
        counts_coinc = float_value(row, "counts_coinc")
        if counts_a > 0:
            observed.append(counts_coinc / counts_a)
    observed_p_fusion = float(np.mean(observed)) if observed else None

    expected_eta = PREDICTION["eta"]
    checks = {
        "visibility": abs(v - PREDICTION["visibility"]) <= 0.10,
        "eta": abs(eta - expected_eta) / expected_eta <= 0.20,
        "p_fusion": (observed_p_fusion is None
                     or abs(observed_p_fusion - predicted_p_fusion)
                     <= 0.30 * predicted_p_fusion),
    }

    report = {
        "dataset": "SYNTHETIC DEMO DATA" if "SYNTHETIC DEMO DATA" in
                   " ".join(row.get("notes", "") for row in rows) else "USER DATA",
        "inputs": {"csv": str(csv_path), "mu": mu},
        "fitted_hom": {
            "V": v,
            "V_uncertainty": v_unc,
            "tau_ps": tau,
            "tau_uncertainty_ps": tau_unc,
        },
        "efficiency": {
            "eta_chip": eta_chip,
            "eta_det": eta_det,
            "eta": eta,
        },
        "predicted": {
            "p_fusion": predicted_p_fusion,
            "p_CZ": p_cz,
            "F_CZ_proxy": predicted_fidelity,
        },
        "observed": {
            "fusion_trial_herald_rate": observed_p_fusion,
            "fusion_trial_count": len(observed),
        },
        "prediction_comparison": PREDICTION,
        "pass_fail": checks,
        "overall": "PASS" if all(checks.values()) else "FAIL",
        "disclaimer": "Demo data is synthetic; replace with measured raw counts before citing.",
    }
    return report


def print_report(report: dict) -> None:
    hom = report["fitted_hom"]
    efficiency = report["efficiency"]
    predicted = report["predicted"]
    observed = report["observed"]
    print("Tabletop fusion analysis")
    print(f"{'metric':<24}{'value':>12}{'uncertainty':>14}")
    print(f"{'V':<24}{hom['V']:>12.6f}{hom['V_uncertainty']:>14.6f}")
    print(f"{'tau_ps':<24}{hom['tau_ps']:>12.6f}{hom['tau_uncertainty_ps']:>14.6f}")
    print(f"{'eta':<24}{efficiency['eta']:>12.6f}{'':>14}")
    print(f"{'predicted p_fusion':<24}{predicted['p_fusion']:>12.6f}{'':>14}")
    print(f"{'predicted F_CZ proxy':<24}{predicted['F_CZ_proxy']:>12.6f}{'':>14}")
    print(f"{'observed herald rate':<24}{observed['fusion_trial_herald_rate'] or float('nan'):>12.6f}{'':>14}")
    print("PASS/FAIL:", report["pass_fail"], "overall:", report["overall"])
    print(report["disclaimer"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv")
    parser.add_argument("--mu", type=float, default=0.01)
    parser.add_argument("--out", default=str(
        Path(__file__).resolve().parent / "analysis_output.json"))
    args = parser.parse_args()
    report = analyze(Path(args.csv), args.mu)
    print_report(report)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n",
                              encoding="utf-8")
    return 0 if report["overall"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
