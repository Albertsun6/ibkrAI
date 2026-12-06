#!/usr/bin/env bash
# 卸 LaunchAgent。不删 data/ 和 .env。
set -euo pipefail
LABEL="com.fengge.ibkr-engine"
DEST="${HOME}/Library/LaunchAgents/${LABEL}.plist"
launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
rm -f "$DEST"
echo "已卸载 ${LABEL}。数据目录未删。"
