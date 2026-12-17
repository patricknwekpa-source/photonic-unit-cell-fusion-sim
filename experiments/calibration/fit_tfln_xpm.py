#!/usr/bin/env python3
"""Fit an empirical TFLN XPM phase model to tabular observations.

Model
-----
    phi(P, L) = gamma0 * P * L_eff(alpha0, L)
    L_eff(alpha0, L) = (1 - exp(-alpha0 * L)) / alpha0
    L_eff(0, L) = L

Here P is launched power in watts, L is interaction length in metres,
phi is phase in radians, gamma0 is the model's effective phase coefficient,
and alpha0 is a non-negative power-attenuation coefficient in inverse metres.
The coefficient is empirical under this model convention; it must not be
silently equated with a literature nonlinear-index parameter. In particular,
the calibration-target catalogue's unit label is not changed by this script.
Wavelength is retained in the residual table as metadata; this simple model
does not include wavelength dispersion, so datasets spanning wavelengths
should be analysed separately unless that approximation is justified.

phase_unc_rad is treated as the one-standard-deviation uncertainty in phase.
Power and length are treated as exact inputs. Weighted nonlinear least squares
uses curve_fit with those propagated phase uncertainties and absolute_sigma.
The reported intervals are normal-approximation 95% confidence intervals.
Synthetic/template rows are never treated as real measurements.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import curve_fit

REQUIRED_COLUMNS = (
    "sample_id", "power_w", "length_m", "phase_rad", "phase_unc_rad",
    "wavelength_nm", "notes",
)


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    reader = csv.DictReader(lines)
    missing = [name for name in REQUIRED_COLUMNS
               if name not in (reader.fieldnames or [])]
    if missing:
        raise ValueError("missing required columns: " + ", ".join(missing))
    return [dict(row) for row in reader if row]


def is_nonreal(row: dict[str, str]) -> bool:
    notes = (row.get("notes") or "").upper()
    return "TEMPLATE" in notes or "SYNTHETIC" in notes


def as_number(row: dict[str, str], name: str) -> float:
    value = (row.get(name) or "").strip()
    if not value:
        raise ValueError(f"blank {name}")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"non-finite {name}")
    return result


def effective_length(alpha0: float, length_m: np.ndarray) -> np.ndarray:
    lengths = np.asarray(length_m, dtype=float)
    if abs(float(alpha0)) < 1e-10:
        return lengths
    return -np.expm1(-float(alpha0) * lengths) / float(alpha0)


def phase_model(inputs, gamma0: float, alpha0: float) -> np.ndarray:
    power_w, length_m = inputs
    return gamma0 * np.asarray(power_w) * effective_length(alpha0, length_m)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    try:
        rows = read_rows(args.input)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    real_rows = [row for row in rows if not is_nonreal(row)]
    synthetic_rows = [row for row in rows
                      if "SYNTHETIC" in (row.get("notes") or "").upper()]
    selected = real_rows if real_rows else synthetic_rows

    parsed: list[dict[str, object]] = []
    for row in selected:
        try:
            power = as_number(row, "power_w")
            length = as_number(row, "length_m")
            phase = as_number(row, "phase_rad")
            uncertainty = as_number(row, "phase_unc_rad")
            wavelength = as_number(row, "wavelength_nm")
        except ValueError:
            if is_nonreal(row):
                continue
            raise
        if power < 0 or length <= 0 or uncertainty <= 0 or wavelength <= 0:
            parser.error("power must be non-negative; length, uncertainty, and wavelength must be positive")
        parsed.append({
            "sample_id": row.get("sample_id", ""),
            "power_w": power,
            "length_m": length,
            "phase_rad": phase,
            "phase_unc_rad": uncertainty,
            "wavelength_nm": wavelength,
            "notes": row.get("notes", ""),
        })

    residual_path = args.output_dir / "tfln_xpm_residuals.csv"
    summary_path = args.output_dir / "tfln_xpm_summary.json"
    residual_fields = [
        "sample_id", "wavelength_nm", "phase_measured_rad",
        "phase_predicted_rad", "residual_rad", "phase_unc_rad",
        "normalized_residual", "notes",
    ]

    summary: dict[str, object] = {
        "model": "phi = gamma0 * power_w * L_eff; L_eff=(1-exp(-alpha0*length_m))/alpha0",
        "uncertainty_method": "weighted curve_fit; phase_unc_rad is 1-sigma; absolute_sigma=True",
        "confidence_interval": "normal approximation, 95%",
        "data_classification": "REAL" if real_rows else "SYNTHETIC_OR_TEMPLATE_ONLY",
        "real_data_present": bool(real_rows),
        "fit_performed": False,
        "gamma0": None,
        "alpha0_per_m": None,
        "parameters_95pct_ci": None,
        "n_fit": len(parsed),
    }

    residual_rows: list[dict[str, object]] = []
    if len(parsed) >= 3 and len({float(r["length_m"]) for r in parsed}) >= 2:
        power = np.array([r["power_w"] for r in parsed], dtype=float)
        length = np.array([r["length_m"] for r in parsed], dtype=float)
        phase = np.array([r["phase_rad"] for r in parsed], dtype=float)
        sigma = np.array([r["phase_unc_rad"] for r in parsed], dtype=float)
        slope_guess = float(np.median(np.abs(phase) / np.maximum(power * length, 1e-15)))
        if not math.isfinite(slope_guess) or slope_guess == 0:
            slope_guess = 1.0
        params, covariance = curve_fit(
            phase_model, (power, length), phase,
            p0=(slope_guess, 1.0),
            sigma=sigma, absolute_sigma=True,
            bounds=([-np.inf, 0.0], [np.inf, np.inf]),
            maxfev=50000,
        )
        errors = np.sqrt(np.maximum(np.diag(covariance), 0.0))
        predictions = phase_model((power, length), *params)
        residuals = phase - predictions
        summary.update({
            "fit_performed": True,
            "gamma0": float(params[0]),
            "alpha0_per_m": float(params[1]),
            "parameters_95pct_ci": {
                "gamma0": [float(params[0] - 1.96 * errors[0]),
                           float(params[0] + 1.96 * errors[0])],
                "alpha0_per_m": [float(params[1] - 1.96 * errors[1]),
                                 float(params[1] + 1.96 * errors[1])],
            },
            "weighted_chi_square": float(np.sum((residuals / sigma) ** 2)),
            "degrees_of_freedom": int(len(phase) - 2),
        })
        for row, predicted, residual in zip(parsed, predictions, residuals):
            residual_rows.append({
                "sample_id": row["sample_id"],
                "wavelength_nm": row["wavelength_nm"],
                "phase_measured_rad": row["phase_rad"],
                "phase_predicted_rad": float(predicted),
                "residual_rad": float(residual),
                "phase_unc_rad": row["phase_unc_rad"],
                "normalized_residual": float(residual / row["phase_unc_rad"]),
                "notes": row["notes"],
            })
    else:
        summary["fit_note"] = "At least three numeric rows and two distinct lengths are required."

    with residual_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=residual_fields)
        writer.writeheader()
        writer.writerows(residual_rows)
    summary_path.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n",
                            encoding="utf-8")

    if not real_rows:
        print("NO_REAL_DATA")
    print("TFLN XPM analysis:", "fit performed" if summary["fit_performed"] else "no fit")
    if summary["fit_performed"]:
        print("gamma0 =", summary["gamma0"])
        print("alpha0_per_m =", summary["alpha0_per_m"])
    print("Residuals:", residual_path)
    print("Summary:", summary_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
