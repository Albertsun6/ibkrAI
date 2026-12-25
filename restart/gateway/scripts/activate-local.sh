#!/usr/bin/env bash
# 本机一键激活脚本：安装 IBC、选择机器配置、交互录入钥匙串凭据、平滑接管旧网关并启用 launchd 守护。
# 不接受在命令行传递用户名或密码，也不在错误输出中回显任何未知参数值。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=lib.sh
source "${ROOT}/scripts/lib.sh"

RESET_CREDS=0
CONFIRM_OTHER_OFF=0
CLEAR_HOLD=0
MACHINE=""
MACHINE_EXPLICIT=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --reset-credentials)
      RESET_CREDS=1
      shift
      ;;
    --confirm-other-off)
      CONFIRM_OTHER_OFF=1
      shift
      ;;
    --clear-hold)
      CLEAR_HOLD=1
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
      echo "用法：bash scripts/activate-local.sh [--machine macbook|mac-mini] [--confirm-other-off] [--reset-credentials] [--clear-hold]"
      echo "必须在常驻仓库 ~/code/ibkrAI/restart/gateway 下运行；不要在命令行传入密码。"
      exit 0
      ;;
    *)
      echo "未知参数。只接受 --machine、--confirm-other-off、--reset-credentials 与 --clear-hold（不要把密码写在命令行）。" >&2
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
    echo "未知机器名称。只接受 macbook 或 mac-mini。" >&2
    exit 2
    ;;
esac

refuse_ephemeral_worktree_root "$ROOT"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "激活 Gateway 自动登录守护只能在 macOS 上执行。" >&2
  exit 1
fi

WAIT_SEC="${IBC_ACTIVATE_WAIT_SEC:-180}"
if [[ ! "$WAIT_SEC" =~ ^[1-9][0-9]*$ ]]; then
  echo "IBC_ACTIVATE_WAIT_SEC 必须是正整数。" >&2
  exit 2
fi

if [[ "$CONFIRM_OTHER_OFF" -eq 0 ]]; then
  warn_same_account_conflict
  if [[ -t 0 ]]; then
    read -r -p "请确认另一台机器未同时开启同账户 Gateway 自启（输入 yes 继续）: " confirm_reply
    if [[ "$confirm_reply" != "yes" ]]; then
      echo "未确认双机互斥，已中止操作，未改动现有 Gateway 进程。" >&2
      exit 1
    fi
    CONFIRM_OTHER_OFF=1
  else
    echo "未传入 --confirm-other-off，且当前为非交互终端，拒绝自动切换。" >&2
    exit 2
  fi
fi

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
  if [[ "$RESET_CREDS" -eq 1 || "$CLEAR_HOLD" -eq 1 ]]; then
    echo "已重新录入凭据或显式指定 --clear-hold，清除历史 hold 暂停标记..."
    bash "${ROOT}/scripts/status.sh" --clear-hold
  else
    echo "检测到自动登录已处于 hold 暂停状态（避免重复提交错误密码）。" >&2
    cat "${SUPPORT}/status/hold" >&2
    echo "请先确认密码后带 --reset-credentials（或排查后带 --clear-hold）重试。" >&2
    exit 1
  fi
fi

echo "4/6 检查端口 ${API_PORT} 是否已有手动打开的 IB Gateway..."
gateway_pids=()
if command -v lsof >/dev/null 2>&1; then
  my_uid="$(id -u)"
  pids="$(lsof -nP -iTCP:"${API_PORT}" -sTCP:LISTEN -t 2>/dev/null || true)"
  if [[ -n "$pids" ]]; then
    while IFS= read -r pid; do
      [[ "$pid" =~ ^[0-9]+$ ]] || continue
      pid_uid="$(ps -p "$pid" -o uid= 2>/dev/null | tr -d '[:space:]' || true)"
      comm="$(ps -p "$pid" -o comm= 2>/dev/null || true)"
      args="$(ps -p "$pid" -o args= 2>/dev/null || true)"
      if is_ib_gateway_process "$my_uid" "$pid_uid" "$comm" "$args"; then
        gateway_pids+=("$pid")
      else
        echo "端口 ${API_PORT} 被无法确认为当前用户 IB Gateway 的进程 PID=${pid} 占用，拒绝自动终止。请手动关闭后重试。" >&2
        exit 1
      fi
    done <<< "$pids"
  fi
