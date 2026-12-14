#!/usr/bin/env bash
set -euo pipefail

# 一键启停与检查 24GB 本机回环双模型服务（18081 STT + 18082 固定意图 LLM）
BASE_DIR="${IBKR_LOCAL_AI_HOME:-$HOME/.local/share/ibkr-local-ai}"
RUN_DIR="$BASE_DIR/run"
LOG_DIR="$BASE_DIR/logs"
KEY_FILE="${IBKR_LOCAL_AI_KEY_FILE:-$BASE_DIR/local_ai.key}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAIN_SCRIPTS_DIR="${IBKR_MAIN_SCRIPTS_DIR:-$SCRIPT_DIR}"
LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
STT_LABEL="com.fengge.ibkr-local-stt"
INTENT_LABEL="com.fengge.ibkr-local-intent"

# shellcheck source=_local_ai_key.sh
source "$SCRIPT_DIR/_local_ai_key.sh"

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
  if ! ensure_local_ai_key 1 >/dev/null 2>&1; then
    echo "$name: FAIL (missing/invalid local_ai.key)"
    return 0
  fi
  if curl -fsS --max-time 1 -H "Authorization: Bearer ${RESOLVED_LOCAL_AI_KEY}" "$url" >/dev/null 2>&1; then
    echo "$name: OK ($url)"
  else
    echo "$name: DOWN ($url)"
  fi
}

write_launchd_plist() {
  local label="$1"
  local script_path="$2"
  local log_prefix="$3"
  local plist="$LAUNCH_AGENTS_DIR/${label}.plist"
  if [[ ! -f "$script_path" ]]; then
    echo "缺少主仓脚本，拒绝安装 LaunchAgent：$script_path" >&2
    return 1
  fi
  mkdir -p "$LAUNCH_AGENTS_DIR"
  cat >"$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>${label}</string>
	<key>ProgramArguments</key>
	<array>
		<string>/bin/bash</string>
		<string>${script_path}</string>
	</array>
	<key>WorkingDirectory</key>
	<string>${MAIN_SCRIPTS_DIR}</string>
	<key>EnvironmentVariables</key>
	<dict>
		<key>PATH</key>
		<string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
		<key>PYTHONUNBUFFERED</key>
		<string>1</string>
		<key>LANG</key>
		<string>en_US.UTF-8</string>
		<key>IBKR_LOCAL_AI_HOME</key>
		<string>${BASE_DIR}</string>
		<key>IBKR_LOCAL_AI_KEY_FILE</key>
		<string>${KEY_FILE}</string>
		<key>IBKR_LOCAL_STT_KWS_ONLY</key>
		<string>${IBKR_LOCAL_STT_KWS_ONLY:-1}</string>
	</dict>
	<key>StandardOutPath</key>
	<string>${LOG_DIR}/${log_prefix}.out.log</string>
	<key>StandardErrorPath</key>
	<string>${LOG_DIR}/${log_prefix}.err.log</string>
	<key>RunAtLoad</key>
	<true/>
	<key>KeepAlive</key>
	<true/>
	<key>ThrottleInterval</key>
	<integer>10</integer>
</dict>
</plist>
EOF
  local uid_val
  uid_val="$(id -u)"
  launchctl bootout "gui/${uid_val}/${label}" >/dev/null 2>&1 || true
  launchctl bootstrap "gui/${uid_val}" "$plist"
  launchctl kickstart -k "gui/${uid_val}/${label}" >/dev/null 2>&1 || true
  echo "已安装并拉起 LaunchAgent: ${label} -> ${script_path}"
}

uninstall_launchd_one() {
  local label="$1"
  local plist="$LAUNCH_AGENTS_DIR/${label}.plist"
  launchctl bootout "gui/$(id -u)/${label}" >/dev/null 2>&1 || true
  rm -f "$plist"
  echo "已卸载 LaunchAgent: ${label}"
}

install_kws() {
  local venv_py="$BASE_DIR/stt-venv/bin/python"
  local models_dir="$BASE_DIR/models"
  local kws_dir="$models_dir/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01"
  local url="https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01.tar.bz2"
  if [[ ! -x "$venv_py" ]]; then
    echo "缺少本地 STT 虚拟环境：$venv_py" >&2
    return 1
  fi
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python "$venv_py" sherpa-onnx pypinyin websockets
  else
    "$venv_py" -m pip install -U sherpa-onnx pypinyin websockets
  fi
  mkdir -p "$models_dir"
  if [[ ! -f "$kws_dir/tokens.txt" || ! -f "$kws_dir/encoder-epoch-12-avg-2-chunk-16-left-64.onnx" ]]; then
    local tmp_tbz
    tmp_tbz="$(mktemp "${TMPDIR:-/tmp}/kws33m.XXXXXX.tar.bz2")"
    trap 'rm -f "$tmp_tbz"' RETURN
    curl -fsSL "$url" -o "$tmp_tbz"
    tar -xjf "$tmp_tbz" -C "$models_dir"
    rm -f "$tmp_tbz"
  fi
  echo "已就绪 sherpa-onnx 3.3M 唤醒模型：$kws_dir"
}

cmd="${1:-status}"
case "$cmd" in
  install-kws)
    install_kws
    ;;
  start)
    ensure_local_ai_key 0
    start_one "local-stt" "$SCRIPT_DIR/local_stt.sh"
    if [[ "${IBKR_ENABLE_LOCAL_INTENT:-0}" == "1" ]]; then
      start_one "local-intent" "$SCRIPT_DIR/local_intent_llm.sh"
    else
      uninstall_launchd_one "$INTENT_LABEL" >/dev/null 2>&1 || true
      stop_one "local-intent" >/dev/null 2>&1 || true
    fi
    ;;
  stop)
    stop_one "local-stt"
    stop_one "local-intent"
    ;;
  restart)
    ensure_local_ai_key 0
    stop_one "local-stt"
    stop_one "local-intent"
    start_one "local-stt" "$SCRIPT_DIR/local_stt.sh"
    if [[ "${IBKR_ENABLE_LOCAL_INTENT:-0}" == "1" ]]; then
      start_one "local-intent" "$SCRIPT_DIR/local_intent_llm.sh"
    else
      uninstall_launchd_one "$INTENT_LABEL" >/dev/null 2>&1 || true
      stop_one "local-intent" >/dev/null 2>&1 || true
    fi
    ;;
  install-launchd)
    ensure_local_ai_key 0
    stop_one "local-stt" >/dev/null 2>&1 || true
    stop_one "local-intent" >/dev/null 2>&1 || true
    write_launchd_plist "$STT_LABEL" "$MAIN_SCRIPTS_DIR/local_stt.sh" "local-stt"
    if [[ "${IBKR_ENABLE_LOCAL_INTENT:-0}" == "1" ]]; then
      write_launchd_plist "$INTENT_LABEL" "$MAIN_SCRIPTS_DIR/local_intent_llm.sh" "local-intent"
    else
      uninstall_launchd_one "$INTENT_LABEL"
    fi
    ;;
  uninstall-launchd)
    uninstall_launchd_one "$STT_LABEL"
    uninstall_launchd_one "$INTENT_LABEL"
    ;;
  status)
    check_http "STT(18081)" "http://127.0.0.1:18081/health"
    check_http "KWS(18081)" "http://127.0.0.1:18081/v1/audio/wake-status"
    check_http "INTENT(18082)" "http://127.0.0.1:18082/v1/models"
    ;;
  *)
    echo "用法: $0 {start|stop|restart|install-kws|install-launchd|uninstall-launchd|status}" >&2
    exit 1
    ;;
esac
