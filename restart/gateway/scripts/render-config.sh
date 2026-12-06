#!/usr/bin/env bash
# 生成权限 600 的 config.ini。
# 用户名和密码来自环境变量，或在 macOS 上从钥匙串读。标准输出不打印密码。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=lib.sh
source "${ROOT}/scripts/lib.sh"

umask 077
load_ibc_env "${ROOT}/ibc.env"
load_machine_env

SUPPORT="$(support_dir)"
OUTPUT="${IBC_CONFIG_PATH:-${SUPPORT}/config.ini}"
mkdir -p "$(dirname "$OUTPUT")"
chmod 700 "$(dirname "$OUTPUT")" || true

from_keychain=0
if [[ -z "${IBC_RENDER_LOGIN_ID:-}" || -z "${IBC_RENDER_PASSWORD:-}" ]]; then
  from_keychain=1
  if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "没有 IBC_RENDER_LOGIN_ID / IBC_RENDER_PASSWORD，而这台机器不是 macOS，不能读钥匙串。" >&2
    exit 1
  fi
  if ! IBC_RENDER_LOGIN_ID="$(keychain_get "$IBC_KEYCHAIN_USER_ACCOUNT")"; then
    echo "钥匙串里没有 ${IBC_KEYCHAIN_SERVICE} 的用户名。请运行 bash scripts/set-credentials.sh" >&2
    exit 1
  fi
  if ! IBC_RENDER_PASSWORD="$(keychain_get "$IBC_KEYCHAIN_PASSWORD_ACCOUNT")"; then
    echo "钥匙串里没有 ${IBC_KEYCHAIN_SERVICE} 的密码。请运行 bash scripts/set-credentials.sh" >&2
    unset IBC_RENDER_LOGIN_ID
    exit 1
  fi
  export IBC_RENDER_LOGIN_ID IBC_RENDER_PASSWORD
fi

PY="$(find_python)"
set +e
"$PY" "${ROOT}/scripts/render_config.py" \
  --template "${ROOT}/config/config.ini.template" \
  --output "$OUTPUT" \
  --api-port "${IBC_API_PORT:-4001}" \
  --trading-mode "${IBC_TRADING_MODE:-live}" \
  --read-only-api "${IBC_READ_ONLY_API:-}" \
  --auto-restart-time "${IBC_AUTO_RESTART_TIME:-12:15 PM}" \
  --cold-restart-time "${IBC_COLD_RESTART_TIME:-15:00}" \
  --relogin-after-2fa "${IBC_RELOGIN_AFTER_2FA_TIMEOUT:-yes}" \
  --two-fa-timeout "${IBC_2FA_TIMEOUT_SECONDS:-180}" \
  --two-fa-exit-interval "${IBC_2FA_EXIT_INTERVAL_SECONDS:-60}"
code=$?
set -e
if [[ "$from_keychain" -eq 1 ]]; then
  unset IBC_RENDER_LOGIN_ID IBC_RENDER_PASSWORD
fi
exit "$code"