fi

# 先卸载 launchd 防止优雅退出期间 KeepAlive 抢跑拉起新实例覆盖 jts.ini 校准。
if launchctl print "gui/$(id -u)/${IBC_LAUNCHD_LABEL}" >/dev/null 2>&1; then
  echo "先暂停现有 launchd 任务 ${IBC_LAUNCHD_LABEL}..."
  launchd_unload
fi

if [[ ${#gateway_pids[@]} -gt 0 ]]; then
  for pid in "${gateway_pids[@]}"; do
    echo "发现已核验的现有 Gateway 进程 PID=${pid}，发送 SIGTERM 优雅退出..."
    kill -TERM "$pid" 2>/dev/null || true
  done

  waited=0
  while :; do
    still_alive=0
    for pid in "${gateway_pids[@]}"; do
      if kill -0 "$pid" 2>/dev/null; then
        still_alive=1
        break
      fi
    done
    port_busy=0
    if "$PY" "${ROOT}/scripts/watch_2fa.py" --check-port "$API_PORT"; then
      port_busy=1
    fi
    if [[ "$still_alive" -eq 0 && "$port_busy" -eq 0 ]]; then
      break
    fi
    if [[ "$waited" -ge 20 ]]; then
      echo "等待旧 Gateway 进程退出及端口 ${API_PORT} 释放超过 20 秒，请手动关闭旧窗口后重试。" >&2
      exit 1
    fi
    sleep 1
    waited=$((waited + 1))
  done
  echo "旧 Gateway 进程已完全退出且端口 ${API_PORT} 已释放。"
fi

echo "5/6 启用 launchd 守护 com.fengge.ibkr-gateway（启动前将自动校准 jts.ini 为英文界面并清除内置代理）..."
bash "${ROOT}/scripts/autostart.sh" on --confirm-other-off

echo "6/6 请在弹出的 IB Gateway 窗口用手机扫一次二维码完成首次 Passkey 确认（此后周一至周六 13:35 热重启免扫码）。"
echo "正在等待 127.0.0.1:${API_PORT} 就绪（最多等待 ${WAIT_SEC} 秒）..."
elapsed=0
ready=0
while [[ "$elapsed" -lt "$WAIT_SEC" ]]; do
  if "$PY" "${ROOT}/scripts/watch_2fa.py" --check-port "$API_PORT"; then
    ready=1
    break
  fi
  sleep 2
  elapsed=$((elapsed + 2))
done

gateway_rc=0
if [[ "$ready" -eq 1 ]]; then
  echo "Gateway 就绪状态：127.0.0.1:${API_PORT} 已监听。"
  if command -v curl >/dev/null 2>&1; then
    health_body="$(curl -sS --max-time 3 http://127.0.0.1:8787/healthz 2>/dev/null || true)"
    if [[ -n "$health_body" ]] && "$PY" -c 'import json, sys; d = json.loads(sys.argv[1]); sys.exit(0 if d.get("connected") is True else 1)' "$health_body" 2>/dev/null; then
      echo "合天主引擎连接状态：connected=true"
    else
      echo "合天主引擎连接状态：暂未确认 connected=true（请稍后检查 http://127.0.0.1:8787/healthz）" >&2
    fi
  else
    echo "合天主引擎连接状态：未安装 curl，跳过探测。"
  fi
else
  echo "Gateway 就绪状态：等待超过 ${WAIT_SEC} 秒仍未检测到 ${API_PORT} 监听。" >&2
  gateway_rc=1
fi

bash "${ROOT}/scripts/status.sh" || true
exit "$gateway_rc"
