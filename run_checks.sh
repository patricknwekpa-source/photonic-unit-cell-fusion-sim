#!/usr/bin/env sh
set -eu

python verify.py
python tools/gds_audit.py
python experiments/bench_fusion/analyze_fusion_data.py experiments/bench_fusion/synthetic_demo.csv
printf '%s\n' 'ALL CHECKS PASSED'
