#!/usr/bin/env bash
# 把 LaunchAgent 装到 ~/Library/LaunchAgents。不要 sudo。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="com.fengge.ibkr-engine"
DEST="${HOME}/Library/LaunchAgents/${LABEL}.plist"
TEMPLATE="${ROOT}/deploy/launchd/${LABEL}.plist.template"
DRY=0
[[ "${1:-}" == "--dry-run" ]] && DRY=1

if [[ ! -f "$TEMPLATE" ]]; then
  echo "找不到 $TEMPLATE" >&2
  exit 1
fi

tmp="$(mktemp)"
sed "s#__ENGINE_HOME__#${ROOT}#g" "$TEMPLATE" > "$tmp"

if [[ $DRY -eq 1 ]]; then
  echo "将写入 ${DEST}："
  cat "$tmp"
  rm -f "$tmp"
  exit 0
fi

mkdir -p "${ROOT}/data/logs" "${HOME}/Library/LaunchAgents"
cp "$tmp" "$DEST"
rm -f "$tmp"
launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$DEST"
launchctl enable "gui/$(id -u)/${LABEL}"
echo "已加载 ${DEST}（RunAtLoad + KeepAlive，崩溃 10 秒内重拉）"
