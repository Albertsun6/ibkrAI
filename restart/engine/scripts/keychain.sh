#!/usr/bin/env bash
# 在 macOS 钥匙串里读写引擎密钥。不要把值回显到日志文件以外的地方。
#   bash scripts/keychain.sh set panel-token          （接着输入密钥，屏幕上不显示）
#   bash scripts/keychain.sh get panel-token
#   bash scripts/keychain.sh list
set -euo pipefail

PREFIX="ibkr-engine"
ACCOUNT="ibkr-engine"
ENTRIES=(panel-token assistant-token assistant-hmac webhook-secret flex-token grokbot-webhook-url grokbot-webhook-key cursor-api-key finnhub-api-key news-llm-api-key gemini-api-key webhook-url polygon-api-key alpaca-api-key alpaca-api-secret benzinga-api-key)

usage() {
  sed -n '2,6p' "$0"
  exit 2
}

cmd="${1:-}"
name="${2:-}"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "这台机器不是 macOS，没有 security 钥匙串。" >&2
  exit 1
fi

case "$cmd" in
  list)
    for e in "${ENTRIES[@]}"; do
      if security find-generic-password -s "${PREFIX}.${e}" -a "$ACCOUNT" >/dev/null 2>&1; then
        echo "${e}: 已设置"
      else
        echo "${e}: 未设置"
      fi
    done
    ;;
  get)
    [[ -n "$name" ]] || usage
    security find-generic-password -s "${PREFIX}.${name}" -a "$ACCOUNT" -w
    ;;
  set)
    [[ -n "$name" && $# -eq 2 ]] || usage
    # 密钥从键盘或管道读，不放命令行参数：参数会留在历史里，也能被别的程序看到
    read -rsp "${name}：" value; echo
    [[ -n "$value" ]] || { echo "没有输入，什么都没改。" >&2; exit 1; }
    hex="$(printf %s "$value" | xxd -p | tr -d '\n')"
    printf 'add-generic-password -U -s %s -a %s -X %s\n' "${PREFIX}.${name}" "$ACCOUNT" "$hex" | security -i >/dev/null
    [[ "$(security find-generic-password -s "${PREFIX}.${name}" -a "$ACCOUNT" -w)" == "$value" ]] || { echo "没写进去。" >&2; exit 1; }
    echo "已写入 ${PREFIX}.${name}"
    ;;
  *)
    usage
    ;;
esac
