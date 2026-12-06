#!/usr/bin/env bash
# 本机 Gateway 自启开关。同一时间只允许一台是开。
# 调试阶段：MacBook 开，Mac mini 关。迁到 Mac mini 之后反过来。
#   bash scripts/autostart.sh status
#   bash scripts/autostart.sh off
#   bash scripts/autostart.sh on --confirm-other-off
# --dry-run 只改本机开关文件，不调用 launchctl。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=lib.sh
source "${ROOT}/scripts/lib.sh"

cmd="${1:-status}"
dry=0
confirm=0
if [[ "$cmd" == "--help" || "$cmd" == "-h" ]]; then
  echo "用法：bash scripts/autostart.sh status|off"
  echo "      bash scripts/autostart.sh on --confirm-other-off [--dry-run]"
  echo "on 必须带 --confirm-other-off，表示另一台已经 off。同一时间只开一台。"
  exit 0
fi
shift || true
for arg in "$@"; do
  case "$arg" in
    --dry-run) dry=1 ;;
    --confirm-other-off) confirm=1 ;;
    *)
      echo "未知参数。on 只能加 --confirm-other-off 和 --dry-run。" >&2
      exit 2
      ;;
  esac
done

case "$cmd" in
  status|on|off) ;;
  *)
    echo "只接受 status、on 或 off。" >&2
    exit 2
    ;;
esac

load_ibc_env "${ROOT}/ibc.env"
load_machine_env

if [[ "$cmd" == "status" ]]; then
  if autostart_is_on; then
    echo "本机自动启动：开"
  else
    echo "本机自动启动：关（默认关。文件不存在也是关。）"
  fi
  echo "机器：${IBC_MACHINE_ID:-还没运行 use-machine.sh}"
  warn_same_account_conflict
  exit 0
fi

if [[ "$cmd" == "on" ]]; then
  if [[ "$confirm" -eq 0 ]]; then
    echo "没有打开自启。同一时间只能有一台 Gateway 自启。" >&2
    echo "先在另一台运行：bash scripts/autostart.sh off" >&2
    echo "再在这台运行：bash scripts/autostart.sh on --confirm-other-off" >&2
    echo "调试阶段开 MacBook、关 Mac mini。迁到 Mac mini 常驻后反过来。" >&2
    exit 2
  fi
  if [[ "$dry" -eq 0 && "$(uname -s)" == "Darwin" ]]; then
    if ! keychain_has "$IBC_KEYCHAIN_USER_ACCOUNT" || ! keychain_has "$IBC_KEYCHAIN_PASSWORD_ACCOUNT"; then
      echo "钥匙串里还没有本机的 ${IBC_KEYCHAIN_SERVICE}。先在这台运行 bash scripts/set-credentials.sh" >&2
      exit 1
    fi
  fi
  if [[ "$dry" -eq 0 && "$(uname -s)" != "Darwin" ]]; then
    echo "不是 macOS，不能加载 launchd。开关没有改。" >&2
    exit 1
  fi
  write_autostart on
  echo "已把本机自动启动设为开。另一台必须保持 off。"
  warn_same_account_conflict
  if [[ "$dry" -eq 1 ]]; then
    echo "dry-run：没有调用 launchctl。"
    exit 0
  fi
  exec bash "${ROOT}/scripts/install-launchd.sh" --enable --confirm-other-off
fi

write_autostart off
echo "已把本机自动启动设为关。不会再登录 IBKR。钥匙串和 IBC 程序还在。"
if [[ "$dry" -eq 1 ]]; then
  echo "dry-run：没有调用 launchctl。"
  exit 0
fi
if [[ "$(uname -s)" == "Darwin" ]]; then
  launchd_unload
  echo "已停用 launchd 任务 ${IBC_LAUNCHD_LABEL}。"
else
  echo "不是 macOS，跳过 launchctl。"
fi
