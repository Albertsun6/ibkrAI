#!/usr/bin/env bash
# launchd 的入口。渲染配置，盯 2FA 日志，再调用 IBC 官方 ibcstart.sh。
# 不把用户名和密码放进 Java 命令行。进程退出后由 launchd 的 KeepAlive 再拉起。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=lib.sh
source "${ROOT}/scripts/lib.sh"

RENDER_ONLY=0
if [[ "${1:-}" == "--render-only" ]]; then
  RENDER_ONLY=1
elif [[ -n "${1:-}" ]]; then
  echo "只接受 --render-only，或不带参数直接启动。" >&2
  exit 2
fi

if [[ "$(uname -s)" != "Darwin" && "$RENDER_ONLY" -eq 0 ]]; then
  echo "启动 Gateway 只能在 macOS 上做。这台机器不是 macOS。" >&2
  exit 1
fi

umask 077
user_set_major=0
if [[ -n "${IBC_TWS_MAJOR_VERSION+x}" ]]; then
  user_set_major=1
fi
load_ibc_env "${ROOT}/ibc.env"
load_machine_env

SUPPORT="$(support_dir)"
STATUS="${SUPPORT}/status"
LOG_DIR="${SUPPORT}/logs"
CONFIG="${SUPPORT}/config.ini"
LOG_FILE="${LOG_DIR}/ibc.log"
EVENTS="${LOG_DIR}/gateway-events.log"
mkdir -p "$STATUS" "$LOG_DIR"
chmod 700 "$SUPPORT" "$STATUS" "$LOG_DIR" || true

APPS="${IBC_TWS_PATH:-${HOME}/Applications}"
if [[ "$user_set_major" -eq 0 ]]; then
  if detected_major="$(detect_gateway_major "$APPS")"; then
    IBC_TWS_MAJOR_VERSION="$detected_major"
    export IBC_TWS_MAJOR_VERSION
    printf '%s\n' "$detected_major" > "${SUPPORT}/tws-major-version"
    chmod 600 "${SUPPORT}/tws-major-version" || true
  elif [[ -f "${SUPPORT}/tws-major-version" ]]; then
    IBC_TWS_MAJOR_VERSION="$(tr -d '[:space:]' < "${SUPPORT}/tws-major-version")"
    export IBC_TWS_MAJOR_VERSION
  fi
fi

PY="$(find_python)"

if [[ "$RENDER_ONLY" -eq 0 && "${IBC_LAUNCHED_BY_LAUNCHD:-}" == "1" ]]; then
  if ! autostart_is_on; then
    echo "launchd 拉起了本脚本，但本机自动启动是关的。不会登录 IBKR。" >&2
    warn_same_account_conflict
    launchd_unload
    exit 0
  fi
fi

if [[ "$RENDER_ONLY" -eq 0 ]]; then
  warn_same_account_conflict
  if [[ "${IBC_SLEEPS:-}" == "yes" ]]; then
    echo "这台机器会休眠或合盖。进程若已消失，这次是完整登录，多半要在手机上再确认 2FA。每日自动重启才免再次确认，睡眠不是那条路径。" >&2
  fi
fi

if [[ -f "${STATUS}/hold" ]]; then
  echo "自动登录已暂停。不会连接 IBKR。原因见 ${STATUS}/hold" >&2
  cat "${STATUS}/hold" >&2
  if [[ "$(uname -s)" == "Darwin" ]]; then
    launchctl disable "gui/$(id -u)/${IBC_LAUNCHD_LABEL}" 2>/dev/null || true
    launchctl bootout "gui/$(id -u)/${IBC_LAUNCHD_LABEL}" 2>/dev/null || true
  fi
  exit 0
fi

# 渲染。render-config.sh 在从钥匙串读取时会自己清掉环境变量；这里再清一次，避免传给 Java。
bash "${ROOT}/scripts/render-config.sh"
unset IBC_RENDER_LOGIN_ID IBC_RENDER_PASSWORD || true

if [[ "$RENDER_ONLY" -eq 1 ]]; then
  exit 0
fi

API_PORT="${IBC_API_PORT:-4001}"
if "$PY" "${ROOT}/scripts/watch_2fa.py" --check-port "$API_PORT"; then
  echo "端口 ${API_PORT} 已有程序在听。IBC 不会结束它。请先停掉占用该端口的程序（常见是手动打开的 Gateway）。" >&2
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"${API_PORT}" -sTCP:LISTEN >&2 || true
  fi
  exit 1
fi

APPS="${IBC_TWS_PATH:-${HOME}/Applications}"
MAJOR="${IBC_TWS_MAJOR_VERSION:-10.54}"
if [[ ! -d "${APPS}/IB Gateway ${MAJOR}/jars" && ! -d "${APPS}/Trader Workstation ${MAJOR}/jars" ]]; then
  echo "找不到 Gateway 的 jars：${APPS}/IB Gateway ${MAJOR}/jars" >&2
  echo "请安装 IBKR 离线版 Gateway，或设置 IBC_TWS_MAJOR_VERSION / IBC_TWS_PATH。" >&2
  exit 1
