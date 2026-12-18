#!/usr/bin/env python3
"""Fit measured/modelled transmission resonances and compare their metrics.

The script uses only NumPy, SciPy, and Matplotlib. Both transmission maxima
and minima are considered; the polarity with the greater total prominence is
used for resonance detection. Each detected feature is fitted locally to a
Lorentzian with a linear background. The linewidth is the fitted full width
at half maximum (FWHM).

Declared software comparison tolerances (not literature constants, measured
instrument specifications, or experimental reference values):
  * absolute resonance-position difference <= 0.10 nm;
  * relative FWHM difference <= 10%.

The measured input's notes column controls real/synthetic classification.
Synthetic/template rows can exercise the pipeline but are never labelled as
real calibration data.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import curve_fit
from scipy.signal import find_peaks, peak_widths
from scipy.optimize import linear_sum_assignment

MEASURED_COLUMNS = ("wavelength_nm", "transmission", "transmission_unc", "notes")
MODEL_COLUMNS = ("wavelength_nm", "transmission", "notes")
POSITION_TOLERANCE_NM = 0.10
LINEWIDTH_RELATIVE_TOLERANCE = 0.10


def read_table(path: Path, required: tuple[str, ...]) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    reader = csv.DictReader(lines)
    missing = [name for name in required if name not in (reader.fieldnames or [])]
    if missing:
        raise ValueError("missing required columns: " + ", ".join(missing))
    return [dict(row) for row in reader if row]


def marked_nonreal(row: dict[str, str]) -> bool:
    notes = (row.get("notes") or "").upper()
    return "TEMPLATE" in notes or "SYNTHETIC" in notes


def numeric_rows(rows: list[dict[str, str]], measured: bool) -> list[dict[str, object]]:
    result = []
    for row in rows:
        try:
            wavelength = float(row["wavelength_nm"])
            transmission = float(row["transmission"])
            uncertainty = float(row["transmission_unc"]) if measured else None
        except (TypeError, ValueError):
            if marked_nonreal(row):
                continue
            raise ValueError("data rows require numeric wavelength_nm and transmission"
                             + (" and transmission_unc" if measured else ""))
        values = [wavelength, transmission]
        if measured:
            values.append(float(uncertainty))
        if not all(math.isfinite(v) for v in values):
            raise ValueError("transmission data must be finite")
        if measured and float(uncertainty) <= 0:
            raise ValueError("transmission_unc must be positive")
        result.append({
            "wavelength_nm": wavelength,
            "transmission": transmission,
            "transmission_unc": uncertainty,
            "notes": row.get("notes", ""),
        })
    result.sort(key=lambda item: float(item["wavelength_nm"]))
    return result


def lorentzian(x, baseline, slope, amplitude, center, hwhm):
    return baseline + slope * (x - center) + amplitude / (1.0 + ((x - center) / hwhm) ** 2)


def fit_resonances(rows: list[dict[str, object]], use_uncertainty: bool) -> tuple[list[dict[str, float]], np.ndarray, np.ndarray]:
    if len(rows) < 9:
        raise ValueError("at least nine wavelength samples are required to fit resonances")
    x = np.array([r["wavelength_nm"] for r in rows], dtype=float)
    y = np.array([r["transmission"] for r in rows], dtype=float)
    sigma = (np.array([r["transmission_unc"] for r in rows], dtype=float)
             if use_uncertainty else None)
    spacing = float(np.median(np.diff(x)))
    if spacing <= 0:
        raise ValueError("wavelength_nm values must be strictly increasing")
    prominence = max(float(np.ptp(y)) * 0.01, 1e-10)
    maxima, max_props = find_peaks(y, prominence=prominence)
    minima, min_props = find_peaks(-y, prominence=prominence)
    if float(np.sum(min_props.get("prominences", []))) >= float(np.sum(max_props.get("prominences", []))):
        indices, signal = minima, -y
    else:
        indices, signal = maxima, y
    if len(indices) == 0:
        return [], x, y
    widths = peak_widths(signal, indices, rel_height=0.5)[0] * spacing
    fitted = []
    for number, (index, estimated_width) in enumerate(zip(indices, widths), start=1):
        center_guess = float(x[index])
        half_window = max(3.0 * float(estimated_width), 5.0 * spacing)
        if len(indices) > 1:
            distances = [abs(center_guess - float(x[j])) for j in indices if j != index]
            if distances:
                half_window = min(half_window, 0.40 * min(distances))
        low = max(float(x[0]), center_guess - half_window)
        high = min(float(x[-1]), center_guess + half_window)
        mask = (x >= low) & (x <= high)
        if int(np.sum(mask)) < 7:
            left = max(0, int(index) - 4)
            right = min(len(x), int(index) + 5)
            mask = np.zeros(len(x), dtype=bool)
            mask[left:right] = True
        xx, yy = x[mask], y[mask]
        ss = sigma[mask] if sigma is not None else None
        if len(xx) < 7:
            continue
        baseline0 = float(np.median(np.r_[yy[:2], yy[-2:]]))
        amplitude0 = float(y[index] - baseline0)
        hwhm0 = max(float(estimated_width) / 2.0, spacing)
        amp_span = max(float(np.ptp(yy)) * 5.0, abs(amplitude0) * 5.0, 1e-6)
        lower_amp, upper_amp = ((0.0, amp_span) if amplitude0 >= 0
                                else (-amp_span, 0.0))
        p0 = [baseline0, 0.0, amplitude0, center_guess, hwhm0]
        lower = [-np.inf, -np.inf, lower_amp, low, spacing * 0.25]
        upper = [np.inf, np.inf, upper_amp, high, max(high - low, spacing)]
        try:
            params, covariance = curve_fit(
                lorentzian, xx, yy, p0=p0, sigma=ss,
                absolute_sigma=ss is not None, bounds=(lower, upper),
                maxfev=30000,
            )
        except (RuntimeError, ValueError):
            continue
        center_unc = float(math.sqrt(max(float(covariance[3, 3]), 0.0))) if np.isfinite(covariance[3, 3]) else None
        fitted.append({
            "resonance_index": float(number),
            "center_nm": float(params[3]),
            "center_unc_nm": center_unc,
            "fwhm_nm": float(2.0 * abs(params[4])),
            "amplitude": float(params[2]),
        })
    fitted.sort(key=lambda item: item["center_nm"])
    return fitted, x, y


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measured", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    try:
        measured_raw = read_table(args.measured, MEASURED_COLUMNS)
        model_raw = read_table(args.model, MODEL_COLUMNS)
        measured_all = numeric_rows(measured_raw, True)
        model_all = numeric_rows(model_raw, False)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    measured_real_present = any(not marked_nonreal(row) for row in measured_raw)
    measured_synthetic = any("SYNTHETIC" in (row.get("notes") or "").upper()
                             for row in measured_raw)
    measured_rows = ([row for row in measured_all if not marked_nonreal(row)]
                     if measured_real_present else measured_all)
    model_rows = model_all
    residual_path = args.output_dir / "crow_sax_residuals.csv"
    summary_path = args.output_dir / "crow_sax_summary.json"
    plot_path = args.output_dir / "crow_sax_transmission.png"
    fields = [
        "pair_index", "measured_center_nm", "model_center_nm",
        "position_residual_nm", "measured_fwhm_nm", "model_fwhm_nm",
        "linewidth_residual_nm", "linewidth_relative_error",
        "position_within_tolerance", "linewidth_within_tolerance",
    ]
    residual_rows = []
    summary: dict[str, object] = {
        "data_classification": "REAL" if measured_real_present else "SYNTHETIC_OR_TEMPLATE_ONLY",
        "real_data_present": measured_real_present,
        "software_tolerances": {
            "position_absolute_nm": POSITION_TOLERANCE_NM,
            "linewidth_relative": LINEWIDTH_RELATIVE_TOLERANCE,
        },
        "disclaimer": "Model-to-data comparison only; tolerances are software criteria, not literature or instrument reference values.",
        "measured_resonances": [],
        "model_resonances": [],
        "matched_pairs": 0,
        "unmatched_measured": 0,
        "unmatched_model": 0,
        "comparison_pass": None,
    }

    fig, ax = plt.subplots(figsize=(8.0, 4.8))
    if len(measured_rows) >= 9 and len(model_rows) >= 9:
        try:
            measured_peaks, xm, ym = fit_resonances(measured_rows, True)
            model_peaks, xs, ys = fit_resonances(model_rows, False)
        except ValueError as exc:
            parser.error(str(exc))
        summary["measured_resonances"] = measured_peaks
        summary["model_resonances"] = model_peaks
        ax.plot(xm, ym, label="measured")
        ax.plot(xs, ys, label="model")
        if measured_peaks:
            ax.scatter([p["center_nm"] for p in measured_peaks],
                       [np.interp(p["center_nm"], xm, ym) for p in measured_peaks],
                       marker="x", label="measured fitted centres")
        if model_peaks:
            ax.scatter([p["center_nm"] for p in model_peaks],
                       [np.interp(p["center_nm"], xs, ys) for p in model_peaks],
                       marker="+", label="model fitted centres")

        if measured_peaks and model_peaks:
            cost = np.array([
                [abs(m["center_nm"] - s["center_nm"]) for s in model_peaks]
                for m in measured_peaks
            ], dtype=float)
            mi, si = linear_sum_assignment(cost)
            matched = []
            for i, j in zip(mi, si):
                m, s = measured_peaks[int(i)], model_peaks[int(j)]
                position_delta = float(m["center_nm"] - s["center_nm"])
                linewidth_delta = float(m["fwhm_nm"] - s["fwhm_nm"])
                relative = abs(linewidth_delta) / max(abs(s["fwhm_nm"]), 1e-15)
                pos_ok = abs(position_delta) <= POSITION_TOLERANCE_NM
                width_ok = relative <= LINEWIDTH_RELATIVE_TOLERANCE
                pair = {
                    "pair_index": len(matched) + 1,
                    "measured_center_nm": m["center_nm"],
                    "model_center_nm": s["center_nm"],
                    "position_residual_nm": position_delta,
                    "measured_fwhm_nm": m["fwhm_nm"],
                    "model_fwhm_nm": s["fwhm_nm"],
                    "linewidth_residual_nm": linewidth_delta,
                    "linewidth_relative_error": relative,
                    "position_within_tolerance": bool(pos_ok),
                    "linewidth_within_tolerance": bool(width_ok),
                }
                matched.append(pair)
                residual_rows.append(pair)
            unmatched_m = len(measured_peaks) - len(mi)
            unmatched_s = len(model_peaks) - len(si)
            passed = (len(matched) > 0 and unmatched_m == 0 and unmatched_s == 0
                      and all(p["position_within_tolerance"] and p["linewidth_within_tolerance"]
                              for p in matched))
            summary.update({
                "matched_pairs": len(matched),
                "unmatched_measured": unmatched_m,
                "unmatched_model": unmatched_s,
                "comparison_pass": bool(passed),
            })
        else:
            summary["comparison_pass"] = False
        ax.set_xlabel("Wavelength (nm)")
        ax.set_ylabel("Transmission")
        ax.legend()
    else:
        summary["note"] = "At least nine numeric samples are required in each input."
        ax.text(0.5, 0.5, "NO NUMERIC DATA", ha="center", va="center",
                transform=ax.transAxes)
        ax.set_axis_off()
    ax.set_title("Measured versus modelled CROW transmission")
    fig.tight_layout()
    fig.savefig(plot_path, dpi=160)
    plt.close(fig)

    with residual_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(residual_rows)
    summary_path.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n",
                            encoding="utf-8")
    if not measured_real_present:
        print("NO_REAL_DATA")
    print("Residuals:", residual_path)
    print("Summary:", summary_path)
    print("Plot:", plot_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
