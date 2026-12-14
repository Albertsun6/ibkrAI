#!/usr/bin/env bash
set -euo pipefail

# 启动本机固定意图槽位 llama-server（与 18080 长对话物理隔离，监听 127.0.0.1:18082）
BASE_DIR="${IBKR_LOCAL_AI_HOME:-$HOME/.local/share/ibkr-local-ai}"
MODEL_PATH="${1:-${IBKR_LOCAL_INTENT_MODEL_PATH:-$BASE_DIR/models/Qwen3.5-4B-Q4_K_M.gguf}}"
HOST="127.0.0.1"
PORT="${IBKR_LOCAL_INTENT_PORT:-18082}"
CTX_SIZE="${IBKR_LOCAL_INTENT_CTX:-2048}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=_local_ai_key.sh
source "$SCRIPT_DIR/_local_ai_key.sh"
ensure_local_ai_key 0

LLAMA_BIN="${IBKR_LLAMA_SERVER_BIN:-$(command -v llama-server 2>/dev/null || true)}"
if [[ -z "$LLAMA_BIN" ]]; then
  for cand in /opt/homebrew/bin/llama-server /usr/local/bin/llama-server; do
    if [[ -x "$cand" ]]; then
      LLAMA_BIN="$cand"
      break
    fi
  done
fi

if [[ -z "$LLAMA_BIN" || ! -x "$LLAMA_BIN" ]]; then
  echo "未找到 llama-server，请先通过 brew install llama.cpp 安装。" >&2
  exit 1
fi

if [[ ! -f "$MODEL_PATH" ]]; then
  echo "未找到固定意图模型文件：$MODEL_PATH" >&2
  exit 1
fi

HELP_TEXT="$("$LLAMA_BIN" --help 2>&1 || true)"
for req_flag in --api-key-file --no-webui --no-slots --cors-origins --no-cors-credentials; do
  if ! printf '%s\n' "$HELP_TEXT" | grep -q -- "$req_flag"; then
    echo "安全拦截：当前 llama-server 缺少必需安全参数 ${req_flag}，拒绝降级启动（Fail-Closed）。" >&2
    exit 1
  fi
done

AUTH_ARGS=(
  --api-key-file "$KEY_FILE"
  --no-webui
  --no-slots
  --cors-origins ""
  --no-cors-credentials
)

EXTRA_ARGS=()
if printf '%s\n' "$HELP_TEXT" | grep -q -- '--reasoning-budget'; then
  EXTRA_ARGS+=(--reasoning off --reasoning-budget 0)
elif printf '%s\n' "$HELP_TEXT" | grep -q -- '--reasoning'; then
  EXTRA_ARGS+=(--reasoning off)
fi

PY_BIN="${IBKR_LOCAL_AI_PYTHON:-}"
if [[ -z "$PY_BIN" ]]; then
  for cand in "$BASE_DIR/stt-venv/bin/python" "$SCRIPT_DIR/../.venv/bin/python" "$(command -v python3 2>/dev/null || true)"; do
    if [[ -n "$cand" && -x "$cand" ]]; then
      PY_BIN="$cand"
      break
    fi
  done
fi
if [[ -z "$PY_BIN" || ! -x "$PY_BIN" ]]; then
  echo "安全拦截：未找到可用 Python 解释器以运行 18082 Fail-Closed 鉴权代理。" >&2
  exit 1
fi

exec "$PY_BIN" "$SCRIPT_DIR/local_llm_auth_proxy.py" \
  --host "$HOST" \
  --port "$PORT" \
  -- \
  "$LLAMA_BIN" \
  -m "$MODEL_PATH" \
  --ctx-size "$CTX_SIZE" \
  -np 1 \
  -ngl 99 \
  --temp 0.0 \
  --jinja \
  "${AUTH_ARGS[@]}" \
  "${EXTRA_ARGS[@]}"
