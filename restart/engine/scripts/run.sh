#!/usr/bin/env bash
# 前台跑引擎，方便看日志。正式用请走 launchd。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [[ ! -x .venv/bin/python ]]; then
  echo "先运行 bash scripts/install.sh" >&2
  exit 1
fi
if [[ -t 1 ]]; then echo "提醒：关掉这个终端窗口，合天就停了。要一直开着，请运行 bash scripts/install-launchd.sh" >&2; fi
exec .venv/bin/python -m ibkr_engine "$@"
