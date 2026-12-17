#!/usr/bin/env python3
"""Compatibility wrapper for the shared pre-PDK GDS layout generator."""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))

from generate_gds_layout import main


if __name__ == "__main__":
    raise SystemExit(main())
