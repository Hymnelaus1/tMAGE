#!/bin/bash
# usage: tests/run_all.sh [--hspice] [-v]
#   layer 1 (always, seconds, no HSPICE): tests/test_s0c.py test_s1.py test_s2.py test_s3a.py test_gate.py (+ test_s3b.py placeholders, skipped)
#   layer 2 (only with --hspice, ~70 s, needs VPN + `source config/env.sh`): tests/test_hspice.py; skips cleanly when HSPICE or the licence is missing
# Exit code 1 when any test fails or an expected failure unexpectedly passes. Writes nothing into the repo (scratch dirs under $TMPDIR).
REPO="$(cd "$(dirname "$0")/.." && pwd)"
source "$REPO/config/env.sh" >/dev/null 2>&1
cd "$REPO" || exit 2
exec /usr/bin/python3 -I -W ignore "$REPO/tests/run_tests.py" "$@"
