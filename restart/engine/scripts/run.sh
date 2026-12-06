#!/usr/bin/env bash
# 前台跑引擎，方便看日志。正式用请走 launchd。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [[ ! -x .venv/bin/python ]]; then
  echo "先运行 bash scripts/install.sh" >&2
  exit 1
fi
exec .venv/bin/python -m ibkr_engine "$@"
