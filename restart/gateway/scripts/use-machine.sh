#!/usr/bin/env bash
# 选定本机是 MacBook（先调试）还是 Mac mini（后常驻）。
# 只把不含密码的机器配置抄到本机支持目录，不写钥匙串，不启动 Gateway。
#   bash scripts/use-machine.sh mac-mini
#   bash scripts/use-machine.sh macbook
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=lib.sh
source "${ROOT}/scripts/lib.sh"

name="${1:-}"
if [[ "$name" == "--help" || "$name" == "-h" || -z "$name" ]]; then
  echo "用法：bash scripts/use-machine.sh mac-mini|macbook"
  echo "Mac mini 与 MacBook 都要各执行一次。MacBook 必须是用户 operator。"
  exit 0
fi
if [[ $# -ne 1 ]]; then
  echo "只接受一个参数：mac-mini 或 macbook。" >&2
  exit 2
fi

case "$name" in
  mac-mini|macbook) ;;
  *)
    echo "未知机器 ${name}。只接受 mac-mini 或 macbook。" >&2
    exit 2
    ;;
esac

profile="${ROOT}/machines/${name}.env"
if [[ ! -f "$profile" ]]; then
  echo "找不到 ${profile}" >&2
  exit 1
fi

expect_user="$(awk -F= '$1=="IBC_EXPECT_USER" { print substr($0, index($0, "=")+1); exit }' "$profile")"
expect_home="$(awk -F= '$1=="IBC_HOME" { print substr($0, index($0, "=")+1); exit }' "$profile")"
actual_user="$(id -un)"

if ! expect_machine_matches "$expect_user" "$actual_user" "$expect_home" "$HOME"; then
  exit 1
fi

SUPPORT="$(support_dir)"
mkdir -p "$SUPPORT"
chmod 700 "$SUPPORT" || true
dest="$(machine_env_file)"
cp "$profile" "$dest"
printf '\n# 下面两行是在这台机器上执行 use-machine 时写下的，不进仓库。\nIBC_ACTUAL_USER=%s\nIBC_ACTUAL_HOME=%s\n' \
  "$actual_user" "$HOME" >> "$dest"
chmod 600 "$dest" || true

echo "已把 ${name} 的配置写到 ${dest}。里面没有密码。"
if [[ -n "$expect_user" ]]; then
  echo "本机用户 ${actual_user}，与配置要求一致。"
else
  echo "这份配置不限制 macOS 用户名。当前用户是 ${actual_user}，家目录 ${HOME}。"
fi
echo "下一步在这台机器上：bash scripts/set-credentials.sh"
echo "钥匙串只写本机，不会同步到另一台。另一台也要单独执行 use-machine 和 set-credentials。"
warn_same_account_conflict
