#!/bin/bash
# Tiered tests. usage: scripts/t.sh mini | smoke [--no-hspice] | cat NAME | list | milestone TAG [--run]   (see tests/README_TESTS.md)
REPO="$(cd "$(dirname "$0")/.." && pwd)"
source "$REPO/config/env.sh" >/dev/null 2>&1
cd "$REPO" || exit 2
exec /usr/bin/python3 -I -W ignore "$REPO/tests/tiers.py" "$@"
