#!/usr/bin/env bash
set -euo pipefail

# 启动本机 MLX Qwen3-ASR 语音转写服务（仅监听 127.0.0.1:18081）
BASE_DIR="${IBKR_LOCAL_AI_HOME:-$HOME/.local/share/ibkr-local-ai}"
VENV_PY="${IBKR_LOCAL_STT_PY:-$BASE_DIR/stt-venv/bin/python}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVER_PY="$SCRIPT_DIR/local_stt_server.py"

# shellcheck source=_local_ai_key.sh
source "$SCRIPT_DIR/_local_ai_key.sh"
ensure_local_ai_key 0

export IBKR_LOCAL_AI_HOME="$BASE_DIR"
export IBKR_LOCAL_AI_KEY_FILE="$KEY_FILE"
export IBKR_LOCAL_STT_HOST="127.0.0.1"
export IBKR_LOCAL_STT_PORT="${IBKR_LOCAL_STT_PORT:-18081}"
export IBKR_LOCAL_STT_KWS_ONLY="${IBKR_LOCAL_STT_KWS_ONLY:-1}"
export IBKR_LOCAL_STT_MODEL="${IBKR_LOCAL_STT_MODEL:-$BASE_DIR/models/qwen3-asr-1.7b-4bit}"

if [[ ! -x "$VENV_PY" ]]; then
  echo "未找到本地 STT 虚拟环境：$VENV_PY" >&2
  exit 1
fi

exec "$VENV_PY" "$SERVER_PY"
