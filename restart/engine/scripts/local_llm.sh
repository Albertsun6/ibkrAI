#!/usr/bin/env bash
set -euo pipefail

# 启动本机 OpenAI 兼容 llama-server（支持工具调用 --jinja，仅监听本机回环 127.0.0.1:18080）。
# 用法：
#   LOCAL_LLM_MODEL_PATH=/path/to/Qwen2.5-14B-Instruct-Q4_K_M.gguf bash restart/engine/scripts/local_llm.sh
# 或：
#   bash restart/engine/scripts/local_llm.sh /path/to/model.gguf

MODEL_PATH="${1:-${LOCAL_LLM_MODEL_PATH:-}}"
HOST="127.0.0.1"  # 没有口令，只许本机用
PORT="${LOCAL_LLM_PORT:-18080}"
CTX_SIZE="${LOCAL_LLM_CTX:-16384}"
NGL="${LOCAL_LLM_NGL:-99}"
REASONING="${LOCAL_LLM_REASONING:-off}"

LLAMA_BIN="$(command -v llama-server 2>/dev/null || true)"
if [[ -z "$LLAMA_BIN" ]]; then
  for cand in /opt/homebrew/bin/llama-server /usr/local/bin/llama-server; do
    if [[ -x "$cand" ]]; then
      LLAMA_BIN="$cand"
      break
    fi
  done
fi

if [[ -z "$LLAMA_BIN" ]]; then
  echo "未找到 llama-server，请先通过 brew install llama.cpp 安装。" >&2
  exit 1
fi

if [[ -z "$MODEL_PATH" || ! -f "$MODEL_PATH" ]]; then
  echo "请指定本地 .gguf 模型文件路径：" >&2
  echo "  LOCAL_LLM_MODEL_PATH=/path/to/model.gguf bash $0" >&2
  exit 1
fi

EXTRA_ARGS=()
if [[ -n "$REASONING" ]] && "$LLAMA_BIN" --help 2>/dev/null | grep -q -- '--reasoning'; then
  EXTRA_ARGS+=(--reasoning "$REASONING")
fi

exec "$LLAMA_BIN" \
  -m "$MODEL_PATH" \
  --host "$HOST" \
  --port "$PORT" \
  --ctx-size "$CTX_SIZE" \
  -ngl "$NGL" \
  --jinja \
  --no-webui \
  "${EXTRA_ARGS[@]}"
