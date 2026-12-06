#!/usr/bin/env bash
# 峰哥在自己的 Mac mini 上执行。需要管理员权限：
#   sudo bash scripts/macos-power.sh
# 先看会改什么、不真正改：
#   sudo bash scripts/macos-power.sh --dry-run
#
# 目的（已确认）：机器不睡觉、断电后来电自动开机、系统更新改成手动装。
# 每条命令旁边写了它做什么。

set -euo pipefail

DRY_RUN=0
if [[ "${1:-}" == "--dry-run" || "${1:-}" == "-n" ]]; then
  DRY_RUN=1
fi

if [[ $DRY_RUN -eq 0 && $EUID -ne 0 ]]; then
  echo "真正改系统设置需要 sudo。先看命令请加 --dry-run。" >&2
  exit 1
fi

run() {
  # 打印即将执行的命令；dry-run 时到此为止。
  printf '+ %s\n' "$*"
  if [[ $DRY_RUN -eq 0 ]]; then
    "$@"
  fi
}

echo "=== Mac mini 常开设置 ==="
if [[ $DRY_RUN -eq 1 ]]; then
  echo "（演练模式，不会改系统）"
fi

# pmset：电源管理。-a 表示电池和电源适配器都生效。
# sleep 0 = 系统不进入睡眠，定时脚本和 IB Gateway 不会被系统挂起。
run pmset -a sleep 0

# displaysleep：只关显示器，机器继续跑。10 分钟够用，也可改成 0。
run pmset -a displaysleep 10

# disksleep 0 = 硬盘不自旋停。避免半夜检查时先醒来再转盘。
run pmset -a disksleep 0

# womp 1 = 网线来电唤醒（有线网络时有用）。不是必须，开着无妨。
run pmset -a womp 1

# autorestart 1 = 停电后来电自动开机。这是断电恢复的关键一项。
run pmset -a autorestart 1

# powernap 0 = 关掉 Power Nap，避免「睡一会儿又醒」的混乱状态。
run pmset -a powernap 0

# standby 0 / autopoweroff 0 = 关掉长时间闲置后的深度待机和自动关机。
run pmset -a standby 0
run pmset -a autopoweroff 0

# hibernatemode 0 = 不写休眠镜像，减少异常唤醒。常开机器用这个更干脆。
run pmset -a hibernatemode 0

# tcpkeepalive 0 = 减少网络保活把机器从浅睡眠拉起来（睡眠已关，一并关掉以免干扰）。
run pmset -a tcpkeepalive 0

# softwareupdate --schedule off = 系统更新改成您自己挑时间装，避免半夜自动重启把 IB Gateway 踢掉。
# 较新的 macOS 仍可能显示「由系统设置管理」；下面 defaults 再关自动下载和自动装。
run softwareupdate --schedule off

# 关闭自动下载更新。
run defaults write /Library/Preferences/com.apple.SoftwareUpdate AutomaticDownload -bool false

# 关闭自动安装 macOS 更新。
run defaults write /Library/Preferences/com.apple.SoftwareUpdate AutomaticallyInstallMacOSUpdates -bool false

# 关闭 App Store 自动更新。
run defaults write /Library/Preferences/com.apple.commerce AutoUpdate -bool false

# 关掉「下载后自动安装关键安全更新」，避免无人值守时重启。安全补丁请您手动装。
run defaults write /Library/Preferences/com.apple.SoftwareUpdate CriticalUpdateInstall -bool false

echo
echo "当前电源相关设置："
pmset -g custom || true
echo
echo "做完后请在「系统设置 → 电池 / 能源」里看一眼：睡眠应为永不，启动后自动开机应打开。"
echo "系统更新请之后由您自己打开「软件更新」安装。"
