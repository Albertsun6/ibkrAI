#!/usr/bin/env bash
# 独立纸盘启动脚本（8788 / IB Gateway 4002 / ~/.ibkr-engine-paper），与 8787 实盘完全物理隔离。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT"

PY_BIN="$ROOT/.venv/bin/python"
if [[ ! -x "$PY_BIN" ]]; then
  COMMON_GIT="$(git -C "$ROOT" rev-parse --git-common-dir 2>/dev/null || true)"
  MAIN_VENV=""
  if [[ -n "$COMMON_GIT" ]]; then
    MAIN_ROOT="$(cd "$ROOT" && cd "$COMMON_GIT/.." && pwd)"
    MAIN_VENV="$MAIN_ROOT/restart/engine/.venv/bin/python"
  fi
  if [[ -n "$MAIN_VENV" && -x "$MAIN_VENV" ]]; then
    PY_BIN="$MAIN_VENV"
  elif [[ -x "$HOME/code/ibkrAI/restart/engine/.venv/bin/python" ]]; then
    PY_BIN="$HOME/code/ibkrAI/restart/engine/.venv/bin/python"
  else
    echo "未找到虚拟环境 Python，请先运行 bash scripts/install.sh" >&2
    exit 1
  fi
fi

export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export IBKR_ENGINE_LOAD_DOTENV=0
export IBKR_ENGINE_DISABLE_KEYCHAIN=1
export IBKR_ENGINE_ALLOW_MISSING_TOKENS=1
export IBKR_ENGINE_PANEL_AUTH="token"

export IBKR_ENGINE_ACCOUNT_MODE="paper"
export IBKR_ENGINE_IB_HOST="127.0.0.1"
export IBKR_ENGINE_IB_PORT="${IBKR_ENGINE_IB_PORT:-4002}"
export IBKR_ENGINE_IB_TERMINAL="${IBKR_ENGINE_IB_TERMINAL:-ibgateway}"
export IBKR_ENGINE_IB_CLIENT_ID="${IBKR_ENGINE_IB_CLIENT_ID:-72}"
export IBKR_ENGINE_MASTER_CLIENT_ID="${IBKR_ENGINE_MASTER_CLIENT_ID:-72}"

export IBKR_ENGINE_PANEL_HOST="127.0.0.1"
export IBKR_ENGINE_PANEL_PORT="${IBKR_ENGINE_PANEL_PORT:-8788}"
export IBKR_ENGINE_DATA_DIR="${IBKR_ENGINE_DATA_DIR:-$HOME/.ibkr-engine-paper}"

export IBKR_ENGINE_TRADING_ENABLED="${IBKR_ENGINE_TRADING_ENABLED:-true}"
export IBKR_ENGINE_PAPER_ALLOW_NON_LIVE_QUOTE="${IBKR_ENGINE_PAPER_ALLOW_NON_LIVE_QUOTE:-1}"

export IBKR_ENGINE_GROKBOT_WEBHOOK_URL=""
export IBKR_ENGINE_GROKBOT_WEBHOOK_KEY=""
export IBKR_ENGINE_FLEX_QUERY_ID=""
export IBKR_ENGINE_FLEX_TOKEN=""

mkdir -p "$IBKR_ENGINE_DATA_DIR"
exec "$PY_BIN" -m ibkr_engine "$@"
