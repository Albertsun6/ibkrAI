#!/usr/bin/env bash
# 供 gateway 脚本 source。不单独运行。路径用 $HOME，不写死机器名。

# 常量给别的脚本用。本文件单独检查时不会看到那些引用。
# shellcheck disable=SC2034
IBC_KEYCHAIN_SERVICE="ibkr-gateway.ibc"
# shellcheck disable=SC2034
IBC_KEYCHAIN_USER_ACCOUNT="username"
# shellcheck disable=SC2034
IBC_KEYCHAIN_PASSWORD_ACCOUNT="password"
# shellcheck disable=SC2034
IBC_LAUNCHD_LABEL="com.fengge.ibkr-gateway"

default_support_dir() {
  printf '%s\n' "${HOME}/Library/Application Support/ibkr-ibc"
}

support_dir() {
  if [[ -n "${IBKR_IBC_SUPPORT:-}" ]]; then
    printf '%s\n' "$IBKR_IBC_SUPPORT"
  else
    default_support_dir
  fi
}

gateway_root() {
  local here
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  cd "${here}/.." && pwd
}

# 已在环境里的变量不覆盖，方便单次命令临时改端口或时间。
load_ibc_env() {
  local file="$1" line key val
  [[ -f "$file" ]] || {
    echo "找不到 ${file}" >&2
    return 1
  }
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line#"${line%%[![:space:]]*}"}"
    [[ -z "$line" || "${line:0:1}" == "#" ]] && continue
    [[ "$line" == *=* ]] || continue
    key="${line%%=*}"
    val="${line#*=}"
    if [[ ${#val} -ge 2 && "${val:0:1}" == '"' && "${val: -1}" == '"' ]]; then
      val="${val:1:${#val}-2}"
    fi
    if [[ ! "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
      echo "配置里有不能用的变量名" >&2
      return 1
    fi
    if [[ -z "${!key+x}" ]]; then
      printf -v "$key" '%s' "$val"
      # 间接导出 ibc.env 里的变量名，不是导出名为 key 的变量。
      export "${key?}"
    fi
  done < "$file"
}

find_python() {
  local candidate
  if [[ -n "${IBC_PYTHON:-}" && -x "${IBC_PYTHON}" ]]; then
    printf '%s\n' "$IBC_PYTHON"
    return 0
  fi
  local -a candidates=()
  if [[ -n "${IBC_ENGINE_HOME:-}" ]]; then
    candidates+=("${IBC_ENGINE_HOME}/.venv/bin/python")
  fi
  candidates+=(
    /usr/bin/python3
    /usr/local/bin/python3
    /opt/homebrew/bin/python3
    "${HOME}/ibkr-engine/.venv/bin/python"
    "${HOME}/Library/Frameworks/Python.framework/Versions/Current/bin/python3"
  )
  for candidate in "${candidates[@]}"
  do
    if [[ -x "$candidate" ]]; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  if command -v python3 >/dev/null 2>&1; then
    command -v python3
    return 0
  fi
  echo "找不到 python3。合天的安装机上应已有 Python 3.11 或更新版本。" >&2
  return 1
}

ibc_install_is_current() {
  local dest="$1" expected="$2" got
  [[ -f "${dest}/version" && -f "${dest}/IBC.jar" && -x "${dest}/scripts/ibcstart.sh" ]] || return 1
  got="$(tr -d '[:space:]' < "${dest}/version")"
  [[ "$got" == "$expected" ]]
}

extract_ibc_zip() {
  local zip="$1" dest="$2" expected="$3"
  local stage got parent
  stage="$(mktemp -d)"
  if ! unzip -q "$zip" -d "$stage"; then
    rm -rf "$stage"
    echo "解压 IBC 失败" >&2
    return 1
  fi
  if [[ ! -f "${stage}/version" || ! -f "${stage}/IBC.jar" || ! -f "${stage}/scripts/ibcstart.sh" ]]; then
    rm -rf "$stage"
    echo "压缩包里没有 version、IBC.jar 或 scripts/ibcstart.sh" >&2
    return 1
  fi
  got="$(tr -d '[:space:]' < "${stage}/version")"
  if [[ "$got" != "$expected" ]]; then
    rm -rf "$stage"
    echo "压缩包版本是 ${got}，变量 IBC_VERSION 是 ${expected}。两处要一致。" >&2
    return 1
  fi
  local script
  shopt -s nullglob
  for script in "${stage}"/*.sh "${stage}/scripts/"*.sh; do
    chmod 755 "$script" || true
  done
  shopt -u nullglob
  parent="$(dirname "$dest")"
  mkdir -p "$parent"
  rm -rf "$dest"
  mv "$stage" "$dest"
}

detect_gateway_major() {
  local apps="$1" dir base
  local -a found=()
  [[ -d "$apps" ]] || return 1
  shopt -s nullglob
  for dir in "$apps"/IB\ Gateway\ *; do
    [[ -d "${dir}/jars" ]] || continue
    base="${dir##*/}"
    base="${base#IB Gateway }"
    if [[ "$base" =~ ^[0-9]+\.[0-9]+$ ]]; then
      found+=("$base")
    fi
  done
  shopt -u nullglob
  if [[ ${#found[@]} -eq 0 ]]; then
    return 1
  fi
  if [[ ${#found[@]} -eq 1 ]]; then
    printf '%s\n' "${found[0]}"
    return 0
  fi
  local py
  py="$(find_python)"
  printf '%s\n' "${found[@]}" | "$py" -c 'import sys; vs=sys.stdin.read().split(); print(sorted(vs, key=lambda v: tuple(int(p) for p in v.split(".")))[-1])'
}

restore_renamed_gateway_app() {
  local apps="$1" ver="$2"
  local dir orig renamed
  dir="${apps}/IB Gateway ${ver}"
  orig="${dir}/IB Gateway ${ver}.app"
  renamed="${dir}/IB Gateway ${ver}-1.app"
  if [[ -d "$renamed" && ! -e "$orig" ]]; then
    mv "$renamed" "$orig"
    echo "已把 Gateway 应用从 ${renamed##*/} 改回原名。"
  fi
}

keychain_get() {
  local account="$1" value
  if ! value="$(security find-generic-password -s "$IBC_KEYCHAIN_SERVICE" -a "$account" -w 2>/dev/null)"; then
    return 1
  fi
  printf '%s' "$value"
}

keychain_has() {
  local account="$1"
  security find-generic-password -s "$IBC_KEYCHAIN_SERVICE" -a "$account" >/dev/null 2>&1
}

machine_env_file() {
  printf '%s\n' "$(support_dir)/machine.env"
}

autostart_file() {
  printf '%s\n' "$(support_dir)/autostart"
}

load_machine_env() {
  local file
  file="$(machine_env_file)"
  if [[ -f "$file" ]]; then
    load_ibc_env "$file"
  fi
}

# 本机开关文件不存在，或内容不是 on，都当作关。默认关，避免两台同时登录。
autostart_is_on() {
  local file value
  file="$(autostart_file)"
  [[ -f "$file" ]] || return 1
  value="$(tr '[:upper:]' '[:lower:]' < "$file" | tr -d '[:space:]')"
  [[ "$value" == "on" || "$value" == "yes" || "$value" == "1" ]]
}

write_autostart() {
  local value="$1" file dir
  case "$value" in
    on|off) ;;
    *)
      echo "自动启动开关只接受 on 或 off。" >&2
      return 1
      ;;
  esac
  file="$(autostart_file)"
  dir="$(dirname "$file")"
  mkdir -p "$dir"
  chmod 700 "$dir" || true
  printf '%s\n' "$value" > "$file"
  chmod 600 "$file" || true
}

# 机器配置里若写了用户名或家目录，就必须和当前这一台一致。空着表示不限制。
expect_machine_matches() {
  local expect_user="$1" actual_user="$2" expect_home="$3" actual_home="$4"
  if [[ -n "$expect_user" && "$actual_user" != "$expect_user" ]]; then
    echo "这份机器配置要求 macOS 用户 ${expect_user}，当前是 ${actual_user}。" >&2
    return 1
  fi
  if [[ -n "$expect_home" && "$actual_home" != "$expect_home" ]]; then
    echo "这份机器配置要求家目录 ${expect_home}，当前是 ${actual_home}。" >&2
    return 1
  fi
}

warn_same_account_conflict() {
  cat >&2 <<'EOF'
同一个 IBKR 账户同一时间只能有一台 Gateway 自启，否则会互相挤掉。
调试阶段：MacBook 用 autostart.sh on --confirm-other-off，Mac mini 保持 off。
迁到 Mac mini 常驻：先在 MacBook 运行 autostart.sh off，再在 Mac mini 运行 autostart.sh on --confirm-other-off。
钥匙串各存各的，不进仓库，也不在两台之间同步。
EOF
}

launchd_unload() {
  if [[ "$(uname -s)" != "Darwin" ]]; then
    return 0
  fi
  launchctl disable "gui/$(id -u)/${IBC_LAUNCHD_LABEL}" 2>/dev/null || true
  launchctl bootout "gui/$(id -u)/${IBC_LAUNCHD_LABEL}" 2>/dev/null || true
}

refuse_ephemeral_worktree_root() {
  local root="$1" real_root="" git_dir="" common_dir=""
  if [[ "${IBC_ALLOW_WORKTREE_PLIST:-0}" == "1" ]]; then
    return 0
  fi
  real_root="$(cd "$root" 2>/dev/null && pwd -P)" || real_root="$root"
  case "$real_root" in
    *"/.gemini/antigravity/worktrees/"*|*"/.claude/worktrees/"*|*"/.codex/worktrees/"*|*"/worktrees/"*)
      echo "拒绝将临时工作树路径注册到 launchd。" >&2
      echo "请先合入并同步主仓库后，在常驻目录 ~/code/ibkrAI/restart/gateway 执行。" >&2
      return 1
      ;;
  esac
  if command -v git >/dev/null 2>&1; then
    git_dir="$(git -C "$real_root" rev-parse --path-format=absolute --git-dir 2>/dev/null || true)"
    common_dir="$(git -C "$real_root" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
    if [[ -n "$git_dir" && -n "$common_dir" && "$git_dir" != "$common_dir" ]]; then
      echo "拒绝将 Git linked worktree 路径注册到 launchd。" >&2
      echo "请先合入并同步主仓库后，在常驻目录 ~/code/ibkrAI/restart/gateway 执行。" >&2
      return 1
    fi
  fi
}

is_ib_gateway_process() {
  local expected_uid="$1" pid_uid="$2" comm="$3" args="$4"
  [[ -n "$expected_uid" && "$pid_uid" == "$expected_uid" ]] || return 1
  local comm_lc args_lc
  comm_lc="$(printf '%s' "$comm" | tr '[:upper:]' '[:lower:]')"
  args_lc="$(printf '%s' "$args" | tr '[:upper:]' '[:lower:]')"
  if [[ "$args_lc" == *"ib gateway "* && ( "$comm_lc" == *"javaapplicationstub"* || "$args_lc" == *"javaapplicationstub"* ) ]]; then
    return 0
  fi
  if [[ "$args_lc" == *"ibcalpha.ibc.ibcgateway"* && "$args_lc" == *"ibc.jar"* ]]; then
    return 0
  fi
  if [[ "$args_lc" == *"ib gateway "* && "$args_lc" == *"jts4launch"* ]]; then
    return 0
  fi
  return 1
}

file_mode() {
  local path="$1"
  if stat -c '%a' "$path" >/dev/null 2>&1; then
    stat -c '%a' "$path"
  else
    stat -f '%OLp' "$path"
  fi
}
