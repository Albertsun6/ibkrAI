#!/bin/bash
# 合天 Mac 版安装。双击，或者在「终端」里运行都可以；已经装过就是升级。
# 只写 ~/Library/Application Support/Hetian 和一个开机自启动文件。不要管理员密码，不动系统自带的 Python。
# 中途断了，再运行一遍就能接着装好。
set -u

SOURCE_DEFAULT=""
SOURCE="${HETIAN_SOURCE:-$SOURCE_DEFAULT}"
BASE="$HOME/Library/Application Support/Hetian"
HERE=""
[ -n "${BASH_SOURCE[0]:-}" ] && HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

finish() {
  # 双击打开的窗口装完会停在这里，让人看得到结果。
  case "${BASH_SOURCE[0]:-}" in *.command) [ -t 0 ] && { echo; read -r -p "按回车键关闭。" _; } ;; esac
  exit "$1"
}
fail() { printf '\n没有装成：%s\n' "$1"; finish 1; }

main() {
  echo "合天 安装"
  echo
  [ "$(uname -s)" = "Darwin" ] || fail "这个安装包只能用在 Mac 上。"
  [ "$(id -u)" != "0" ] || fail "请不要用 sudo，直接运行就行。"
  local major arch
  major="$(sw_vers -productVersion | cut -d. -f1)"
  [ "$major" -ge 12 ] || fail "需要 macOS 12 或更新的系统，这台是 $(sw_vers -productVersion)。"
  arch="$(uname -m)"
  [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ] && arch="arm64"

  mkdir -p "$BASE/program/versions" "$BASE/program/downloads" || fail "建不了文件夹 $BASE，请检查磁盘空间。"
  chmod 700 "$BASE"
  # 同时开了两个安装窗口时，只让一个往下走。
  exec 9>"$BASE/program/install.lock"
  /usr/bin/lockf -s -t 0 9 2>/dev/null
  [ $? -ne 75 ] || fail "另一个安装窗口正在运行，请等它结束。"

  local free
  free="$(df -k "$BASE" | awk 'NR==2 {print $4}')"
  [ "$free" -ge 1048576 ] || fail "磁盘空间不够，请先清理出 1 GB 以上。"

  local list="" folder="" from_net=0
  for folder in "$HERE/程序文件" "$HERE"; do
    [ -n "$HERE" ] && [ -f "$folder/latest.json" ] && { list="$folder/latest.json"; break; }
  done
  if [ -z "$list" ]; then
    [ -n "$SOURCE" ] || fail "旁边找不到「程序文件」文件夹。请把整个压缩包解开，再双击里面的「安装合天」。"
    case "$SOURCE" in https://*/) ;; http://127.0.0.1:*/) ;; *) fail "下载地址要以 https:// 开头、以 / 结尾。" ;; esac
    from_net=1
    list="$BASE/program/downloads/latest.json"
    echo "· 正在查找最新版本"
    curl -fsSL --proto '=https,http' --proto-redir '=https' --connect-timeout 15 -o "$list" "${SOURCE}latest.json" || fail "连不上下载地址。请检查网络，然后再运行一次。"
  fi

  local release name sha
  release="$(field "$list" id)"
  name="$(field "$list" "files.$arch.name")"
  sha="$(field "$list" "files.$arch.sha256")"
  [ -n "$release" ] || fail "安装包不完整，请重新下载。"
  [ -n "$name" ] && [ -n "$sha" ] || fail "这个安装包不支持这台 Mac 的芯片（$arch）。"
  case "$release$name" in */* | *..*) fail "安装包不完整，请重新下载。" ;; esac

  local package="$folder/$name"
  if [ "$from_net" = 1 ]; then
    package="$BASE/program/downloads/$name"
    if ! matches "$package" "$sha"; then
      echo "· 正在下载，约 30 MB"
      curl -fL --progress-bar --proto '=https,http' --proto-redir '=https' --connect-timeout 15 -C - -o "$package.part" "$SOURCE$name" ||
        fail "下载中断了。请检查网络，然后再运行一次，会接着下载。"
      matches "$package.part" "$sha" || { rm -f "$package.part"; fail "下载的文件和发布的不一致，已删掉。请再运行一次。"; }
      mv -f "$package.part" "$package"
    fi
  fi
  [ -f "$package" ] || fail "安装包不完整：缺少 $name。请重新解开压缩包。"
  matches "$package" "$sha" || fail "安装包已经损坏，请重新下载。"

  local dest="$BASE/program/versions/$release" staging="$BASE/program/versions/.unpack-$release"
  if ! ready "$dest"; then
    echo "· 正在解开程序"
    rm -rf "$staging" "$dest"
    mkdir -p "$staging"
    tar -xzf "$package" -C "$staging" || fail "解不开安装包，请检查磁盘空间后再运行一次。"
    # 校验值已经对上。去掉「从网上下载」的标记，否则系统会逐个拦下里面的文件。
    xattr -dr com.apple.quarantine "$staging" 2>/dev/null
    echo "· 正在检查"
    ready "$staging/$release" || fail "程序在这台 Mac 上打不开。请把系统版本 $(sw_vers -productVersion) 、芯片 $arch 和这个文件发给给你安装包的人：$BASE/program/check.log"
    mv "$staging/$release" "$dest" || fail "写不进 $BASE，请检查磁盘空间。"
  fi
  rm -rf "$staging"
  [ "$from_net" = 1 ] && rm -f "$package"

  "$dest/python/bin/python3" -I -m ibkr_engine.packaged.installer --base "$BASE" ${SOURCE:+--source "$SOURCE"} 9>&-
  finish $?
}

field() { plutil -extract "$2" raw -o - "$1" 2>/dev/null; }
matches() { [ -f "$1" ] && [ "$(shasum -a 256 "$1" | cut -d' ' -f1)" = "$2" ]; }
ready() { [ -x "$1/python/bin/python3" ] && "$1/python/bin/python3" -I -m ibkr_engine.packaged.boot --check "$release" >"$BASE/program/check.log" 2>&1; }

main "$@"
