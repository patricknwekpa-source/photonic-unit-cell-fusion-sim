#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
COMMIT="8ee990c9cfe779afababc51a16a87ba64b7daee1"
BASE="https://raw.githubusercontent.com/cornerstone-uos/cornerstone-pdk/${COMMIT}/SiN300"
OUT="${ROOT}/.cache/cornerstone-sin300-pdk"
mkdir -p "${OUT}"

fetch_pinned_file() {
  local relative_path="$1"
  local destination="$2"
  local raw_url="${BASE}/${relative_path}"
  local api_url="https://api.github.com/repos/cornerstone-uos/cornerstone-pdk/contents/SiN300/${relative_path}?ref=${COMMIT}"
  local metadata_file="${destination}.github-api.json"

  if curl --fail --silent --show-error --location \
    --retry 6 --retry-all-errors --retry-delay 2 --retry-max-time 90 \
    "$raw_url" -o "$destination"; then
    return 0
  fi

  echo "Raw PDK fetch failed; trying commit-pinned GitHub Contents API for ${relative_path}." >&2
  if ! curl --fail --silent --show-error --location \
    --retry 4 --retry-all-errors --retry-delay 2 --retry-max-time 60 \
    -H "Accept: application/vnd.github+json" \
    -H "X-GitHub-Api-Version: 2022-11-28" \
    "$api_url" -o "$metadata_file"; then
    rm -f "$metadata_file"
    echo "Unable to fetch pinned PDK file from either GitHub endpoint: ${relative_path}" >&2
    return 1
  fi

  if ! python - "$metadata_file" "$destination" <<'PY'
import base64
import json
import sys
from pathlib import Path

metadata_path = Path(sys.argv[1])
destination = Path(sys.argv[2])
metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

if metadata.get("type") != "file" or metadata.get("encoding") != "base64":
    raise SystemExit("GitHub Contents API response is not a Base64 file record")

encoded = "".join(str(metadata.get("content", "")).split())
try:
    payload = base64.b64decode(encoded, validate=True)
except (ValueError, TypeError) as exc:
    raise SystemExit(f"Invalid Base64 content in GitHub Contents API response: {exc}") from exc

expected_size = metadata.get("size")
if not isinstance(expected_size, int) or len(payload) != expected_size:
    raise SystemExit(
        f"GitHub Contents API size mismatch: expected {expected_size!r}, received {len(payload)} bytes"
    )

destination.write_bytes(payload)
PY
  then
    rm -f "$metadata_file" "$destination"
    echo "GitHub Contents API returned invalid content for pinned PDK file: ${relative_path}" >&2
    return 1
  fi

  rm -f "$metadata_file"
}

fetch_pinned_file "process_overview.yaml" "${OUT}/process_overview.yaml"
fetch_pinned_file "layers.lyp" "${OUT}/layers.lyp"
fetch_pinned_file "drc_rules.lydrc" "${OUT}/drc_rules.lydrc"
fetch_pinned_file "cross-sections/cross_sections.yaml" "${OUT}/cross_sections.yaml"

python "${ROOT}/tools/audit_sin300_pdk_layer_contract.py" \
  --process-overview "${OUT}/process_overview.yaml" \
  --layer-properties "${OUT}/layers.lyp" \
  --drc-rules "${OUT}/drc_rules.lydrc" \
  --cross-sections "${OUT}/cross_sections.yaml" \
  --require-pass
