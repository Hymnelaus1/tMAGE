#!/usr/bin/env bash
# RAG ablation (plan docs/33): configs C0..C3 x 3 models x DA90,TSO90,FCO90 x 3 reps x 3 candidates.
# Usage: scripts/rag_ablation.sh <outdir> ["C1 C2 C3"]   (needs the UI server on 127.0.0.1:8765 and the HSPICE license/VPN)
# Default configs: C1 C2 C3 (v4 only; C0 = old v3 prompts was dropped by user decision 2026-11-28, pass "C0 ..." to run it anyway).
set -u
OUT="${1:?usage: rag_ablation.sh <outdir> [configs]}"
CONFIGS="${2:-C1 C2 C3}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG="${OUT%/}.log"
mkdir -p "$OUT"
log() { echo "$(date '+%F %T') $*" | tee -a "$LOG"; }

if ! curl -sf -m 5 http://127.0.0.1:8765/api/state >/dev/null; then
  log "ABORT: UI server 127.0.0.1:8765 is not reachable"; exit 2
fi
if ! (cd "$ROOT" && source config/env.sh && python3 -c "import sys; sys.path.insert(0,'engine'); import pipeline; sys.exit(0 if pipeline.license_reachable() else 1)"); then
  log "ABORT: HSPICE license server unreachable (VPN?)"; exit 3
fi

declare -A FLAGS=(
  [C0]="--prompt v3 --rag off --drafts 1"
  [C1]="--prompt v4 --rag off --drafts 0"
  [C2]="--prompt v4 --rag cards --drafts 0"
  [C3]="--prompt v4 --rag cards_books --drafts 0"
)
MODELS=("command-r7b:latest" "qwen3:4b-instruct" "qwen3:8b")

cd "$ROOT" || exit 1
for C in $CONFIGS; do
  for M in "${MODELS[@]}"; do
    D="$OUT/$C/$(echo "$M" | tr ':/' '__')"
    log "start $C $M -> $D"
    # shellcheck disable=SC2086
    python3 engine/batch.py --only DA90,TSO90,FCO90 --reps 3 --n 3 --voters "$M,$M,$M" --agent "$M" ${FLAGS[$C]} --num-ctx 8192 --loo 1 --out "$D" >>"$LOG" 2>&1
    log "done $C $M (exit $?)"
  done
done
log "scoring $OUT"
python3 scripts/score_golden.py "$OUT" "$OUT/score_golden.md" >>"$LOG" 2>&1
log "finished; report $OUT/score_golden.md and $OUT/score_golden.csv"
