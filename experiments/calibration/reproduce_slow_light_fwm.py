#!/usr/bin/env python3
"""Compare slow-light FWM observations with a qualitative monotonic trend.

No digitized literature values are embedded here. The declared reference trend
is qualitative only: normalized enhancement should be non-decreasing as group
index increases. A weighted isotonic fit supplies the monotonic reference
curve for the residual table. The predeclared software tolerance permits
significant adjacent decreases in at most 10% of sorted adjacent pairs;
a decrease is significant only when it exceeds the quadrature-combined
reported uncertainty. This is a trend comparison, not an absolute enhancement
claim and not a substitute for extracting values from the cited papers.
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

REQUIRED_COLUMNS = (
    "dataset_id", "group_index", "normalized_enhancement",
    "enhancement_unc", "source", "notes",
)
MAX_SIGNIFICANT_DECREASE_FRACTION = 0.10
DISCLAIMER = "trend comparison only; no unvalidated absolute claim"


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    reader = csv.DictReader(lines)
    missing = [name for name in REQUIRED_COLUMNS
               if name not in (reader.fieldnames or [])]
    if missing:
        raise ValueError("missing required columns: " + ", ".join(missing))
    return [dict(row) for row in reader if row]


def nonreal(row: dict[str, str]) -> bool:
    notes = (row.get("notes") or "").upper()
    return "TEMPLATE" in notes or "SYNTHETIC" in notes


def pava(values: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Weighted pool-adjacent-violators algorithm for a non-decreasing fit."""
    means: list[float] = []
    masses: list[float] = []
    starts: list[int] = []
    ends: list[int] = []
    for index, (value, weight) in enumerate(zip(values, weights)):
        means.append(float(value))
        masses.append(float(weight))
        starts.append(index)
        ends.append(index + 1)
        while len(means) >= 2 and means[-2] > means[-1]:
            total = masses[-2] + masses[-1]
            merged = (means[-2] * masses[-2] + means[-1] * masses[-1]) / total
            means[-2:] = [merged]
            masses[-2:] = [total]
            ends[-2:] = [ends[-1]]
            starts.pop()
    fitted = np.empty(len(values), dtype=float)
    for mean, start, end in zip(means, starts, ends):
        fitted[start:end] = mean
    return fitted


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

    real_rows = [row for row in rows if not nonreal(row)]
    synthetic_rows = [row for row in rows
                      if "SYNTHETIC" in (row.get("notes") or "").upper()]
    selected = real_rows if real_rows else synthetic_rows
    parsed = []
    for row in selected:
        try:
            group = float(row["group_index"])
            enhancement = float(row["normalized_enhancement"])
            uncertainty = float(row["enhancement_unc"])
        except (TypeError, ValueError):
            if nonreal(row):
                continue
            parser.error("real-data rows require numeric group_index, normalized_enhancement, and enhancement_unc")
        if not all(math.isfinite(v) for v in (group, enhancement, uncertainty)) or uncertainty <= 0:
            parser.error("group_index and enhancement must be finite; enhancement_unc must be positive")
        parsed.append({
            "dataset_id": row.get("dataset_id", ""),
            "group_index": group,
            "normalized_enhancement": enhancement,
            "enhancement_unc": uncertainty,
            "source": row.get("source", ""),
            "notes": row.get("notes", ""),
        })
    parsed.sort(key=lambda item: float(item["group_index"]))

    residual_path = args.output_dir / "slow_light_fwm_residuals.csv"
    summary_path = args.output_dir / "slow_light_fwm_summary.json"
    plot_path = args.output_dir / "slow_light_fwm_trend.png"
    residual_fields = [
        "dataset_id", "group_index", "enhancement_measured",
        "enhancement_reference_isotonic", "residual", "enhancement_unc",
        "significant_adjacent_decrease", "source", "notes",
    ]
    residual_rows = []
    comparison = {
        "reference_trend": "qualitative non-decreasing normalized enhancement with increasing group index",
        "tolerance": {
            "maximum_fraction_of_significant_adjacent_decreases": MAX_SIGNIFICANT_DECREASE_FRACTION,
            "significance_rule": "decrease magnitude greater than quadrature-combined adjacent uncertainties",
        },
        "disclaimer": DISCLAIMER,
        "data_classification": "REAL" if real_rows else "SYNTHETIC_OR_TEMPLATE_ONLY",
        "real_data_present": bool(real_rows),
        "n_points": len(parsed),
        "trend_pass": None,
    }

    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    if len(parsed) >= 2 and len({float(r["group_index"]) for r in parsed}) >= 2:
        x = np.array([r["group_index"] for r in parsed], dtype=float)
        y = np.array([r["normalized_enhancement"] for r in parsed], dtype=float)
        unc = np.array([r["enhancement_unc"] for r in parsed], dtype=float)
        reference = pava(y, 1.0 / np.square(unc))
        significant = np.diff(y) < -np.sqrt(np.square(unc[:-1]) + np.square(unc[1:]))
        violation_fraction = float(np.mean(significant)) if len(significant) else 0.0
        passed = violation_fraction <= MAX_SIGNIFICANT_DECREASE_FRACTION
        comparison.update({
            "trend_pass": bool(passed),
            "significant_adjacent_decrease_count": int(np.sum(significant)),
            "adjacent_pair_count": int(len(significant)),
            "significant_decrease_fraction": violation_fraction,
        })
        for index, row in enumerate(parsed):
            residual_rows.append({
                "dataset_id": row["dataset_id"],
                "group_index": row["group_index"],
                "enhancement_measured": row["normalized_enhancement"],
                "enhancement_reference_isotonic": float(reference[index]),
                "residual": float(y[index] - reference[index]),
                "enhancement_unc": row["enhancement_unc"],
                "significant_adjacent_decrease": (
                    bool(significant[index - 1]) if index > 0 else False
                ),
                "source": row["source"],
                "notes": row["notes"],
            })
        ax.errorbar(x, y, yerr=unc, fmt="o", capsize=3, label="input data")
        ax.plot(x, reference, "-", label="qualitative monotonic reference")
        ax.set_xlabel("Group index")
        ax.set_ylabel("Normalized enhancement")
        ax.legend()
    else:
        comparison["note"] = "At least two numeric points with distinct group indices are required."
        ax.text(0.5, 0.5, "NO NUMERIC DATA", ha="center", va="center",
                transform=ax.transAxes)
        ax.set_axis_off()
    ax.set_title("Slow-light FWM trend comparison")
    fig.tight_layout()
    fig.savefig(plot_path, dpi=160)
    plt.close(fig)

    with residual_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=residual_fields)
        writer.writeheader()
        writer.writerows(residual_rows)
    summary_path.write_text(json.dumps(comparison, indent=2, allow_nan=False) + "\n",
                            encoding="utf-8")

    if not real_rows:
        print("NO_REAL_DATA")
    print(DISCLAIMER)
    print("Trend comparison:", comparison["trend_pass"])
    print("Residuals:", residual_path)
    print("Summary:", summary_path)
    print("Plot:", plot_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
