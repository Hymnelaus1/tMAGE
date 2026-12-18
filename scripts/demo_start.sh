#!/bin/bash
# tMAGE demo, one click: checks (licence, hspice, Jetson), starts the server (own port, own pid file), opens the browser at /demo.
# usage: scripts/demo_start.sh [--no-browser]     stop: kill $(cat runs/server_demo_start.pid)
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
source config/env.sh
PY=/usr/bin/python3
JETSON=${TMAGE_JETSON:-http://127.0.0.1:11434}; MODEL=${TMAGE_MODEL:-qwen3:8b}
PORT=${TMAGE_DEMO_PORT:-8870}; URL="http://127.0.0.1:$PORT/demo"
ok() { echo "OK    $*"; }; no() { echo "WARN  $*"; }
LS=${SNPSLMD_LICENSE_FILE#*@}; LP=${SNPSLMD_LICENSE_FILE%@*}
if timeout 5 bash -c "exec 3<>/dev/tcp/$LS/$LP" 2>/dev/null; then ok "HSPICE licence $LS:$LP"; else no "HSPICE licence unreachable: connect the VPN (live runs will fail; use 'kayitli sonucu goster')"; fi
command -v hspice >/dev/null && ok "hspice binary" || no "hspice not in PATH"
if curl -s -m 8 "$JETSON/api/tags" | grep -q "\"name\":\"$MODEL\""; then ok "Jetson $JETSON, model $MODEL"; else no "Jetson/model $MODEL unreachable (live runs will fail; use the saved result)"; fi
mkdir -p runs logs
if [ "$(curl -s -m 2 -o /dev/null -w '%{http_code}' "$URL")" = 200 ]; then ok "server already running on port $PORT"
else
  if (exec 3<>/dev/tcp/127.0.0.1/$PORT) 2>/dev/null; then echo "FAIL  port $PORT is used by another program (set TMAGE_DEMO_PORT=...)"; exit 1; fi
  TMAGE_PORT=$PORT nohup $PY -I app/server.py > runs/server_demo_start.log 2>&1 &
  echo $! > runs/server_demo_start.pid
  for i in 1 2 3 4 5 6 7 8 9 10; do sleep 1; [ "$(curl -s -m 2 -o /dev/null -w '%{http_code}' "$URL")" = 200 ] && break; done
  [ "$(curl -s -m 2 -o /dev/null -w '%{http_code}' "$URL")" = 200 ] && ok "server started (pid $(cat runs/server_demo_start.pid))" || { echo "FAIL  server did not start, see runs/server_demo_start.log"; exit 1; }
fi
echo "Demo page: $URL"
[ "$1" = "--no-browser" ] || { xdg-open "$URL" >/dev/null 2>&1 || echo "open the URL by hand"; }
