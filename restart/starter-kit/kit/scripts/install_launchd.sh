#!/usr/bin/env bash
# 把 launchd 定时任务装到当前用户。峰哥自己在 Mac mini 上跑：
#   bash scripts/install_launchd.sh
# 卸掉：
#   bash scripts/install_launchd.sh --unload

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${ROOT}/.venv/bin/python"
if [[ ! -x "$PY" ]]; then
  PY="$(command -v python3)"
fi
LAUNCH_DIR="${HOME}/Library/LaunchAgents"
mkdir -p "$LAUNCH_DIR"

JOBS=(overnight preopen premarket macro postopen increment web)

unload() {
  local job="$1"
  local label="com.fengge.${job}"
  local dest="${LAUNCH_DIR}/${label}.plist"
  launchctl bootout "gui/$(id -u)/${label}" 2>/dev/null || true
  rm -f "$dest"
}

write_plist() {
  local job="$1"
  local label="com.fengge.${job}"
  local dest="${LAUNCH_DIR}/${label}.plist"
  local src="${ROOT}/launchd/${label}.plist"
  python3 - "$src" "$dest" "$ROOT" "$PY" <<'PY'
import pathlib, sys
src, dest, root, py = sys.argv[1:5]
text = pathlib.Path(src).read_text(encoding="utf-8")
text = text.replace("__PROJECT_ROOT__", root).replace("__PYTHON__", py)
pathlib.Path(dest).write_text(text, encoding="utf-8")
print(dest)
PY
  launchctl bootout "gui/$(id -u)/${label}" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$dest"
  echo "已装 ${label}"
}

if [[ "${1:-}" == "--unload" ]]; then
  for job in "${JOBS[@]}"; do
    unload "$job"
  done
  echo "已卸掉全部 fengge launchd 任务"
  exit 0
fi

for job in "${JOBS[@]}"; do
  write_plist "$job"
done

echo
echo "已按美东时间对齐。夏令时结束后香港钟点自动晚一小时，plist 里写了两套香港钟点，脚本会再核对美东时间，避免冬夏各跑一次。"
echo "网页 KeepAlive 已装，复核倒计时结束后的发单由网页进程完成。"
