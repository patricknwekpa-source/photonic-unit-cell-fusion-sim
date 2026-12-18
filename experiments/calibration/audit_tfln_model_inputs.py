#!/usr/bin/env python3
"""Audit CROW/TFLN model inputs against a published scalar n2 benchmark.

This tool compares project assumptions with literature-reported scalar values.
It does not import raw experimental traces, fit literature data, alter model
configuration, or claim that the proposed SiN/TFLN device has been validated.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "config" / "cz_test_params.yaml"
DEFAULT_BENCHMARK = ROOT / "experiments" / "calibration" / "data" / "tfln_n2_literature_benchmark.csv"
DEFAULT_CATALOG = ROOT / "docs" / "calibration" / "calibration_targets.csv"
DEFAULT_GATE_README = ROOT / "04_quantum_gate" / "README_fusion_comparison.md"
BENCHMARK_ID = "xcut_te_average_main_text"
EXPECTED_DOI = "10.1063/5.0095146"


def positive_finite(mapping: dict[str, Any], key: str) -> float:
    try:
        value = float(mapping[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"configuration value {key!r} must be numeric") from exc
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"configuration value {key!r} must be finite and positive")
    return value


def gamma_from_n2(n2_m2_per_w: float, wavelength_m: float, a_eff_m2: float) -> float:
    """Scalar approximation gamma = omega*n2/(c*Aeff) = 2*pi*n2/(lambda*Aeff)."""
    if not all(math.isfinite(v) and v > 0 for v in (n2_m2_per_w, wavelength_m, a_eff_m2)):
        raise ValueError("n2, wavelength, and effective area must be finite and positive")
    return 2.0 * math.pi * n2_m2_per_w / (wavelength_m * a_eff_m2)


def load_benchmark(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    reader = csv.DictReader(lines)
    required = {
        "benchmark_id", "doi", "publication", "year", "wavelength_nm",
        "crystal_cut", "polarization", "axis_alignment", "n2_m2_per_W",
        "scope", "notes",
    }
    missing = required.difference(reader.fieldnames or [])
    if missing:
        raise ValueError("benchmark CSV missing columns: " + ", ".join(sorted(missing)))
    rows = [row for row in reader if row.get("benchmark_id") == BENCHMARK_ID]
    if len(rows) != 1:
        raise ValueError(f"expected exactly one benchmark row {BENCHMARK_ID!r}; found {len(rows)}")
    row = rows[0]
    if row["doi"] != EXPECTED_DOI:
        raise ValueError(f"benchmark DOI mismatch: expected {EXPECTED_DOI}")
    try:
        n2 = float(row["n2_m2_per_W"])
        wavelength_nm = float(row["wavelength_nm"])
    except (TypeError, ValueError) as exc:
        raise ValueError("benchmark n2 and wavelength must be numeric") from exc
    if not math.isfinite(n2) or n2 <= 0 or not math.isfinite(wavelength_nm) or wavelength_nm <= 0:
        raise ValueError("benchmark n2 and wavelength must be finite and positive")
    row["n2_m2_per_W"] = n2
    row["wavelength_nm"] = wavelength_nm
    return row


def read_catalog_unit(path: Path) -> str | None:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if row.get("target") == "tfln_cross_phase_modulation" and row.get("quantity") == "gamma0":
                return row.get("unit")
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--gate-readme", type=Path, default=DEFAULT_GATE_README)
    parser.add_argument("--output", type=Path, help="optional JSON report path")
    args = parser.parse_args()

    try:
        config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("configuration YAML must contain a mapping")
        n2_project = positive_finite(config, "n2_m2_per_W")
        wavelength_m = positive_finite(config, "wavelength_m")
        a_eff_m2 = positive_finite(config, "A_eff_m2")
        gamma_config = positive_finite(config, "gamma0_per_W_m")
        chi_required = positive_finite(config, "chi_required_rad")
        benchmark = load_benchmark(args.benchmark)
        gate_readme = args.gate_readme.read_text(encoding="utf-8")
        catalog_unit = read_catalog_unit(args.catalog)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.error(str(exc))

    n2_benchmark = float(benchmark["n2_m2_per_W"])
    gamma_from_project_n2 = gamma_from_n2(n2_project, wavelength_m, a_eff_m2)
    gamma_from_benchmark_n2 = gamma_from_n2(n2_benchmark, wavelength_m, a_eff_m2)
    gamma_config_error_pct = abs(gamma_config - gamma_from_project_n2) / gamma_from_project_n2 * 100.0
    n2_delta_pct = (n2_project / n2_benchmark - 1.0) * 100.0

    readout_match = re.search(
        r"required for 1% readout error:\s*([0-9.eE+-]+)\s*rad",
        gate_readme,
        flags=re.IGNORECASE,
    )
    readme_one_percent_threshold = float(readout_match.group(1)) if readout_match else None
    threshold_consistent = (
        None if readme_one_percent_threshold is None
        else math.isclose(chi_required, readme_one_percent_threshold, rel_tol=1e-9, abs_tol=0.0)
    )

    expected_fit_gamma_unit = "1/(W m)"
    catalog_unit_consistent = catalog_unit in {"1/(W m)", "W^-1 m^-1", "1/W/m"}
    findings: list[str] = [
        "This is a scalar literature-to-model comparison, not a fit to raw experimental traces.",
        "The cited paper states that supporting data are available from the corresponding author upon reasonable request; no raw trace data are bundled here.",
        "The paper reports 1.61e-19 m^2/W for auxiliary Z-cut TE and 1.74e-19 m^2/W for auxiliary Z-cut TM; it uses their averaged TE value 1.67e-19 m^2/W for the X-cut TE samples in the main text.",
        "The authors estimate a cascaded sum-frequency contribution below 10% for the waveguide geometry they studied; that estimate is not automatically transferable to this repository's geometry.",
        "No uncertainty interval for the scalar n2 values is supplied by this audit; none is invented.",
        "The n2-to-gamma conversion is a scalar sensitivity calculation that holds the project's wavelength and effective mode area fixed. It does not validate mode area, crystal orientation, polarization, or the hybrid device.",
        "No configuration values or NA calibration targets were modified by this audit.",
    ]
    if gamma_config_error_pct <= 1.0:
        gamma_status = "CONSISTENT_WITH_CURRENT_CONFIG"
    else:
        gamma_status = "REVIEW_REQUIRED"
        findings.append("Configured gamma0 differs from gamma0 recalculated from configured n2 and A_eff by more than the 1% software consistency check.")
    if n2_delta_pct > 0:
        findings.append(f"Configured n2 is {n2_delta_pct:.2f}% above the selected published scalar benchmark; this is a review flag, not an automatic failure.")
    else:
        findings.append(f"Configured n2 is {abs(n2_delta_pct):.2f}% below the selected published scalar benchmark; this is a review flag, not an automatic pass.")
    if threshold_consistent is False:
        findings.append(
            "chi_required_rad in config/cz_test_params.yaml differs from the README's stated phase for 1% readout error. Resolve what each threshold means before using a phase shortfall in an application."
        )
    if catalog_unit is not None and not catalog_unit_consistent:
        findings.append(
            f"The calibration target catalogue labels gamma0 as {catalog_unit!r}, while fit_tfln_xpm.py's phase = gamma0*P*L_eff convention gives gamma0 units of {expected_fit_gamma_unit}. Clarify the catalogue unit before populating that target."
        )

    report = {
        "audit_type": "published_scalar_literature_benchmark_vs_project_model_inputs",
        "evidence_classification": "LITERATURE_SCALAR_BENCHMARK_ONLY",
        "device_validation": False,
        "project_configuration": str(args.config),
        "project_inputs": {
            "wavelength_nm": wavelength_m * 1e9,
            "n2_m2_per_W": n2_project,
            "A_eff_m2": a_eff_m2,
            "gamma0_per_W_m": gamma_config,
            "chi_required_rad": chi_required,
        },
        "published_benchmark": {
            "benchmark_id": benchmark["benchmark_id"],
            "publication": benchmark["publication"],
            "year": benchmark["year"],
            "doi": benchmark["doi"],
            "wavelength_nm": benchmark["wavelength_nm"],
            "crystal_cut": benchmark["crystal_cut"],
            "polarization": benchmark["polarization"],
            "axis_alignment": benchmark["axis_alignment"],
            "n2_m2_per_W": n2_benchmark,
            "scope": benchmark["scope"],
            "notes": benchmark["notes"],
            "uncertainty": None,
        },
        "comparison": {
            "project_n2_percent_above_benchmark": n2_delta_pct,
            "gamma_from_project_n2_W_minus_1_m_minus_1": gamma_from_project_n2,
            "gamma_from_config_W_minus_1_m_minus_1": gamma_config,
            "gamma_config_relative_error_percent": gamma_config_error_pct,
            "gamma_consistency_status": gamma_status,
            "gamma_sensitivity_using_benchmark_n2_W_minus_1_m_minus_1": gamma_from_benchmark_n2,
            "benchmark_gamma_sensitivity_only": True,
        },
        "consistency_reviews": {
            "catalogue_gamma0_unit": catalog_unit,
            "expected_fit_gamma0_unit": expected_fit_gamma_unit,
            "catalogue_gamma0_unit_consistent": catalog_unit_consistent,
            "readme_1pct_readout_threshold_rad": readme_one_percent_threshold,
            "config_chi_required_rad_matches_readme_1pct_threshold": threshold_consistent,
        },
        "findings": findings,
        "conclusion": "REVIEW_REQUIRED_NOT_EXPERIMENTALLY_VALIDATED",
    }

    rendered = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    print("TFLN MODEL INPUT AUDIT COMPLETED (literature scalar comparison only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
