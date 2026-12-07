#!/usr/bin/env bash
# 峰哥 MacBook 常开设置（等批准后才在 Mac 上执行）。需要管理员权限：
#   sudo bash ~/ai-stock/scripts/macbook-power.sh --dry-run   只看会做什么，不改任何东西
#   sudo bash ~/ai-stock/scripts/macbook-power.sh             真正执行
# 恢复原设置：sudo bash ~/ai-stock/scripts/macbook-power-restore.sh
#
# 做的事（已批准）：
#   1. 先把 `pmset -g custom` 原样备份到 ~/ai-stock/backup/，并记下要改的几项原值（供恢复脚本用）
#   2. 接电和电池都设不睡眠：sleep 0、disksleep 0（显示器照常睡，不动 displaysleep）
#   3. `pmset -g cap` 里有 autorestart 才设 autorestart 1；没有就跳过并打印说明
#   4. 系统更新改手动：能用 defaults 写的写进来；需要在「系统设置」里手点的最后打印出来
# 不做的事：不改 hibernatemode / standby / powernap / tcpkeepalive（那是台式机方案，笔记本不动）。
#
# 测试用环境变量（只在 box 上的 pytest 用）：FENGGE_PMSET、FENGGE_DEFAULTS、FENGGE_ROOT、FENGGE_TEST_EUID

set -euo pipefail

PMSET="${FENGGE_PMSET:-/usr/bin/pmset}"
DEFAULTS="${FENGGE_DEFAULTS:-/usr/bin/defaults}"
EUID_EFF="${FENGGE_TEST_EUID:-$EUID}"
if [[ -n "${FENGGE_ROOT:-}" ]]; then
  ROOT="$FENGGE_ROOT"
elif [[ -n "${SUDO_USER:-}" ]]; then
  ROOT="/Users/${SUDO_USER}/ai-stock"
else
  ROOT="${HOME}/ai-stock"
fi
BACKUP_DIR="${ROOT}/backup"
SU_PREF="/Library/Preferences/com.apple.SoftwareUpdate"
COMMERCE_PREF="/Library/Preferences/com.apple.commerce"

DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --dry-run|-n) DRY_RUN=1 ;;
    *) echo "未知参数：$arg" >&2; exit 2 ;;
  esac
done

if [[ $DRY_RUN -eq 0 && "$EUID_EFF" -ne 0 ]]; then
  echo "真正改系统设置需要 sudo。先看命令请加 --dry-run。" >&2
  exit 1
fi

run() {
  printf '+ %s\n' "$*"
  if [[ $DRY_RUN -eq 0 ]]; then
    "$@"
  fi
}

# 从 `pmset -g custom` 里取某个电源下某一项的值；取不到输出空串。
# $1 = 原始输出  $2 = Battery|AC  $3 = 项名
pmset_value() {
  printf '%s\n' "$1" | awk -v want="$2" -v key="$3" '
    /^Battery Power:/ {sec="Battery"; next}
    /^AC Power:/      {sec="AC"; next}
    /^[A-Za-z].*:$/   {sec=""; next}
    sec==want && $1==key {print $2; exit}'
}

defaults_value() {
  local v
  if v="$("$DEFAULTS" read "$1" "$2" 2>/dev/null)"; then
    printf '%s' "$v"
  else
    printf 'unset'
  fi
}

echo "=== MacBook 常开设置 ==="
[[ $DRY_RUN -eq 1 ]] && echo "（演练模式：只读取、只打印，不写备份、不改系统）"

if [[ ! -d "$ROOT" ]]; then
  echo "找不到 ${ROOT}：请先装好 ~/ai-stock 再跑本脚本（备份要放在 ~/ai-stock/backup/）。" >&2
  exit 1
fi
if [[ ! -x "$PMSET" ]]; then
  echo "找不到 ${PMSET}（这不是 macOS？）。" >&2
  exit 1
fi

CUSTOM="$("$PMSET" -g custom)"
CAP="$("$PMSET" -g cap 2>/dev/null || true)"
TS="$(date +%Y%m%d-%H%M%S)"

