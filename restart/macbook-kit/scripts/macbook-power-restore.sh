#!/usr/bin/env bash
# 恢复 macbook-power.sh 改之前的电源 / 更新设置。
#   sudo bash ~/ai-stock/scripts/macbook-power-restore.sh --dry-run
#   sudo bash ~/ai-stock/scripts/macbook-power-restore.sh [备份文件]   默认 ~/ai-stock/backup/power-latest.env
# 测试用环境变量：FENGGE_PMSET、FENGGE_DEFAULTS、FENGGE_ROOT、FENGGE_TEST_EUID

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
SU_PREF="/Library/Preferences/com.apple.SoftwareUpdate"
COMMERCE_PREF="/Library/Preferences/com.apple.commerce"

DRY_RUN=0
BACKUP="${ROOT}/backup/power-latest.env"
for arg in "$@"; do
  case "$arg" in
    --dry-run|-n) DRY_RUN=1 ;;
    -*) echo "未知参数：$arg" >&2; exit 2 ;;
    *) BACKUP="$arg" ;;
  esac
done

if [[ $DRY_RUN -eq 0 && "$EUID_EFF" -ne 0 ]]; then
  echo "恢复系统设置需要 sudo。先看命令请加 --dry-run。" >&2
  exit 1
fi
if [[ ! -f "$BACKUP" ]]; then
  echo "找不到备份文件 $BACKUP" >&2
  exit 1
fi

run() {
  printf '+ %s\n' "$*"
  if [[ $DRY_RUN -eq 0 ]]; then
    "$@"
  fi
}

# 只按 KEY=VALUE 读取已知键，不 source 文件（避免执行任意内容）。
get() {
  awk -F= -v k="$1" '$1==k {print $2; exit}' "$BACKUP"
}
is_num() { [[ "$1" =~ ^[0-9]+$ ]]; }

echo "=== 按 $BACKUP 恢复 ==="
[[ $DRY_RUN -eq 1 ]] && echo "（演练模式，不改系统）"

for pair in "b:BATT" "c:AC"; do
  flag="${pair%%:*}"; prefix="${pair##*:}"
  for key in sleep disksleep; do
    v="$(get "${prefix}_${key}")"
    if is_num "$v"; then
      run "$PMSET" "-${flag}" "$key" "$v"
    else
      echo "跳过 ${prefix} ${key}：备份里没有有效值"
    fi
  done
done

ar="$(get AC_autorestart)"
if is_num "$ar"; then
  run "$PMSET" -a autorestart "$ar"
else
  echo "跳过 autorestart：原来就没有这一项（或本机不支持）"
fi

restore_default() {
  local domain="$1" key="$2" v="$3"
  case "$v" in
    unset) run "$DEFAULTS" delete "$domain" "$key" || true ;;
    1|true|YES) run "$DEFAULTS" write "$domain" "$key" -bool true ;;
    0|false|NO) run "$DEFAULTS" write "$domain" "$key" -bool false ;;
    *) echo "跳过 ${domain} ${key}：备份值「${v}」无法识别，请手动检查" ;;
  esac
}
restore_default "$SU_PREF" AutomaticDownload "$(get SU_AutomaticDownload)"
restore_default "$SU_PREF" AutomaticallyInstallMacOSUpdates "$(get SU_AutomaticallyInstallMacOSUpdates)"
restore_default "$SU_PREF" CriticalUpdateInstall "$(get SU_CriticalUpdateInstall)"
restore_default "$COMMERCE_PREF" AutoUpdate "$(get COMMERCE_AutoUpdate)"

echo
echo "已恢复。系统设置 → 通用 → 软件更新 → 自动更新 ⓘ 里的开关请按需要手动改回。"
