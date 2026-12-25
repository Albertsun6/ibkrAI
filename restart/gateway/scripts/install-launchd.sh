#!/usr/bin/env bash
# 把 LaunchAgent 装到 ~/Library/LaunchAgents。不要 sudo。
# 登录图形会话后启动；进程退出后 KeepAlive 再拉起，节流 30 秒。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=lib.sh
source "${ROOT}/scripts/lib.sh"

DRY=0
ENABLE=0
CONFIRM=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY=1 ;;
    --enable) ENABLE=1 ;;
    --confirm-other-off) CONFIRM=1 ;;
    *)
      echo "只接受 --dry-run、--enable、--confirm-other-off。" >&2
      exit 2
      ;;
  esac
done

if [[ "$ENABLE" -eq 1 && "$CONFIRM" -eq 0 ]]; then
  echo "没有启用自启。必须同时带 --confirm-other-off，表示另一台已经 bash scripts/autostart.sh off。" >&2
  echo "同一时间只允许一台 Gateway 自启。请用 bash scripts/autostart.sh on --confirm-other-off。" >&2
  exit 2
fi

load_ibc_env "${ROOT}/ibc.env"
load_machine_env
SUPPORT="$(support_dir)"
START="${ROOT}/scripts/start.sh"
TEMPLATE="${ROOT}/launchd/${IBC_LAUNCHD_LABEL}.plist.template"
DEST="${HOME}/Library/LaunchAgents/${IBC_LAUNCHD_LABEL}.plist"
MACHINE_ID="${IBC_MACHINE_ID:-unset}"

if [[ ! -f "$TEMPLATE" ]]; then
  echo "找不到 ${TEMPLATE}" >&2
  exit 1
fi
if [[ ! -x "$START" ]]; then
  echo "找不到可执行的 ${START}" >&2
  exit 1
fi

case "$START$SUPPORT" in
  *'&'*|*'<'*|*'>'*)
    echo "路径里有 XML 特殊字符，不能写入 plist。" >&2
    exit 1
    ;;
esac

PY="$(find_python)"
tmp="$(mktemp)"
"$PY" - "$TEMPLATE" "$START" "$SUPPORT" "$tmp" "$MACHINE_ID" << 'PY'
import pathlib, sys
template, script, support, dest, machine = sys.argv[1:]
text = pathlib.Path(template).read_text(encoding="utf-8")
for token in ("__START_SCRIPT__", "__SUPPORT_DIR__", "__MACHINE_ID__"):
    if token not in text:
        raise SystemExit(f"plist 模板缺少 {token}")
text = (
    text.replace("__START_SCRIPT__", script)
    .replace("__SUPPORT_DIR__", support)
    .replace("__MACHINE_ID__", machine)
)
pathlib.Path(dest).write_text(text, encoding="utf-8")
PY

if [[ "$DRY" -eq 1 ]]; then
  if [[ "$ENABLE" -eq 1 ]] || autostart_is_on; then
    echo "本机自动启动为开。同一 IBKR 账户不要在另一台同时开。"
  else
    echo "本机自动启动为关。plist 可以装上，但不会登录。启用用 bash scripts/autostart.sh on --confirm-other-off"
  fi
  echo "将写入 ${DEST}："
  cat "$tmp"
  rm -f "$tmp"
  exit 0
fi

if ! refuse_ephemeral_worktree_root "$ROOT"; then
  rm -f "$tmp"
  exit 1
fi

if [[ "$(uname -s)" != "Darwin" ]]; then
  rm -f "$tmp"
  echo "不是 macOS，不能加载 launchd。" >&2
  exit 1
fi

if ! keychain_has "$IBC_KEYCHAIN_USER_ACCOUNT" || ! keychain_has "$IBC_KEYCHAIN_PASSWORD_ACCOUNT"; then
  rm -f "$tmp"
  echo "钥匙串里还没有 ${IBC_KEYCHAIN_SERVICE} 的用户名和密码。先运行 bash scripts/set-credentials.sh" >&2
  exit 1
fi

mkdir -p "${SUPPORT}/logs" "${HOME}/Library/LaunchAgents"
cp "$tmp" "$DEST"
rm -f "$tmp"
chmod 644 "$DEST"

if [[ "$ENABLE" -eq 1 ]]; then
  write_autostart on
fi

if ! autostart_is_on; then
  if [[ ! -f "$(autostart_file)" ]]; then
    write_autostart off
  fi
  launchd_unload
  echo "已写入 ${DEST}，自动启动保持关闭，没有登录 IBKR。"
  echo "Mac mini 和 MacBook 都用这一份 plist 模板，路径按本机用户展开。同一账户不要两台同时开。"
  warn_same_account_conflict
  exit 0
fi

launchd_unload
launchctl bootstrap "gui/$(id -u)" "$DEST"
launchctl enable "gui/$(id -u)/${IBC_LAUNCHD_LABEL}"
echo "已加载 ${DEST}（RunAtLoad + KeepAlive，退出后至少隔 30 秒再拉）。只在已登录的图形会话里运行。"
warn_same_account_conflict
