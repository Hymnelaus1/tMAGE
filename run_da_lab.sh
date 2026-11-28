#!/usr/bin/env bash
# Starts the DA lab (interactive one-stage differential amplifier) on http://127.0.0.1:8766
cd "$(dirname "$0")" || exit 1
source config/env.sh
exec python3 app/da_lab.py
