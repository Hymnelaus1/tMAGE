#!/bin/bash
# Fills the gaps listed in docs/30_Run_Coverage.md:
#  1. the four earlier models alone with the current (v3) prompts, so all ten models are compared on the same prompts
#  2. the interrupted random 3-model votes: T1 FCO/TSO again, T2-T4 (voters from batch/random_triples_20261028/PLAN.md)
# Usage: scripts/run_fill_gaps.sh   (UI server on 127.0.0.1:8765 and the VPN license must be up; do not edit config/ or engine/ while it runs)
cd "$(dirname "$0")/.."
source config/env.sh
B=batch/model_bench_v3_old4_20261120
TRI=batch/random_triples_20261028
LOG=batch/fill_gaps_20261120.log
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
curl -s -m 3 http://127.0.0.1:8765/api/state >/dev/null || { say "ABORT: UI server not running"; exit 1; }
python3 -c "import sys; sys.path.insert(0,'engine'); import pipeline; sys.exit(0 if pipeline.license_reachable() else 1)" || { say "ABORT: license unreachable (VPN?)"; exit 1; }
say "start part 1: old models, v3 prompts"
scripts/model_bench.sh $B qwen3:4b-instruct qwen3:4b-instruct-2507-q8_0 command-r7b:latest deepseek-coder:6.7b
python3 scripts/recompute_scores.py $B docs/31_Old_Models_v3_Report.md >> "$LOG" 2>&1
say "done part 1"
say "start part 2: random triples"
trip() { grep -E "^$1\. " $TRI/PLAN.md | sed -E 's/^[0-9]+\. //; s/, /,/g'; }
if [ -d $TRI/T1/FCO ]; then mv $TRI/T1/FCO $TRI/T1/FCO_interrupted_20261109; fi
v=$(trip 1); scripts/mixed_vote.sh $TRI/T1 FCO=$v TSO=$v
for i in 2 3 4; do v=$(trip $i); scripts/mixed_vote.sh $TRI/T$i DA=$v FCO=$v TSO=$v; done
for i in 1 2 3 4; do python3 scripts/recompute_scores.py $TRI/T$i $TRI/T$i/report.md >> "$LOG" 2>&1; done
say "all done"
