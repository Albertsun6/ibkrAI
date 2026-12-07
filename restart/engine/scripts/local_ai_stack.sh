#!/usr/bin/env bash
set -euo pipefail

# 一键启停与检查 24GB 本机回环双模型服务（18081 STT + 18082 固定意图 LLM）
BASE_DIR="${IBKR_LOCAL_AI_HOME:-$HOME/.local/share/ibkr-local-ai}"
RUN_DIR="$BASE_DIR/run"
LOG_DIR="$BASE_DIR/logs"
KEY_FILE="$BASE_DIR/local_ai.key"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$RUN_DIR" "$LOG_DIR"

pid_alive() {
  local pfile="$1"
  [[ -f "$pfile" ]] || return 1
  local pid
  pid="$(cat "$pfile" 2>/dev/null || true)"
  [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null
}

start_one() {
  local name="$1"
  local script="$2"
  local pfile="$RUN_DIR/${name}.pid"
  local lfile="$LOG_DIR/${name}.log"
  if pid_alive "$pfile"; then
    echo "$name 已在运行 (pid=$(cat "$pfile"))"
    return 0
  fi
  nohup bash "$script" >"$lfile" 2>&1 </dev/null &
  echo $! >"$pfile"
  echo "已拉起 $name (pid=$!, log=$lfile)"
}

stop_one() {
  local name="$1"
  local pfile="$RUN_DIR/${name}.pid"
  if pid_alive "$pfile"; then
    local pid
    pid="$(cat "$pfile")"
    kill "$pid" 2>/dev/null || true
    for _ in {1..15}; do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.2
    done
    kill -9 "$pid" 2>/dev/null || true
  fi
  rm -f "$pfile"
  echo "已停止 $name"
}

check_http() {
  local name="$1"
  local url="$2"
  local hdr=()
  if [[ -f "$KEY_FILE" ]]; then
    hdr=(-H "Authorization: Bearer $(cat "$KEY_FILE")")
  fi
  if curl -fsS --max-time 1 "${hdr[@]}" "$url" >/dev/null 2>&1; then
    echo "$name: OK ($url)"
  else
    echo "$name: DOWN ($url)"
  fi
}

cmd="${1:-status}"
case "$cmd" in
  start)
    start_one "local-stt" "$SCRIPT_DIR/local_stt.sh"
    start_one "local-intent" "$SCRIPT_DIR/local_intent_llm.sh"
    ;;
  stop)
    stop_one "local-stt"
    stop_one "local-intent"
    ;;
  restart)
    stop_one "local-stt"
    stop_one "local-intent"
    start_one "local-stt" "$SCRIPT_DIR/local_stt.sh"
    start_one "local-intent" "$SCRIPT_DIR/local_intent_llm.sh"
    ;;
  status)
    check_http "STT(18081)" "http://127.0.0.1:18081/health"
    check_http "INTENT(18082)" "http://127.0.0.1:18082/v1/models"
    ;;
  *)
    echo "用法: $0 {start|stop|restart|status}" >&2
    exit 1
    ;;
esac
