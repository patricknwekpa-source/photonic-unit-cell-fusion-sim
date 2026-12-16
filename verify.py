"""Run deterministic regression checks for the four Stage 04 gate scripts.

Run from any working directory with: python verify.py
Exit code 0 means all configured checks passed; nonzero means a check failed.
Mode-profile, FDTD, and SAX/JAX circuit stages are out of scope.
"""

from __future__ import annotations

import csv
import math
import re
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent
BASELINE_PATH = ROOT / "config" / "baseline_params.yaml"
CSV_PATH = ROOT / "results" / "type1_fusion_sweep.csv"
REQUIRED_PATHS = (
    BASELINE_PATH,
    ROOT / "config" / "cz_test_params.yaml",
    ROOT / "04_quantum_gate" / "step2_phase.py",
    ROOT / "04_quantum_gate" / "step3_cz_qutip.py",
    ROOT / "04_quantum_gate" / "fusion_comparison.py",
    ROOT / "04_quantum_gate" / "step4_type1_fusion_sim.py",
)


def run_script(relative_path: str) -> str:
    script_path = ROOT / relative_path
    print(f"\nRunning {relative_path}")
    completed = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.stdout:
        print(completed.stdout, end="")
    if completed.stderr:
        print(completed.stderr, file=sys.stderr, end="")
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)
    return completed.stdout


def check_values(
    label: str,
    output: str,
    pattern: str,
    expected: tuple[float, ...],
    relative_tolerance: float,
) -> int:
    match = re.search(pattern, output)
    if match is None:
        print(f"FAIL  {label}: expected output pattern was not found.")
        return 0

    values = tuple(float(group) for group in match.groups())
    if len(values) != len(expected):
        print(f"FAIL  {label}: expected {len(expected)} values, found {len(values)}.")
        return 0

    passed = 0
    for actual, target in zip(values, expected):
        relative_error = abs(actual - target) / max(abs(target), 1e-30)
        status = "PASS" if relative_error <= relative_tolerance else "FAIL"
        print(
            f"{status}  {label}: got {actual:.6g}, expected {target:.6g}, "
            f"relative error={relative_error:.2%}"
        )
        passed += int(relative_error <= relative_tolerance)
    return passed


def verify_baseline() -> int:
    missing = [path for path in REQUIRED_PATHS if not path.is_file()]
    if missing:
        for path in missing:
            print(f"FAIL  required file missing: {path.relative_to(ROOT)}")
        return 0

    with BASELINE_PATH.open("r", encoding="utf-8") as baseline_file:
        baseline = yaml.safe_load(baseline_file)
    if not isinstance(baseline, dict):
        print("FAIL  config/baseline_params.yaml is not a YAML mapping.")
        return 0

    wavelength = float(baseline["project"]["reference_wavelength_m"])
    if not math.isclose(wavelength, 1.55e-6, rel_tol=1e-9):
        print(f"FAIL  baseline wavelength is {wavelength:g} m, expected 1.55e-6 m.")
        return 0
    print("PASS  repository paths exist and baseline YAML parses at 1550 nm.")
    return 1


