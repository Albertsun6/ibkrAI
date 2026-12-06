#!/usr/bin/env bash
# 安装 / 卸载 launchd 定时任务（只动 ~/Library/LaunchAgents/com.fengge.*.plist）。
#   bash scripts/install_launchd.sh            安装（先 plutil 校验，再 bootstrap）
#   bash scripts/install_launchd.sh --dry-run  只打印要做的事
#   bash scripts/install_launchd.sh --unload   卸掉全部 com.fengge.* 任务
# plist 里是写死的绝对路径 /Users/operator/ai-stock；项目不在这个位置时拒绝安装。

set -euo pipefail

EXPECTED_ROOT="/Users/operator/ai-stock"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LAUNCH_DIR="${HOME}/Library/LaunchAgents"
DRY_RUN=0
MODE="install"
for arg in "$@"; do
  case "$arg" in
    --dry-run|-n) DRY_RUN=1 ;;
    --unload) MODE="unload" ;;
    *) echo "未知参数：$arg" >&2; exit 2 ;;
  esac
done

run() {
  printf '+ %s\n' "$*"
  if [[ $DRY_RUN -eq 0 ]]; then
    "$@"
  fi
}

DOMAIN="gui/$(id -u)"
shopt -s nullglob
PLISTS=("${ROOT}"/launchd/com.fengge.*.plist)

if [[ "$MODE" == "unload" ]]; then
  for installed in "${LAUNCH_DIR}"/com.fengge.*.plist; do
    label="$(basename "$installed" .plist)"
    run launchctl bootout "${DOMAIN}/${label}" || true
    run rm -f "$installed"
  done
  echo "已卸掉全部 com.fengge.* 任务（没有动其他 launchd 任务）"
  exit 0
fi

if [[ "$ROOT" != "$EXPECTED_ROOT" ]]; then
  echo "项目目录是 ${ROOT}，plist 写死的是 ${EXPECTED_ROOT}。" >&2
  if [[ $DRY_RUN -eq 0 ]]; then
    echo "拒绝安装。请把项目放在 ${EXPECTED_ROOT}，或用 scripts/gen_launchd.py --root 重新生成。" >&2
    exit 1
  fi
  echo "（演练模式，继续打印）" >&2
fi

if [[ ${#PLISTS[@]} -eq 0 ]]; then
  echo "launchd/ 下没有 plist" >&2
  exit 1
fi

if command -v plutil >/dev/null 2>&1; then
  for p in "${PLISTS[@]}"; do
    run plutil -lint "$p"
  done
else
  echo "（没有 plutil，跳过 plutil -lint；仓库测试已用 Python plistlib 校验过）"
fi

run mkdir -p "$LAUNCH_DIR" "${ROOT}/data/logs"
for p in "${PLISTS[@]}"; do
  label="$(basename "$p" .plist)"
  dest="${LAUNCH_DIR}/${label}.plist"
  run launchctl bootout "${DOMAIN}/${label}" || true
  run cp "$p" "$dest"
  run chmod 644 "$dest"
  run launchctl bootstrap "$DOMAIN" "$dest"
done
echo
echo "已安装 ${#PLISTS[@]} 个 com.fengge.* 任务。macOS 可能弹出「已添加后台项目」通知，属正常。"
echo "查看：launchctl list | grep com.fengge"
