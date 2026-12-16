#!/bin/bash
# pipeline.sh : regenerate decks, run the ICMR sweeps and every deck, then build golden.json / book_check.json / docs.
# usage: tools/pipeline.sh   (HSPICE license needed; runs sequentially)
set -e
T=$(cd "$(dirname "$0")" && pwd)
source /home/hym/tmage/config/env.sh >/dev/null 2>&1 || true
python3 $T/gen.py
for c in 11_DA_PMOS 12_DA_RES 13_DA_DIODE 14_DA_CASC 15_DA_DEGEN; do
  python3 $T/sweep_icmr.py $c
  python3 $T/sweep_icmr.py $c follower
done
python3 $T/runall.py
python3 $T/build.py
python3 $T/docs.py
