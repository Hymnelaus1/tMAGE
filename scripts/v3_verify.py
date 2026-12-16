#!/usr/bin/env python3
"""Run bounded offline V3 acceptance checks and save their output. No LLM calls."""
import json
import re
import subprocess
import tempfile
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'docs/results/v3_verification.json'


def main():
    commands = [[sys.executable, 'scripts/' + name] for name in
                ['v3_runtime_selftest.py', 'v3_deck_selftest.py', 'v3_scope_selftest.py', 'v3_regression.py']]
    fixture = tempfile.TemporaryDirectory(prefix='v3_wave_fixture_', dir=ROOT / 'runs')
    shutil.copytree(ROOT.parent / 'tmage/runs/20261203_133747_da_lab_chk_133721', fixture.name, dirs_exist_ok=True)
    commands.append([sys.executable, 'scripts/da_lab_wave_selftest.py', fixture.name])
    results = []
    for command in commands:
        started = time.monotonic()
        try:
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=180)
            output = result.stdout + result.stderr
            record = dict(command=command, returncode=result.returncode, output=output,
                          seconds=round(time.monotonic()-started, 2))
        except subprocess.TimeoutExpired:
            record = dict(command=command, returncode=124, output='Offline check timed out after 180 seconds')
        results.append(record)
        print(Path(command[1]).name, 'PASS' if record['returncode']==0 else 'FAIL', flush=True)
        if record['returncode']:
            print(record['output'][-4000:], flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({'mode':'offline', 'results':results,
                              'pending':['Licensed HSPICE numerical comparison', 'Jetson queue integration and live benchmark',
                                         'Browser click-through in the host environment']}, indent=2))
    fixture.cleanup()
    return int(any(r['returncode'] for r in results))


if __name__ == '__main__':
    sys.exit(main())
