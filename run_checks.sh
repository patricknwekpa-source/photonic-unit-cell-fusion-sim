#!/usr/bin/env sh
set -eu

python verify.py
python tools/gds_audit.py
printf '%s\n' 'ALL CHECKS PASSED'
