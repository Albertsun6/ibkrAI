#!/usr/bin/env bash
set -euo pipefail

# 启动本机固定意图槽位 llama-server（与 18080 长对话物理隔离，监听 127.0.0.1:18082）
BASE_DIR="${IBKR_LOCAL_AI_HOME:-$HOME/.local/share/ibkr-local-ai}"
MODEL_PATH="${1:-${IBKR_LOCAL_INTENT_MODEL_PATH:-$BASE_DIR/models/Qwen3.5-4B-Q4_K_M.gguf}}"
HOST="127.0.0.1"
PORT="${IBKR_LOCAL_INTENT_PORT:-18082}"
CTX_SIZE="${IBKR_LOCAL_INTENT_CTX:-2048}"
KEY_FILE="${IBKR_LOCAL_AI_KEY_FILE:-$BASE_DIR/local_ai.key}"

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

if [[ ! -f "$MODEL_PATH" ]]; then
  echo "未找到固定意图模型文件：$MODEL_PATH" >&2
  exit 1
fi

AUTH_ARGS=()
if [[ -f "$KEY_FILE" ]]; then
  AUTH_ARGS+=(--api-key-file "$KEY_FILE")
fi

EXTRA_ARGS=()
if "$LLAMA_BIN" --help 2>/dev/null | grep -q -- '--reasoning-budget'; then
  EXTRA_ARGS+=(--reasoning off --reasoning-budget 0)
elif "$LLAMA_BIN" --help 2>/dev/null | grep -q -- '--reasoning'; then
  EXTRA_ARGS+=(--reasoning off)
fi

exec "$LLAMA_BIN" \
  -m "$MODEL_PATH" \
  --host "$HOST" \
  --port "$PORT" \
  --ctx-size "$CTX_SIZE" \
  -np 1 \
  -ngl 99 \
  --temp 0.0 \
  --jinja \
  "${AUTH_ARGS[@]}" \
  "${EXTRA_ARGS[@]}"
