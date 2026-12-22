#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
COMMIT="8ee990c9cfe779afababc51a16a87ba64b7daee1"
BASE="https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/\${COMMIT}/SiN300"
OUT="\${ROOT}/.cache/cornerstone-sin300-pdk"
mkdir -p "\${OUT}"

curl -fsSL "\${BASE}/process_overview.yaml" -o "\${OUT}/process_overview.yaml"
curl -fsSL "\${BASE}/layers.lyp" -o "\${OUT}/layers.lyp"
curl -fsSL "\${BASE}/drc_rules.lydrc" -o "\${OUT}/drc_rules.lydrc"
curl -fsSL "\${BASE}/cross-sections/cross_sections.yaml" -o "\${OUT}/cross_sections.yaml"

python "\${ROOT}/tools/audit_sin300_pdk_layer_contract.py" \
  --process-overview "\${OUT}/process_overview.yaml" \
  --layer-properties "\${OUT}/layers.lyp" \
  --drc-rules "\${OUT}/drc_rules.lydrc" \
  --cross-sections "\${OUT}/cross_sections.yaml" \
  --require-pass
