#!/usr/bin/env bash
# 交互写入 IBKR 用户名和密码到 macOS 登录钥匙串。
# 服务名 ibkr-gateway.ibc，账户名 username / password 各一条。
# 不要把密码写在命令后面，否则会进 shell 历史和进程列表。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=lib.sh
source "${ROOT}/scripts/lib.sh"

if [[ $# -ne 0 ]]; then
  echo "不要把用户名或密码写在命令后面。请直接运行：bash scripts/set-credentials.sh" >&2
  exit 2
fi

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "这台机器不是 macOS，没有登录钥匙串。" >&2
  exit 1
fi

if ! command -v security >/dev/null 2>&1; then
  echo "找不到 security 命令。" >&2
  exit 1
fi

umask 077

read -r -p "IBKR 用户名: " user
read -r -s -p "IBKR 密码: " pass
printf '\n'
read -r -s -p "再输入一次密码: " pass2
printf '\n'

if [[ -z "$user" || -z "$pass" ]]; then
  echo "用户名和密码都不能空。" >&2
  unset pass pass2 user
  exit 1
fi
if [[ "$pass" != "$pass2" ]]; then
  echo "两次密码不一致，没有写入。" >&2
  unset pass pass2 user
  exit 1
fi
case "$pass" in
  *$'\n'*|*$'\r'*)
    echo "密码不能含换行，没有写入。" >&2
    unset pass pass2 user
    exit 1
    ;;
esac
case "$user" in
  *$'\n'*|*$'\r'*)
    echo "用户名不能含换行，没有写入。" >&2
    unset pass pass2 user
    exit 1
    ;;
esac

# -T 让 /usr/bin/security 能读。登录后的图形会话里，第一次仍可能弹出「始终允许」。
security add-generic-password -U -T /usr/bin/security \
  -s "$IBC_KEYCHAIN_SERVICE" -a "$IBC_KEYCHAIN_USER_ACCOUNT" -w "$user"
security add-generic-password -U -T /usr/bin/security \
  -s "$IBC_KEYCHAIN_SERVICE" -a "$IBC_KEYCHAIN_PASSWORD_ACCOUNT" -w "$pass"

unset pass pass2 user
echo "已写入本机钥匙串服务 ${IBC_KEYCHAIN_SERVICE}（用户名一条，密码一条）。密码没有显示。"
echo "这只存在这一台 Mac 的登录钥匙串里，不会同步到另一台，也不会进仓库。"
echo "Mac mini 和 MacBook 各运行一次本脚本。"