def verify_fusion_csv() -> int:
    if not CSV_PATH.is_file():
        print(f"FAIL  output missing: {CSV_PATH.relative_to(ROOT)}")
        return 0

    with CSV_PATH.open("r", newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        required_columns = {
            "eta",
            "visibility",
            "spdc_mu_extra_pairs_per_source",
            "p_fusion",
            "p_CZ",
            "F_CZ",
        }
        if reader.fieldnames is None or not required_columns.issubset(reader.fieldnames):
            print("FAIL  fusion sweep CSV is missing required output columns.")
            return 0
        rows = list(reader)

    if not rows:
        print("FAIL  fusion sweep CSV contains no data rows.")
        return 0

    for row_number, row in enumerate(rows, start=2):
        eta = float(row["eta"])
        p_fusion = float(row["p_fusion"])
        p_cz = float(row["p_CZ"])
        fidelity = float(row["F_CZ"])
        if not all(math.isfinite(value) for value in (eta, p_fusion, p_cz, fidelity)):
            print(f"FAIL  non-finite fusion output at CSV row {row_number}.")
            return 0
        if not (
            0.0 <= eta <= 1.0
            and 0.0 <= p_fusion <= 1.0
            and 0.0 <= p_cz <= 1.0
            and 0.0 <= fidelity <= 1.0
        ):
            print(f"FAIL  probability/fidelity outside [0, 1] at row {row_number}.")
            return 0
        if not math.isclose(p_cz, p_fusion**2, rel_tol=1e-10, abs_tol=1e-14):
            print(f"FAIL  p_CZ != p_fusion^2 at CSV row {row_number}.")
            return 0

    print(
        f"PASS  {CSV_PATH.relative_to(ROOT)} has {len(rows)} finite rows; "
        "probabilities are bounded and p_CZ = p_fusion^2."
    )
    return 1


def main() -> int:
    checks_passed = verify_baseline()
    if not checks_passed:
        return 1

    outputs = {
        "step2": run_script("04_quantum_gate/step2_phase.py"),
        "step3": run_script("04_quantum_gate/step3_cz_qutip.py"),
        "fusion_comparison": run_script("04_quantum_gate/fusion_comparison.py"),
        "step4": run_script("04_quantum_gate/step4_type1_fusion_sim.py"),
    }

    checks_passed += check_values(
        "Step 2 cavity phase",
        outputs["step2"],
        r"cavity Q=1e\+06: dphi = ([0-9.e+-]+) rad",
        (5.28e-8,),
        0.02,
    )
    checks_passed += check_values(
        "Step 2 configured-threshold shortfall",
        outputs["step2"],
        r"shortfall = ([0-9.e+]+)x",
        (1.9e5,),
        0.02,
    )
    checks_passed += check_values(
        "Step 2 Gaussian split-step phase",
        outputs["step2"],
        r"split-step gaussian XPM phase = ([0-9.e+-]+) rad",
        (1.44e-10,),
        0.05,
    )
    checks_passed += check_values(
        "Step 3 heralded CZ fidelity",
        outputs["step3"],
        r"heralded CZ fidelity\s+= ([0-9.]+)",
        (0.5,),
        0.001,
    )
    checks_passed += check_values(
        "Step 3 1% readout phase",
        outputs["step3"],
        r"theta for 1e-02 readout error: ([0-9.]+) rad",
        (0.1499,),
        0.02,
    )
    checks_passed += check_values(
        "Fusion comparison efficiency",
        outputs["fusion_comparison"],
        r"eta_tot=([0-9.]+), eta_crossover=([0-9.]+)",
        (0.602, 0.816),
        0.02,
    )
    checks_passed += check_values(
        "Step 4 combined per-photon efficiency",
        outputs["step4"],
        r"Baseline eta: ([0-9.]+)",
        (0.6018,),
        0.002,
    )
    checks_passed += check_values(
        "Step 4 p_fusion, p_CZ, and fidelity proxy",
        outputs["step4"],
        r"p_fusion=([0-9.]+), p_CZ=([0-9.]+), F_CZ proxy=([0-9.]+)",
        (0.177469, 0.031495, 0.941765),
        0.002,
    )
    checks_passed += verify_fusion_csv()

    required_outputs = (
        ROOT / "assets" / "fusion_vs_loss.png",
        ROOT / "assets" / "type1_fusion_fidelity_vs_loss.png",
        ROOT / "results" / "04_quantum_gate" / "step2.npy",
        ROOT / "results" / "04_quantum_gate" / "comparison_table.csv",
    )
    missing_outputs = [path for path in required_outputs if not path.is_file()]
    if missing_outputs:
        for path in missing_outputs:
            print(f"FAIL  expected output missing: {path.relative_to(ROOT)}")
    else:
        print("PASS  generated plot and upstream stage artifacts exist.")
        checks_passed += 1

    expected_checks = 14
    if checks_passed != expected_checks:
        print(f"RESULT: {checks_passed}/{expected_checks} CHECKS PASSED")
        return 1

    print(f"RESULT: ALL {expected_checks} CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
