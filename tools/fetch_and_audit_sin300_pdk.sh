#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
COMMIT="8ee990c9cfe779afababc51a16a87ba64b7daee1"
BASE="https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/${COMMIT}/SiN300"
OUT="${ROOT}/.cache/cornerstone-sin300-pdk"
mkdir -p "${OUT}"

fetch_pinned_file() {
  local url="$1"
  local destination="$2"
  curl --fail --silent --show-error --location \
    --retry 6 --retry-all-errors --retry-delay 2 --retry-max-time 90 \
    "$url" -o "$destination"
}

fetch_pinned_file "${BASE}/process_overview.yaml" "${OUT}/process_overview.yaml"
fetch_pinned_file "${BASE}/layers.lyp" "${OUT}/layers.lyp"
fetch_pinned_file "${BASE}/drc_rules.lydrc" "${OUT}/drc_rules.lydrc"
fetch_pinned_file "${BASE}/cross-sections/cross_sections.yaml" "${OUT}/cross_sections.yaml"

python "${ROOT}/tools/audit_sin300_pdk_layer_contract.py" \
  --process-overview "${OUT}/process_overview.yaml" \
  --layer-properties "${OUT}/layers.lyp" \
  --drc-rules "${OUT}/drc_rules.lydrc" \
  --cross-sections "${OUT}/cross_sections.yaml" \
  --require-pass
