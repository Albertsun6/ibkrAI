#!/usr/bin/env bash
# 卸载（普通用户身份运行）。
#   bash ~/ai-stock/scripts/uninstall.sh --dry-run          只打印
#   bash ~/ai-stock/scripts/uninstall.sh                    只卸 com.fengge.* 定时任务（数据和程序保留）
#   bash ~/ai-stock/scripts/uninstall.sh --remove-claude    另外删掉 ~/.local/bin/claude（仅当是本包装的）
#   bash ~/ai-stock/scripts/uninstall.sh --purge --yes      另外删除整个 ~/ai-stock（含数据库、日志、备份）
# 不碰 IB Gateway、不关峰哥的其他进程、不改 shell 配置、不动 ~/Library/LaunchAgents 里非 com.fengge.* 的文件。

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
EXPECTED_ROOT="${HOME}/ai-stock"
CLAUDE_BIN="${HOME}/.local/bin/claude"
MARKER="${ROOT}/.claude-installed-by-fengge-kit"
DRY_RUN=0; PURGE=0; YES=0; RM_CLAUDE=0
for arg in "$@"; do
  case "$arg" in
    --dry-run|-n) DRY_RUN=1 ;;
    --purge) PURGE=1 ;;
    --yes) YES=1 ;;
    --remove-claude) RM_CLAUDE=1 ;;
    *) echo "未知参数：$arg" >&2; exit 2 ;;
  esac
done

run() {
  printf '+ %s\n' "$*"
  if [[ $DRY_RUN -eq 0 ]]; then
    "$@"
  fi
}

[[ $DRY_RUN -eq 1 ]] && echo "（演练模式：只打印，不执行）"
echo "=== 卸载 com.fengge.* 定时任务 ==="
if [[ $DRY_RUN -eq 1 ]]; then
  bash "${ROOT}/scripts/install_launchd.sh" --unload --dry-run
else
  bash "${ROOT}/scripts/install_launchd.sh" --unload
fi

if [[ $RM_CLAUDE -eq 1 ]]; then
  echo "=== Claude Code ==="
  if [[ -f "$MARKER" ]]; then
    run rm -f "$CLAUDE_BIN"
    run rm -f "$MARKER"
    echo "已删 ${CLAUDE_BIN}。官方安装器留下的 ~/.local/share/claude 和登录信息 ~/.claude 不在本脚本范围，"
    echo "如要彻底删除请按 Anthropic 文档自行处理。"
  else
    echo "${CLAUDE_BIN} 不是本包装的（没有安装标记），不删。"
  fi
fi

if [[ $PURGE -eq 1 ]]; then
  echo "=== 删除 ${ROOT} ==="
  if [[ "$ROOT" != "$EXPECTED_ROOT" ]]; then
    echo "目录不是 ${EXPECTED_ROOT}，为安全起见不删。" >&2
    exit 1
  fi
  if [[ $YES -ne 1 && $DRY_RUN -eq 0 ]]; then
    echo "这会删掉数据库、日志、持仓快照和电源备份。确认请加 --yes 重新运行。" >&2
    exit 1
  fi
  run rm -rf "$ROOT"
fi
echo "卸载完成。"