fi

SETTINGS="${IBC_TWS_SETTINGS_PATH:-${HOME}/Jts}"
if [[ ! -d "$SETTINGS" ]]; then
  mkdir -p "$SETTINGS"
  echo "新建了空的设置目录 ${SETTINGS}。这里还没有 Gateway 原先的 Read-Only API 和 Trusted IPs。请打开一次 Gateway 自己确认。脚本不会改 Read-Only。" >&2
fi

"$PY" "${ROOT}/scripts/sanitize_jts_ini.py" \
  --jts-ini "${SETTINGS}/jts.ini" \
  --enforce-english "${IBC_ENFORCE_ENGLISH_LOCALE:-yes}" \
  --clear-proxy "${IBC_CLEAR_JTS_PROXY:-yes}"

IBC_HOME="${SUPPORT}/ibc"
if ! ibc_install_is_current "$IBC_HOME" "${IBC_VERSION:-}"; then
  echo "IBC 还没装好。请先 bash scripts/install.sh" >&2
  exit 1
fi

touch "$LOG_FILE"
chmod 600 "$LOG_FILE" || true
LOG_OFFSET="$(wc -c < "$LOG_FILE" | tr -d '[:space:]')"
"$PY" "${ROOT}/scripts/watch_2fa.py" --write-state starting --status-dir "$STATUS" \
  --events "$EVENTS" --message "正在启动 IBC。"

WATCH_PID=""
IBC_PID=""

# 由 trap 调用。shellcheck 看不到 trap 和函数体之间的引用。
# shellcheck disable=SC2317,SC2329
stop_children() {
  if [[ -n "${WATCH_PID}" ]]; then
    kill "$WATCH_PID" 2>/dev/null || true
  fi
  if [[ -n "${IBC_PID}" ]]; then
    kill -TERM "$IBC_PID" 2>/dev/null || true
  fi
}
trap 'stop_children' TERM INT

"$PY" "${ROOT}/scripts/watch_2fa.py" --follow --log "$LOG_FILE" --status-dir "$STATUS" \
  --events "$EVENTS" --api-port "$API_PORT" --start-offset "$LOG_OFFSET" \
  --max-login-failures "${IBC_MAX_LOGIN_FAILURES:-3}" \
  --failure-window-sec "$(( ${IBC_LOGIN_FAILURE_WINDOW_MINUTES:-15} * 60 ))" &
WATCH_PID=$!

# 不传 --user / --pw。用户名和密码只在 config.ini 里。
# TWOFA_TIMEOUT_ACTION=restart 时，官方脚本在 2FA 退出码后会再登录。
"${IBC_HOME}/scripts/ibcstart.sh" "$MAJOR" -g \
  --tws-path="${APPS}" \
  --tws-settings-path="${SETTINGS}" \
  --ibc-path="${IBC_HOME}" \
  --ibc-ini="${CONFIG}" \
  --mode="${IBC_TRADING_MODE:-live}" \
  --on2fatimeout="${IBC_2FA_TIMEOUT_ACTION:-restart}" \
  >> "$LOG_FILE" 2>&1 &
IBC_PID=$!

while kill -0 "$IBC_PID" 2>/dev/null; do
  if [[ -f "${STATUS}/hold" ]]; then
    echo "登录失败次数达到上限，停止本次 IBC，避免继续提交密码。" >&2
    kill -TERM "$IBC_PID" 2>/dev/null || true
    break
  fi
  sleep 1 || true
done
set +e
wait "$IBC_PID"
code=$?
set -e
IBC_PID=""
kill "$WATCH_PID" 2>/dev/null || true
wait "$WATCH_PID" 2>/dev/null || true
WATCH_PID=""
trap - TERM INT

"$PY" "${ROOT}/scripts/watch_2fa.py" --write-state exited --status-dir "$STATUS" \
  --events "$EVENTS" --message "IBC 进程已结束，退出码 ${code}。若 launchd 在管且没有 hold 文件，会按 30 秒节流再拉起。"

if [[ -f "${STATUS}/hold" && "$(uname -s)" == "Darwin" ]]; then
  launchctl disable "gui/$(id -u)/${IBC_LAUNCHD_LABEL}" 2>/dev/null || true
  launchctl bootout "gui/$(id -u)/${IBC_LAUNCHD_LABEL}" 2>/dev/null || true
  echo "已停用并卸掉 launchd 任务 ${IBC_LAUNCHD_LABEL}。处理完 hold 文件后再运行 install-launchd.sh。" >&2
fi

exit "$code"
