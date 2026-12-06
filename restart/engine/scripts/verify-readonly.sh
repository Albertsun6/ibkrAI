#!/usr/bin/env bash
# 在已经打开 Read-Only API 的 MacBook 上对着本机 Gateway 跑几分钟。
# 默认 127.0.0.1:4001、5 分钟、clientId 71。
# 用法：
#   bash scripts/verify-readonly.sh
#   bash scripts/verify-readonly.sh --host 127.0.0.1 --port 4001 --minutes 5 --client-id 71
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [[ -x "$ROOT/.venv/bin/python" ]]; then
  PY="$ROOT/.venv/bin/python"
else
  PY="${PYTHON:-python3}"
fi
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
exec "$PY" "$ROOT/scripts/verify_readonly.py" "$@"
