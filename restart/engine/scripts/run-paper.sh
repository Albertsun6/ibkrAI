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
PAPER_DATA_DIR="$HOME/.ibkr-engine-paper"
LIVE_DATA_DIR="$(cd "$ROOT" && pwd -P)/data"
# 强制覆盖外部继承的数据/日志目录，防止模拟盘误打开实盘库。
export IBKR_ENGINE_DATA_DIR="$PAPER_DATA_DIR"
unset IBKR_ENGINE_LOG_DIR

export IBKR_ENGINE_TRADING_ENABLED="${IBKR_ENGINE_TRADING_ENABLED:-true}"
export IBKR_ENGINE_PAPER_ALLOW_NON_LIVE_QUOTE="${IBKR_ENGINE_PAPER_ALLOW_NON_LIVE_QUOTE:-1}"

export IBKR_ENGINE_GROKBOT_WEBHOOK_URL=""
export IBKR_ENGINE_GROKBOT_WEBHOOK_KEY=""
# paper 模式已在代码层硬禁用 Flex（跳过 Keychain flex-token 解析与自动/手动拉取）；以下置空为防御性兜底。
export IBKR_ENGINE_FLEX_QUERY_ID=""
export IBKR_ENGINE_FLEX_TRADE_CONFIRM_QUERY_ID=""
export IBKR_ENGINE_FLEX_TOKEN=""

HAS_DATA_DIR=0
CLI_DATA_DIR=""
EXPECT_DATA_DIR=0
for arg in "$@"; do
  if [[ "$EXPECT_DATA_DIR" -eq 1 ]]; then
    CLI_DATA_DIR="$arg"
    EXPECT_DATA_DIR=0
    continue
  fi
  case "$arg" in
    --data-dir)
      HAS_DATA_DIR=1
      EXPECT_DATA_DIR=1
      ;;
    --data-dir=*)
      HAS_DATA_DIR=1
      CLI_DATA_DIR="${arg#--data-dir=}"
      ;;
  esac
done

TARGET_DATA_DIR="${CLI_DATA_DIR:-$PAPER_DATA_DIR}"
mkdir -p "$TARGET_DATA_DIR"
TARGET_DATA_DIR_REAL="$(cd "$TARGET_DATA_DIR" && pwd -P)"
if [[ "$TARGET_DATA_DIR_REAL" == "$LIVE_DATA_DIR" ]]; then
  echo "拒绝启动：模拟盘 --data-dir 不能指向实盘数据目录 $LIVE_DATA_DIR" >&2
  exit 2
fi

if [[ "${IBKR_ENGINE_RUN_PAPER_DRY_RUN:-0}" == "1" ]]; then
  printf 'IBKR_ENGINE_DATA_DIR=%s\nIBKR_ENGINE_LOG_DIR=%s\nTARGET_DATA_DIR=%s\n' \
    "$IBKR_ENGINE_DATA_DIR" "${IBKR_ENGINE_LOG_DIR:-}" "$TARGET_DATA_DIR_REAL"
  exit 0
fi

if [[ -t 1 ]]; then echo "提醒：关掉这个终端窗口，模拟盘合天就停了；已经在跑的自动交易还会继续，但页面打不开。" >&2; fi

# 不使用可能为空的 Bash 数组（避免 macOS Bash 3.2 在 set -u 下展开空数组报错）。
if [[ "$HAS_DATA_DIR" -eq 0 ]]; then
  exec "$PY_BIN" -m ibkr_engine --data-dir "$PAPER_DATA_DIR" "$@"
fi
exec "$PY_BIN" -m ibkr_engine "$@"
