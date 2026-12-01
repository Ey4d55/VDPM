#!/usr/bin/env bash
# Regenerate results/verification/ from actual runs of both implementations.
# Usage: scripts/verification_bundle.sh   (from the repository root)
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=results/verification
mkdir -p "$OUT"

echo "1/5 Python tests"
python -m pytest -v -p no:cacheprovider 2>&1 | tee "$OUT/pytest.txt"

echo "2/5 Golden cases from the Python engine"
python -m vdpm golden --out golden/cases.json

echo "3/5 TypeScript tests, browser-engine golden output and TypeScript runtime"
( cd web && VDPM_EXPORT=1 npx vitest run --reporter=verbose 2>&1 ) | tee "$OUT/vitest.txt"

echo "4/5 Bundle: golden comparison, Table 2 diff, Python runtime, manifest"
python -m vdpm verify --out "$OUT" --browser-output golden/browser-engine-output.json

echo "5/5 Done: $OUT"
