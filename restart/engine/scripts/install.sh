#!/usr/bin/env bash
# 用普通用户跑。不要 sudo。
#   bash scripts/install.sh --dry-run
#   bash scripts/install.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DRY=0
[[ "${1:-}" == "--dry-run" || "${1:-}" == "-n" ]] && DRY=1

if [[ "${EUID}" -eq 0 ]]; then
  echo "请不要用 sudo 运行。" >&2
  exit 1
fi

run() {
  printf '+ %s\n' "$*"
  if [[ $DRY -eq 0 ]]; then
    "$@"
  fi
}

echo "=== 合天安装（默认模拟盘，下单开关默认关）==="
PY=""
for c in python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1; then
    PY="$c"
    break
  fi
done
if [[ -z "$PY" ]]; then
  echo "需要 Python 3.11+（建议 3.12）。请先安装官方 python.org 或 Xcode CLT 自带的 python3。" >&2
  exit 1
fi
ver="$($PY -c 'import sys; print("%d.%d"%sys.version_info[:2])')"
echo "使用 ${PY} (${ver})"

if [[ "$ver" != 3.11 && "$ver" != 3.12 && "$ver" != 3.13 ]]; then
  echo "Python 版本过低：${ver}，需要 >= 3.11" >&2
  exit 1
fi

if [[ ! -x "${ROOT}/.venv/bin/python" ]]; then
  run "$PY" -m venv "${ROOT}/.venv"
fi
run "${ROOT}/.venv/bin/python" -m pip install -U pip
# 按锁定的版本装，和 GitHub 上测过的一致。ibapi 用仓库自带的官方 10.54.01（PyPI 只有 9.81）。
run "${ROOT}/.venv/bin/python" -m pip install -r "${ROOT}/requirements-dev.lock" "${ROOT}/vendor/ibapi-10.54.01"
run "${ROOT}/.venv/bin/python" -m pip install --no-deps -e "${ROOT}"
run mkdir -p "${ROOT}/data/logs"
if [[ ! -f "${ROOT}/.env" ]]; then
  run cp "${ROOT}/.env.example" "${ROOT}/.env"
  echo "已复制 .env.example → .env。默认模拟盘；要连实盘见 README「个人目录」。"
fi
chmod 600 "${ROOT}/.env" 2>/dev/null || true

echo "--- 跑测试（假 IB 客户端，不连 TWS）---"
if [[ $DRY -eq 0 ]]; then
  (cd "$ROOT" && .venv/bin/python -m pytest -q)
fi

echo
echo "下一步只能由你本人做："
echo "  1. 打开 IB Gateway，用模拟盘账号登录（实盘账号要 2FA）"
echo "  2. Configuration → API → Settings：勾选 Enable ActiveX and Socket Clients"
echo "  3. 必须勾选 Read-Only API（网关第二把锁）"
echo "  4. Socket port：模拟盘 4002（TWS 7497），实盘 4001（TWS 7496）"
echo "  5. 炒股小助：填 ASSISTANT_TOKEN 或 HMAC。面板 tailscale 模式不用面板 token"
echo "  6. bash scripts/install-launchd.sh"
echo "  7. tailscale funnel reset ； tailscale serve --bg 8787"
echo "     步骤见 deploy/tailscale/README.md。不要开 Funnel。"
echo "完成。"
