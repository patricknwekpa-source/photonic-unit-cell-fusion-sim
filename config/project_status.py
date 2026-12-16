"""Load the project baseline and format consistent stage status reports."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import yaml


STATUS_KEYS = ("PASS", "FAIL / BELOW TARGET", "BOTTLENECK / ASSUMPTION")


def load_baseline(project_root: Path) -> dict:
    """Load the checked-in YAML baseline without supplying implicit defaults."""
    path = project_root / "config" / "baseline_params.yaml"
    with path.open("r", encoding="utf-8") as config_file:
        baseline = yaml.safe_load(config_file)
    if not isinstance(baseline, dict):
        raise ValueError(f"Expected a YAML mapping in {path}.")
    return baseline


def status_report(
    passed: Iterable[str],
    failed_or_unverified: Iterable[str],
    bottlenecks: Iterable[str],
) -> dict[str, list[str]]:
    """Return all required labels, including when a category has no entries."""
    return {
        "PASS": list(passed),
        "FAIL / BELOW TARGET": list(failed_or_unverified),
        "BOTTLENECK / ASSUMPTION": list(bottlenecks),
    }


def print_status(status: dict[str, list[str]]) -> None:
    """Print the report categories in a stable, explicit format."""
    for key in STATUS_KEYS:
        print(f"{key}:")
        for item in status[key]:
            print(f"  - {item}")
        if not status[key]:
            print("  - None recorded")
