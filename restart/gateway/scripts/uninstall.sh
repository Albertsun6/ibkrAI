#!/usr/bin/env bash
# 卸掉 launchd 任务。默认不删钥匙串、不删 ~/Jts、不删 IB Gateway。
#   bash scripts/uninstall.sh
#   bash scripts/uninstall.sh --delete-credentials
#   bash scripts/uninstall.sh --purge-support
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=lib.sh
source "${ROOT}/scripts/lib.sh"

PURGE=0
DELETE_CREDS=0
for arg in "$@"; do
  case "$arg" in
    --purge-support) PURGE=1 ;;
    --delete-credentials) DELETE_CREDS=1 ;;
    --help|-h)
      echo "用法：bash scripts/uninstall.sh [--delete-credentials] [--purge-support]"
      exit 0
      ;;
    *)
      echo "未知参数。只接受 --delete-credentials 和 --purge-support。" >&2
      exit 2
      ;;
  esac
done

load_ibc_env "${ROOT}/ibc.env" || true

if [[ "$PURGE" -eq 0 ]]; then
  write_autostart off || true
fi

if [[ "$(uname -s)" == "Darwin" ]]; then
  launchctl bootout "gui/$(id -u)/${IBC_LAUNCHD_LABEL}" 2>/dev/null || true
  rm -f "${HOME}/Library/LaunchAgents/${IBC_LAUNCHD_LABEL}.plist"
  echo "已卸掉 ${IBC_LAUNCHD_LABEL}。"
  apps="${IBC_TWS_PATH:-${HOME}/Applications}"
  shopt -s nullglob
  for dir in "$apps"/IB\ Gateway\ *; do
    [[ -d "$dir" ]] || continue
    ver="${dir##*/}"
    ver="${ver#IB Gateway }"
    if [[ "$ver" =~ ^[0-9]+\.[0-9]+$ ]]; then
      restore_renamed_gateway_app "$apps" "$ver"
    fi
  done
  shopt -u nullglob
else
  echo "不是 macOS，跳过 launchctl。"
fi

if [[ "$DELETE_CREDS" -eq 1 ]]; then
  if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "不是 macOS，删不了钥匙串。" >&2
    exit 1
  fi
  security delete-generic-password -s "$IBC_KEYCHAIN_SERVICE" -a "$IBC_KEYCHAIN_USER_ACCOUNT" >/dev/null 2>&1 || true
  security delete-generic-password -s "$IBC_KEYCHAIN_SERVICE" -a "$IBC_KEYCHAIN_PASSWORD_ACCOUNT" >/dev/null 2>&1 || true
  echo "已从钥匙串删除 ${IBC_KEYCHAIN_SERVICE} 的用户名和密码。"
fi

if [[ "$PURGE" -eq 1 ]]; then
  target="$(support_dir)"
  rm -rf "$target"
  echo "已删除 ${target}（含生成的 config.ini 和日志）。"
fi

echo "没有删除 ~/Jts，也没有卸载 IB Gateway。"