# ---- 1. 备份 ----
RAW="${BACKUP_DIR}/pmset-custom-${TS}.txt"
ENVF="${BACKUP_DIR}/power-${TS}.env"
LATEST="${BACKUP_DIR}/power-latest.env"
ENV_CONTENT="# macbook-power.sh 备份 ${TS}；恢复脚本读取本文件。unset = 原来没设过
BATT_sleep=$(pmset_value "$CUSTOM" Battery sleep)
BATT_disksleep=$(pmset_value "$CUSTOM" Battery disksleep)
AC_sleep=$(pmset_value "$CUSTOM" AC sleep)
AC_disksleep=$(pmset_value "$CUSTOM" AC disksleep)
AC_autorestart=$(pmset_value "$CUSTOM" AC autorestart)
BATT_autorestart=$(pmset_value "$CUSTOM" Battery autorestart)
SU_AutomaticDownload=$(defaults_value "$SU_PREF" AutomaticDownload)
SU_AutomaticallyInstallMacOSUpdates=$(defaults_value "$SU_PREF" AutomaticallyInstallMacOSUpdates)
SU_CriticalUpdateInstall=$(defaults_value "$SU_PREF" CriticalUpdateInstall)
COMMERCE_AutoUpdate=$(defaults_value "$COMMERCE_PREF" AutoUpdate)"

echo
echo "--- 1. 备份当前设置到 ${BACKUP_DIR}/ ---"
echo "$ENV_CONTENT"
if [[ $DRY_RUN -eq 0 ]]; then
  mkdir -p "$BACKUP_DIR"
  printf '%s\n' "$CUSTOM" > "$RAW"
  printf '%s\n' "$ENV_CONTENT" > "$ENVF"
  cp "$ENVF" "$LATEST"
  if [[ -n "${SUDO_USER:-}" ]]; then
    chown "$SUDO_USER" "$BACKUP_DIR" "$RAW" "$ENVF" "$LATEST" || true
  fi
  echo "已备份：$RAW"
  echo "        ${ENVF}（恢复脚本默认用 power-latest.env）"
else
  echo "（演练：会写 $RAW 和 ${ENVF}）"
fi

# ---- 2. 不睡眠（接电 + 电池） ----
echo
echo "--- 2. 接电和电池都不睡眠（显示器照常睡）---"
# -a = 电池和电源适配器都生效；sleep 0 = 系统不睡；disksleep 0 = 硬盘不休眠
run "$PMSET" -a sleep 0 disksleep 0

# ---- 3. 断电来电自动开机（有这项能力才设）----
echo
echo "--- 3. 断电来电自动开机 ---"
if printf '%s\n' "$CAP" | grep -qw autorestart; then
  run "$PMSET" -a autorestart 1
else
  echo "跳过：本机 \`pmset -g cap\` 里没有 autorestart（多数 MacBook 不支持断电后自动开机），不设置。"
  echo "      笔记本有电池，短时停电不影响；长时间停电电池耗尽后需要手动开机。"
fi

# ---- 4. 系统更新改手动 ----
echo
echo "--- 4. 系统更新改手动 ---"
run "$DEFAULTS" write "$SU_PREF" AutomaticDownload -bool false
run "$DEFAULTS" write "$SU_PREF" AutomaticallyInstallMacOSUpdates -bool false
run "$DEFAULTS" write "$SU_PREF" CriticalUpdateInstall -bool false
run "$DEFAULTS" write "$COMMERCE_PREF" AutoUpdate -bool false

echo
echo "--- 当前电源设置 ---"
"$PMSET" -g custom || true
cat <<'NOTE'

======== 需要峰哥在 Mac 上手动核对的（脚本改不了或新系统可能不认 defaults）========
1. 系统设置 → 通用 → 软件更新 → 「自动更新」右边的 ⓘ：
   关掉「安装 macOS 更新」「安装来自 App Store 的应用程序更新」「安装安全响应和系统文件」；
   「下载可用的新更新」可以关；「检查更新」可以留着。
2. 系统设置 → 电池 → 选项：打开「使用电源适配器时，防止显示器关闭时自动进入睡眠」（有这一项的话）。
3. 笔记本盖子合上默认会睡眠（除非接外接显示器 + 电源），请开着盖子放。
4. 要恢复原设置：sudo bash ~/ai-stock/scripts/macbook-power-restore.sh
NOTE
