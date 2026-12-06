#!/usr/bin/env bash
# 峰哥在 Mac mini 上用普通用户跑。不要 sudo。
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

echo "=== 合天安装（部署目标：真实 / LIVE，下单开关默认关；代码默认仍是 paper）==="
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
# 官方 10.50.02 的 Python 客户端。先装它，避免后面的步骤从 PyPI 拉回 9.81。
run "${ROOT}/.venv/bin/python" -m pip install --upgrade "${ROOT}/vendor/ibapi-10.50.02"
run "${ROOT}/.venv/bin/python" -m pip install -e "${ROOT}[dev]"
run mkdir -p "${ROOT}/data/logs"
if [[ ! -f "${ROOT}/.env" ]]; then
  run cp "${ROOT}/.env.example" "${ROOT}/.env"
  echo "已复制 .env.example → .env。确认 ACCOUNT_MODE=live、PANEL_AUTH=tailscale；炒股小助仍要 ASSISTANT_TOKEN 或 HMAC。"
fi
chmod 600 "${ROOT}/.env" 2>/dev/null || true

echo "--- 跑测试（假 IB 客户端，不连 TWS）---"
if [[ $DRY -eq 0 ]]; then
  (cd "$ROOT" && .venv/bin/python -m pytest -q)
fi

echo
echo "下一步只能由峰哥本人做："
echo "  1. 打开 IB Gateway，用实盘账号 + 2FA 登录"
echo "  2. Configuration → API → Settings：勾选 Enable ActiveX and Socket Clients"
echo "  3. 必须勾选 Read-Only API（网关第二把锁）"
echo "  4. Socket port = 4001（Gateway 实盘）。若用 TWS 实盘则是 7496"
echo "  5. 炒股小助：填 ASSISTANT_TOKEN 或 HMAC。面板 tailscale 模式不用面板 token"
echo "  6. bash scripts/install-launchd.sh"
echo "  7. tailscale funnel reset ； tailscale serve --bg 8787"
echo "     步骤见 deploy/tailscale/README.md。不要开 Funnel。"
echo "完成。"
