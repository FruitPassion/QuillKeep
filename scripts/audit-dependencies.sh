#!/usr/bin/env bash
# Known vulnerabilities in the locked dependencies: Python (poetry.lock) and npm (package-lock.json).
#
#   bash scripts/audit-dependencies.sh
#
# Needs pip-audit (`pip install pip-audit`, or uv: it is then run through `uvx`) and npm.
# Run with `bash`: a folder synced by Nextcloud loses the executable bit.
set -euo pipefail
cd "$(dirname "$0")/.."

requirements="$(mktemp)"
trap 'rm -f "$requirements"' EXIT

python3 - > "$requirements" <<'PY'
import tomllib

with open("poetry.lock", "rb") as lock:
    for package in tomllib.load(lock)["package"]:
        print(f"{package['name']}=={package['version']}")
PY

if command -v pip-audit >/dev/null; then
  pip_audit=(pip-audit)
else
  pip_audit=(uvx pip-audit)
fi

# Advisories without a released fix, each one checked to be out of reach here. Remove the line as soon
# as the fixed version is out.
ignored=(
  # Pillow <= 13.0.0, fixed in 13.1.0: crash in the division and modulo of ImageMath, which neither
  # the application nor its dependencies use.
  --ignore-vuln CVE-2026-137940
)

echo "== Python"
"${pip_audit[@]}" --no-deps --disable-pip "${ignored[@]}" -r "$requirements"

echo "== npm"
(cd app && npm audit --omit=dev)
