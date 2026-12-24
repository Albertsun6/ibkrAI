#!/usr/bin/env bash
# 本机一键激活脚本：安装 IBC、选择机器配置、交互录入钥匙串凭据、平滑接管旧网关并启用 launchd 守护。
# 不接受在命令行传递用户名或密码。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=lib.sh
source "${ROOT}/scripts/lib.sh"

RESET_CREDS=0
MACHINE=""
MACHINE_EXPLICIT=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --reset-credentials)
      RESET_CREDS=1
      shift
      ;;
    --machine)
      if [[ $# -lt 2 ]]; then
        echo "--machine 需要指定 macbook 或 mac-mini。" >&2
        exit 2
      fi
      MACHINE="$2"
      MACHINE_EXPLICIT=1
      shift 2
      ;;
    --machine=*)
      MACHINE="${1#--machine=}"
      MACHINE_EXPLICIT=1
      shift
      ;;
    --help|-h)
      echo "用法：bash scripts/activate-local.sh [--machine macbook|mac-mini] [--reset-credentials]"
      echo "必须在常驻仓库 ~/code/ibkrAI/restart/gateway 下运行；不要在命令行传入密码。"
      exit 0
      ;;
    *)
      echo "未知参数：$1。只接受 --machine 与 --reset-credentials（不要把密码写在命令行）。" >&2
      exit 2
      ;;
  esac
done

if [[ -z "$MACHINE" ]]; then
  MACHINE="macbook"
fi
case "$MACHINE" in
  macbook|mac-mini) ;;
  *)
    echo "未知机器 ${MACHINE}。只接受 macbook 或 mac-mini。" >&2
    exit 2
    ;;
esac

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "激活 Gateway 自动登录守护只能在 macOS 上执行。" >&2
  exit 1
fi

refuse_ephemeral_worktree_root "$ROOT"

load_ibc_env "${ROOT}/ibc.env"
SUPPORT="$(support_dir)"
API_PORT="${IBC_API_PORT:-4001}"
PY="$(find_python)"

echo "1/6 安装或核验 IBC 与本机 IB Gateway 版本..."
bash "${ROOT}/scripts/install.sh"

if [[ "$MACHINE_EXPLICIT" -eq 1 || ! -f "$(machine_env_file)" ]]; then
  echo "2/6 写入机器配置：${MACHINE}..."
  bash "${ROOT}/scripts/use-machine.sh" "$MACHINE"
else
  echo "2/6 保留现有机器配置：$(machine_env_file)"
fi

if [[ "$RESET_CREDS" -eq 1 ]] || ! keychain_has "$IBC_KEYCHAIN_USER_ACCOUNT" || ! keychain_has "$IBC_KEYCHAIN_PASSWORD_ACCOUNT"; then
  echo "3/6 请交互录入 IBKR 用户名与密码（密文输入，仅存本机钥匙串）..."
  bash "${ROOT}/scripts/set-credentials.sh"
else
  echo "3/6 钥匙串已存在 ${IBC_KEYCHAIN_SERVICE} 凭据，跳过重复录入（重录可加 --reset-credentials）。"
fi

if [[ -f "${SUPPORT}/status/hold" ]]; then
  echo "检测到旧的 hold 暂停标记，自动清除..."
  bash "${ROOT}/scripts/status.sh" --clear-hold
fi

echo "4/6 检查端口 ${API_PORT} 是否已有手动打开的 IB Gateway..."
if command -v lsof >/dev/null 2>&1; then
  pids="$(lsof -nP -iTCP:"${API_PORT}" -sTCP:LISTEN -t 2>/dev/null || true)"
  if [[ -n "$pids" ]]; then
    while IFS= read -r pid; do
      [[ "$pid" =~ ^[0-9]+$ ]] || continue
      comm="$(ps -p "$pid" -o comm= 2>/dev/null | tr '[:upper:]' '[:lower:]' || true)"
      case "$comm" in
        *javaapplicationstub*|*java*|*ibgateway*)
          echo "发现现有 Gateway 进程 PID=${pid}，发送 SIGTERM 优雅退出以便刷新设置并释放 ${API_PORT}..."
          kill -TERM "$pid" 2>/dev/null || true
          ;;
        *)
          echo "端口 ${API_PORT} 被非 Gateway 进程 PID=${pid}（${comm}）占用，请手动处理后再重试。" >&2
          exit 1
          ;;
      esac
    done <<< "$pids"

    waited=0
    while "$PY" "${ROOT}/scripts/watch_2fa.py" --check-port "$API_PORT"; do
      if [[ "$waited" -ge 20 ]]; then
        echo "等待端口 ${API_PORT} 释放超过 20 秒，请手动关闭旧 Gateway 窗口后重试。" >&2
        exit 1
      fi
      sleep 1
      waited=$((waited + 1))
    done
    echo "旧 Gateway 已退出，端口 ${API_PORT} 已释放。"
  fi
fi

echo "5/6 启用 launchd 守护 com.fengge.ibkr-gateway（启动前将自动校准 jts.ini 为英文界面并清除内置代理）..."
bash "${ROOT}/scripts/autostart.sh" on --confirm-other-off

echo "6/6 请在弹出的 IB Gateway 窗口用手机扫一次二维码完成首次 Passkey 确认（此后周一至周六 13:35 热重启免扫码）。"
echo "正在等待 127.0.0.1:${API_PORT} 就绪（最多等待 180 秒）..."
elapsed=0
ready=0
while [[ "$elapsed" -lt 180 ]]; do
  if "$PY" "${ROOT}/scripts/watch_2fa.py" --check-port "$API_PORT"; then
    ready=1
    break
  fi
  sleep 2
  elapsed=$((elapsed + 2))
done

if [[ "$ready" -eq 1 ]]; then
  echo "IB Gateway API 端口 127.0.0.1:${API_PORT} 已就绪。"
  if command -v curl >/dev/null 2>&1; then
    echo "合天主引擎健康检查："
    curl -sS --max-time 3 http://127.0.0.1:8787/healthz || true
    echo ""
  fi
else
  echo "等待超过 180 秒仍未检测到 ${API_PORT} 监听。请查看 IB Gateway 窗口与下方状态输出。" >&2
fi

bash "${ROOT}/scripts/status.sh"
