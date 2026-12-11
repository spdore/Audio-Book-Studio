#!/bin/sh
# Local verification only. It never starts a paid model or deploys code.
set -eu
cd "$(dirname "$0")/.."
PYTHON=${PYTHON:-python3}
OUT=${1:-${TMPDIR:-/tmp}/studio-verify}
mkdir -p "$OUT"
for asset in studio/static/*.js; do node --check "$asset"; done
"$PYTHON" -m unittest discover -s tests -v
"$PYTHON" -m pip wheel --no-deps --no-build-isolation -w "$OUT/wheel" .
"$PYTHON" artifacts/ui/verify_reference_layout.py
"$PYTHON" artifacts/ui/verify_text_fit.py "$OUT/text-fit"
"$PYTHON" artifacts/ui/verify_bilingual.py "$OUT/bilingual"
"$PYTHON" artifacts/ui/verify_collab_motion.py "$OUT/collab-motion"
"$PYTHON" artifacts/ui/verify_first_run.py "$OUT/first-run"
