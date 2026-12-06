#!/usr/bin/env bash
# 看 IBC / Gateway 状态。不打印 config.ini，不打印密码。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=lib.sh
source "${ROOT}/scripts/lib.sh"

if [[ "${1:-}" == "--clear-hold" ]]; then
  SUPPORT="$(support_dir)"
  rm -f "${SUPPORT}/status/hold" "${SUPPORT}/status/login-failures"
  echo "已删除 hold 和登录失败计数。确认密码无误后运行 bash scripts/install-launchd.sh"
  exit 0
fi
if [[ -n "${1:-}" ]]; then
  echo "只接受 --clear-hold，或不带参数查看状态。" >&2
  exit 2
fi

load_ibc_env "${ROOT}/ibc.env"
load_machine_env
SUPPORT="$(support_dir)"
STATUS="${SUPPORT}/status"
echo "支持目录：${SUPPORT}"
echo "机器：${IBC_MACHINE_ID:-未选择}（${IBC_MACHINE_LABEL:-先运行 use-machine.sh}）"
echo "当前 macOS 用户：$(id -un)  家目录：${HOME}"
if [[ -n "${IBC_EXPECT_USER:-}" ]]; then
  echo "配置要求的用户：${IBC_EXPECT_USER}"
fi
if [[ -n "${IBC_ENGINE_HOME:-}" ]]; then
  echo "本机合天目录：${IBC_ENGINE_HOME}（连 127.0.0.1:${IBC_API_PORT:-4001}，不连另一台）"
fi
if [[ "${IBC_SLEEPS:-}" == "yes" ]]; then
  echo "休眠：会。唤醒后若进程没了且自动启动为开，会完整登录，多半要再做一次手机 2FA。"
elif [[ "${IBC_ALWAYS_ON:-}" == "yes" ]]; then
  echo "休眠：不按休眠处理。这台按常开。"
else
  echo "休眠：机器配置还没写。先运行 use-machine.sh。"
fi
if autostart_is_on; then
  echo "本机自动启动：开。另一台同一 IBKR 账户必须是关。"
else
  echo "本机自动启动：关。"
fi

if [[ -f "${SUPPORT}/ibc/version" ]]; then
  echo "IBC 版本：$(tr -d '[:space:]' < "${SUPPORT}/ibc/version")"
else
  echo "IBC：还没安装"
fi

if [[ -f "${SUPPORT}/tws-major-version" ]]; then
  echo "检测到的 Gateway 主版本：$(tr -d '[:space:]' < "${SUPPORT}/tws-major-version")"
else
  echo "检测到的 Gateway 主版本：没有。默认 ${IBC_TWS_MAJOR_VERSION:-未设置}"
fi

CFG="${SUPPORT}/config.ini"
if [[ -f "$CFG" ]]; then
  echo "config.ini：存在（权限 $(file_mode "$CFG")）。内容不在这里显示。"
else
  echo "config.ini：还没有。启动时才会从钥匙串生成。"
fi

if [[ -f "${STATUS}/state" ]]; then
  echo "状态文件："
  cat "${STATUS}/state"
else
  echo "状态文件：没有"
fi

if [[ -f "${STATUS}/needs-2fa" ]]; then
  echo "2FA 钩子（以后的提醒可以盯这个文件）：${STATUS}/needs-2fa"
  cat "${STATUS}/needs-2fa"
else
  echo "2FA 钩子：没有（当前不在等手机确认）"
fi

if [[ -f "${STATUS}/hold" ]]; then
  echo "自动登录暂停："
  cat "${STATUS}/hold"
fi

EVENTS="${SUPPORT}/logs/gateway-events.log"
if [[ -f "$EVENTS" ]]; then
  echo "最近的中文事件（${EVENTS}）："
  tail -n 20 "$EVENTS"
else
  echo "中文事件日志：还没有"
fi

PORT="${IBC_API_PORT:-4001}"
PY="$(find_python)"
if "$PY" "${ROOT}/scripts/watch_2fa.py" --check-port "$PORT"; then
  echo "127.0.0.1:${PORT}：有程序在听"
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"${PORT}" -sTCP:LISTEN || true
  fi
else
  echo "127.0.0.1:${PORT}：没有程序在听"
fi

SETTINGS="${IBC_TWS_SETTINGS_PATH:-${HOME}/Jts}"
INI="${SETTINGS}/jts.ini"
if [[ -f "$INI" ]]; then
  if grep -q '^TrustedIPs=' "$INI"; then
    echo "jts.ini 的 TrustedIPs 行（只打印这一行）："
    grep '^TrustedIPs=' "$INI"
    value="$(grep '^TrustedIPs=' "$INI" | awk 'NR==1 { sub(/^[^=]*=/, ""); print; exit }')"
    ok=1
    IFS=',' read -r -a parts <<< "$value"
    if [[ ${#parts[@]} -eq 0 ]]; then
      ok=0
    fi
    for part in "${parts[@]}"; do
      part="$(printf '%s' "$part" | tr -d '[:space:]')"
      if [[ "$part" != "127.0.0.1" ]]; then
        ok=0
      fi
    done
    if [[ "$ok" -ne 1 ]]; then
      echo "TrustedIPs 不是只有 127.0.0.1。请在 Gateway 的 API 设置里改。脚本不会改这一项。"
    fi
  else
    echo "jts.ini 没有 TrustedIPs 行。请在 Gateway → API 里确认只信任 127.0.0.1。"
  fi
else
  echo "没有 ${INI}。Gateway 可能还没在本机保存过设置。"
fi

if [[ "$(uname -s)" == "Darwin" ]]; then
  if keychain_has "$IBC_KEYCHAIN_USER_ACCOUNT"; then
    echo "钥匙串用户名：已设置"
  else
    echo "钥匙串用户名：未设置"
  fi
  if keychain_has "$IBC_KEYCHAIN_PASSWORD_ACCOUNT"; then
    echo "钥匙串密码：已设置"
  else
    echo "钥匙串密码：未设置"
  fi
  uid="$(id -u)"
  echo "launchd："
  set +o pipefail
  launchctl print "gui/${uid}/${IBC_LAUNCHD_LABEL}" 2>&1 | head -n 40 || echo "未加载 ${IBC_LAUNCHD_LABEL}"
  set -o pipefail
else
  echo "不是 macOS，跳过钥匙串和 launchd。"
fi

echo "IBC 原始日志：${SUPPORT}/logs/ibc.log"
echo "launchd 日志：${SUPPORT}/logs/launchd.out.log 和 launchd.err.log"
