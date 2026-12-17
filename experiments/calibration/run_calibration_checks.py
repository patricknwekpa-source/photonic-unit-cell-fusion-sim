#!/usr/bin/env python3
"""Run deterministic calibration-pipeline tests without writing into the repo.

All generated test inputs are SYNTHETIC and live in a temporary directory.
"""

from __future__ import annotations

import csv
import math
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"


def write_csv(path: Path, header: list[str], rows: list[list[object]],
              comment: str = "# SYNTHETIC TEST DATA - not measured data\n") -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(comment)
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def run(command: list[str], must_contain: str, label: str) -> str:
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    output = result.stdout + result.stderr
    if result.returncode != 0:
        raise RuntimeError(f"{label} exited {result.returncode}:\n{output}")
    if must_contain not in output:
        raise RuntimeError(f"{label} output did not contain {must_contain!r}:\n{output}")
    return output


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="calibration-checks-") as temporary:
        root = Path(temporary)
        tfln = root / "tfln_synthetic.csv"
        fwm = root / "fwm_synthetic.csv"
        crow_measured = root / "crow_measured_synthetic.csv"
        crow_model = root / "crow_model_synthetic.csv"

        tfln_rows = []
        gamma, alpha = 0.75, 18.0
        for index, (power, length) in enumerate([
            (0.10, 0.003), (0.20, 0.004), (0.30, 0.006),
            (0.40, 0.008), (0.50, 0.010), (0.60, 0.012),
        ], start=1):
            leff = -math.expm1(-alpha * length) / alpha
            phase = gamma * power * leff
            tfln_rows.append([
                f"synthetic-{index}", power, length, phase, 1e-5,
                1550.0, "SYNTHETIC test fixture - not measured",
            ])
        write_csv(tfln, [
            "sample_id", "power_w", "length_m", "phase_rad",
            "phase_unc_rad", "wavelength_nm", "notes",
        ], tfln_rows)

        fwm_rows = [
            [f"synthetic-{i}", group, enhancement, 0.05, "SYNTHETIC fixture",
             "SYNTHETIC test fixture - not measured"]
            for i, (group, enhancement) in enumerate(
                [(2.0, 1.00), (3.0, 1.35), (4.0, 1.85), (5.0, 2.45)], start=1)
        ]
        write_csv(fwm, [
            "dataset_id", "group_index", "normalized_enhancement",
            "enhancement_unc", "source", "notes",
        ], fwm_rows)

        wavelengths = [1549.0 + i * 0.0025 for i in range(801)]
        def transmission(wavelength: float, centers: tuple[float, float],
                         hwhm: float) -> float:
            value = 1.0
            for center in centers:
                value -= 0.42 / (1.0 + ((wavelength - center) / hwhm) ** 2)
            return value

        write_csv(crow_measured, [
            "wavelength_nm", "transmission", "transmission_unc", "notes",
        ], [[x, transmission(x, (1549.60, 1550.40), 0.045), 0.002,
             "SYNTHETIC test fixture - not measured"] for x in wavelengths])
        write_csv(crow_model, [
            "wavelength_nm", "transmission", "notes",
        ], [[x, transmission(x, (1549.62, 1550.42), 0.047),
             "SYNTHETIC model fixture - not measured"] for x in wavelengths])

        scripts = [
            ("fit_tfln_xpm.py", [sys.executable, str(HERE / "fit_tfln_xpm.py"),
                                 "--input", str(tfln), "--output-dir", str(root / "out-tfln")]),
            ("reproduce_slow_light_fwm.py", [sys.executable, str(HERE / "reproduce_slow_light_fwm.py"),
                                              "--input", str(fwm), "--output-dir", str(root / "out-fwm")]),
            ("compare_crow_sax.py", [sys.executable, str(HERE / "compare_crow_sax.py"),
                                     "--measured", str(crow_measured), "--model", str(crow_model),
                                     "--output-dir", str(root / "out-crow")]),
        ]
        for label, command in scripts:
            run(command, "NO_REAL_DATA", label)

        template_model = root / "crow_model_template.csv"
        write_csv(template_model, ["wavelength_nm", "transmission", "notes"],
                  [["", "", "TEMPLATE ONLY - not measured data"]],
                  comment="# TEMPLATE ONLY - not measured data\n")
        template_commands = [
            ("TFLN template", [sys.executable, str(HERE / "fit_tfln_xpm.py"),
                               "--input", str(DATA / "tfln_xpm_template.csv"),
                               "--output-dir", str(root / "template-tfln")]),
            ("FWM template", [sys.executable, str(HERE / "reproduce_slow_light_fwm.py"),
                              "--input", str(DATA / "slow_light_fwm_template.csv"),
                              "--output-dir", str(root / "template-fwm")]),
            ("CROW templates", [sys.executable, str(HERE / "compare_crow_sax.py"),
                                "--measured", str(DATA / "crow_transmission_template.csv"),
                                "--model", str(template_model),
                                "--output-dir", str(root / "template-crow")]),
        ]
        for label, command in template_commands:
            run(command, "NO_REAL_DATA", label)

    print("ALL CALIBRATION CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
