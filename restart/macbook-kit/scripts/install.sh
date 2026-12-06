#!/usr/bin/env bash
# 峰哥 MacBook 安装脚本（普通用户身份运行，不要 sudo）。
#   bash ~/ai-stock/scripts/install.sh --dry-run all   只打印会做什么
#   bash ~/ai-stock/scripts/install.sh base            uv + Python 3.12 虚拟环境 + 依赖 + 目录 + 模拟测试
#   bash ~/ai-stock/scripts/install.sh claude          Claude Code 官方安装器（已有 ~/.local/bin/claude 就跳过）
#   bash ~/ai-stock/scripts/install.sh launchd         装 com.fengge.* 定时任务
#   bash ~/ai-stock/scripts/install.sh all             依次 base → claude → launchd
#
# 只会写这些地方：~/ai-stock/**、~/.local/bin/claude（以及 Claude 官方安装器自带的 ~/.local/share/claude）、
# ~/Library/LaunchAgents/com.fengge.*。不装 Homebrew、不改 shell 配置（Claude 安装器若改了会自动还原）、不关任何进程。
# 测试用环境变量：FENGGE_ALLOW_ANY_ROOT=1（允许项目不在 ~/ai-stock，仅 box 测试用）

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
EXPECTED_ROOT="${HOME}/ai-stock"
CLAUDE_BIN="${HOME}/.local/bin/claude"
TOOLS="${ROOT}/tools"
UV="${TOOLS}/bin/uv"
MARKER="${ROOT}/.claude-installed-by-fengge-kit"
DRY_RUN=0
CMD=""
for arg in "$@"; do
  case "$arg" in
    --dry-run|-n) DRY_RUN=1 ;;
    base|claude|launchd|all) CMD="$arg" ;;
    *) echo "未知参数：$arg" >&2; exit 2 ;;
  esac
done
if [[ -z "$CMD" ]]; then
  sed -n '2,11p' "$0"
  exit 2
fi
if [[ "$EUID" -eq 0 ]]; then
  echo "请不要用 sudo 运行安装脚本。" >&2
  exit 1
fi
if [[ "$ROOT" != "$EXPECTED_ROOT" && "${FENGGE_ALLOW_ANY_ROOT:-0}" != "1" ]]; then
  echo "项目应在 ${EXPECTED_ROOT}，现在在 ${ROOT}。请先把包解压到 ~/ai-stock。" >&2
  exit 1
fi

run() {
  printf '+ %s\n' "$*"
  if [[ $DRY_RUN -eq 0 ]]; then
    "$@"
  fi
}
run_sh() {
  printf '+ %s\n' "$1"
  if [[ $DRY_RUN -eq 0 ]]; then
    bash -c "$1"
  fi
}

export UV_PYTHON_INSTALL_DIR="${TOOLS}/python"
export UV_PYTHON_BIN_DIR="${TOOLS}/bin"
export UV_CACHE_DIR="${TOOLS}/cache"
export UV_NO_MODIFY_PATH=1

do_base() {
  echo "=== base：Python 环境（全部放在 ${ROOT}）==="
  if [[ -x "$UV" ]]; then
    echo "uv 已在 ${UV}"
  else
    # UV_UNMANAGED_INSTALL：装到指定目录，不改 shell 配置、不写回执（官方安装器选项）
    run_sh "curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL='${TOOLS}/bin' sh"
  fi
  if [[ -x "${ROOT}/.venv/bin/python" ]]; then
    echo "虚拟环境已存在：${ROOT}/.venv"
  else
    run "$UV" venv --python 3.12 "${ROOT}/.venv"
  fi
  run "$UV" pip install --python "${ROOT}/.venv/bin/python" -e "${ROOT}[dev]"
  run mkdir -p "${ROOT}/data/logs" "${ROOT}/data/holdings" "${ROOT}/data/runtime" "${ROOT}/backup"
  run mkdir -p "${ROOT}/secrets"
  run chmod 700 "${ROOT}/secrets"
  # 空的凭证文件（权限 600）：Telegram token / chat_id 和 Flex token / query id 之后再填
  if [[ ! -f "${ROOT}/secrets/telegram.json" ]]; then
    run_sh "umask 077 && printf '%s\\n' '{\"token\": \"\", \"chat_id\": \"\"}' > '${ROOT}/secrets/telegram.json'"
  fi
  if [[ ! -f "${ROOT}/secrets/flex.json" ]]; then
    run_sh "umask 077 && printf '%s\\n' '{\"token\": \"\", \"query_id\": \"\"}' > '${ROOT}/secrets/flex.json'"
  fi
  echo "--- 用假 IB / 假 Telegram / 假 Claude 跑全部测试 ---"
  run_sh "cd '${ROOT}' && .venv/bin/python -m pytest -q"
  run_sh "cd '${ROOT}' && PYTHONPATH=src .venv/bin/python -m fengge.demo"
}

RC_FILES=(.zshrc .zprofile .zshenv .bashrc .bash_profile .profile)

do_claude() {
  echo "=== claude：Claude Code ==="
  if [[ -x "$CLAUDE_BIN" ]]; then
    echo "已有 ${CLAUDE_BIN}，跳过安装。"
    run "$CLAUDE_BIN" --version
    return 0
  fi
  local ts snap
  ts="$(date +%Y%m%d-%H%M%S)"
  snap="${ROOT}/backup/shellrc-${ts}"
  echo "安装前备份 shell 配置到 ${snap}（装完若被改动就还原）"
  run mkdir -p "$snap"
  for f in "${RC_FILES[@]}"; do
    if [[ -f "${HOME}/${f}" ]]; then
      run cp -p "${HOME}/${f}" "${snap}/${f}"
    else
      run touch "${snap}/${f}.absent"
    fi
  done
  # Anthropic 官方原生安装器：装到 ~/.local/bin/claude（版本文件在 ~/.local/share/claude）
  run_sh "curl -fsSL https://claude.ai/install.sh | bash"
  for f in "${RC_FILES[@]}"; do
    if [[ -f "${snap}/${f}" ]]; then
      if [[ $DRY_RUN -eq 0 ]] && ! cmp -s "${snap}/${f}" "${HOME}/${f}"; then
        echo "安装器改了 ~/${f}，还原"
        cp -p "${snap}/${f}" "${HOME}/${f}"
      fi
    elif [[ $DRY_RUN -eq 0 && -f "${HOME}/${f}" ]]; then
      echo "安装器新建了 ~/${f}，移到备份目录"
      mv "${HOME}/${f}" "${snap}/${f}.created-by-installer"
    fi
  done
  if [[ $DRY_RUN -eq 0 ]]; then
    if [[ -x "$CLAUDE_BIN" ]]; then
      date > "$MARKER"
    else
      echo "安装后没找到 ${CLAUDE_BIN}，请把上面的输出发给我。" >&2
      return 1
    fi
  fi
  echo "下一步请峰哥本人在终端运行：${CLAUDE_BIN}  然后按提示用 Claude Max 账号登录。"
}

do_launchd() {
  echo "=== launchd：定时任务 ==="
  if [[ $DRY_RUN -eq 1 ]]; then
    bash "${ROOT}/scripts/install_launchd.sh" --dry-run
  else
    bash "${ROOT}/scripts/install_launchd.sh"
  fi
}

[[ $DRY_RUN -eq 1 ]] && echo "（演练模式：只打印，不执行）"
case "$CMD" in
  base) do_base ;;
  claude) do_claude ;;
  launchd) do_launchd ;;
  all) do_base; do_claude; do_launchd ;;
esac
echo "完成：${CMD}"
