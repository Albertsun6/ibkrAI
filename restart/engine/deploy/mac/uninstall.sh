#!/bin/bash
# 卸载合天：停掉、取消开机自启动、删掉程序。账本、设置和备份都留着。
set -u
BASE="$HOME/Library/Application Support/Hetian"
LABEL="com.hetian.engine"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ ! -d "$BASE/program" ] && [ ! -f "$PLIST" ]; then
  echo "这台电脑上没有装合天。"
else
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null
  for _ in $(seq 40); do
    launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || break
    sleep 0.5
  done
  rm -f "$PLIST"
  rm -rf "$BASE/program" "$BASE/logs"
  echo "合天已卸载，开机也不会再运行。"
  echo
  echo "你的账本、设置和备份还在："
  echo "  $BASE"
  echo "以后重新安装会接着用。确定不要了，再自己删掉这个文件夹。"
  echo "填过的密钥在「钥匙串访问」里，名字以 hetian. 开头，也可以自己删。"
  rm -f "$BASE/uninstall.sh"
fi
case "$0" in *.command) [ -t 0 ] && { echo; read -r -p "按回车键关闭。" _; } ;; esac
exit 0
