#!/bin/bash
# tMAGE live demo.  usage: scripts/demo.sh [CIRCUIT] [--serve-only] [--no-run]
#   CIRCUIT: DA90_golden (default) | a spec in scripts/demo/foreign/<name>.json (e.g. jku5t_ihp)
#   --serve-only / --no-run : checks + start the UI server, print the URL, do not run a circuit
# Needs: VPN (HSPICE licence), Jetson Ollama with qwen3:8b.  No LLM request is made by the checks (only GET /api/tags).
CIRCUIT=DA90_golden; RUN=1
for x in "$@"; do case "$x" in --serve-only|--no-run) RUN=0;; *) CIRCUIT=$x;; esac; done
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
source config/env.sh
PY=/usr/bin/python3
JETSON=${TMAGE_JETSON:-http://127.0.0.1:11434}; MODEL=${TMAGE_MODEL:-qwen3:8b}
PORT=${TMAGE_PORT:-8865}; URL="http://127.0.0.1:$PORT"
bad=0; ok() { echo "OK    $*"; }; no() { echo "FAIL  $*"; bad=1; }

echo "== tMAGE demo checks (circuit: $CIRCUIT) =="
# 1. licence (VPN)
LS=${SNPSLMD_LICENSE_FILE#*@}; LP=${SNPSLMD_LICENSE_FILE%@*}
if timeout 5 bash -c "exec 3<>/dev/tcp/$LS/$LP" 2>/dev/null; then ok "HSPICE licence $LS:$LP reachable"; else no "HSPICE licence $LS:$LP unreachable -> connect the VPN (scripts/vpn.sh durum)"; fi
command -v hspice >/dev/null && ok "hspice binary found" || no "hspice not in PATH (config/env.sh)"
# 2. Jetson
TAGS=$(curl -s -m 8 "$JETSON/api/tags")
if [ -z "$TAGS" ]; then no "Jetson $JETSON not reachable (Tailscale/VPN?)"
elif echo "$TAGS" | grep -q "\"name\":\"$MODEL\""; then ok "Jetson $JETSON up, model $MODEL present"
else no "Jetson up but model $MODEL not listed"; fi
# 3. server / port
if curl -s -m 2 "$URL/api/state" >/dev/null 2>&1; then ok "tMAGE server already running on $URL"
elif (exec 3<>/dev/tcp/127.0.0.1/$PORT) 2>/dev/null; then no "port $PORT is used by another program (set TMAGE_PORT=...)"
else
  mkdir -p runs logs
  nohup $PY -I app/server.py > runs/server_demo.log 2>&1 &
  echo $! > runs/server_demo.pid
  for i in 1 2 3 4 5 6 7 8 9 10; do sleep 1; curl -s -m 2 "$URL/api/state" >/dev/null 2>&1 && break; done
  if curl -s -m 2 "$URL/api/state" >/dev/null 2>&1; then ok "tMAGE server started (pid $(cat runs/server_demo.pid), stop with: kill \$(cat runs/server_demo.pid))"
  else no "server did not start, see runs/server_demo.log"; fi
fi
[ $bad -ne 0 ] && { echo "FAIL [checks] fix the lines above, then run again"; exit 1; }
echo; echo "Open in the browser:  $URL"
echo "  (UI screens: 01 Circuit, 02 Topology, 03 Technology, 04 Analyses, 05 LLM, Summary, Run)"
[ $RUN -eq 0 ] && exit 0
echo; echo "== headless run through the UI API path: $CIRCUIT =="
$PY -I scripts/demo/run_headless.py "$CIRCUIT" --url "$URL" --llm-url "$JETSON" --model "$MODEL"
