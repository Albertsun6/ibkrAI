#!/usr/bin/env bash
# 本机 18081/18082 语音侧车共享密钥单一真源：属主校验、非软链、0700/0600 权限与 POSIX 硬链接并发原子自举。

_local_ai_stat_uid() {
  local p="$1"
  stat -c '%u' "$p" 2>/dev/null || stat -f '%u' "$p" 2>/dev/null || echo ""
}

_local_ai_stat_mode() {
  local p="$1"
  stat -c '%a' "$p" 2>/dev/null || stat -f '%Lp' "$p" 2>/dev/null || echo ""
}

_local_ai_first_key_line() {
  local p="$1"
  awk '
    /^[[:space:]]*$/ { next }
    /^[[:space:]]*#/ { next }
    {
      sub(/^[[:space:]]+/, "", $0)
      sub(/[[:space:]]+$/, "", $0)
      print $0
      exit
    }
  ' "$p" 2>/dev/null || true
}

_local_ai_trim() {
  local v="$1"
  v="${v#"${v%%[![:space:]]*}"}"
  v="${v%"${v##*[![:space:]]}"}"
  printf '%s' "$v"
}

_local_ai_gen_key() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 32
    return 0
  fi
  python3 -c 'import secrets; print(secrets.token_hex(32))'
}

_local_ai_validate_existing_key() {
  local key_file="$1"
  local cur_uid="$2"
  local env_key="$3"
  if [[ -L "$key_file" || ! -f "$key_file" ]]; then
    echo "安全拦截：密钥路径必须为普通非软链文件：$key_file" >&2
    return 1
  fi
  local fuid
  fuid="$(_local_ai_stat_uid "$key_file")"
  if [[ -z "$fuid" || "$fuid" != "$cur_uid" ]]; then
    echo "安全拦截：密钥文件属主不匹配当前用户 (uid=$cur_uid)：$key_file" >&2
    return 1
  fi
  chmod 600 "$key_file" 2>/dev/null || true
  local fmode
  fmode="$(_local_ai_stat_mode "$key_file")"
  if [[ "$fmode" != "600" ]]; then
    echo "安全拦截：密钥文件权限必须为 0600（当前 $fmode）：$key_file" >&2
    return 1
  fi
  local resolved
  resolved="$(_local_ai_first_key_line "$key_file")"
  if [[ -z "$resolved" || ${#resolved} -lt 12 || "$resolved" =~ [[:space:]] ]]; then
    echo "安全拦截：密钥文件内容无效或过短（需 >=12 位无空白）：$key_file" >&2
    return 1
  fi
  if [[ -n "$env_key" && "$env_key" != "$resolved" ]]; then
    echo "安全拦截：环境变量密钥与密钥文件不一致，拒绝静默分裂：$key_file" >&2
    return 1
  fi
  RESOLVED_LOCAL_AI_KEY="$resolved"
  return 0
}

ensure_local_ai_key() {
  local readonly_only="${1:-0}"
  BASE_DIR="${IBKR_LOCAL_AI_HOME:-$HOME/.local/share/ibkr-local-ai}"
  KEY_FILE="${IBKR_LOCAL_AI_KEY_FILE:-$BASE_DIR/local_ai.key}"
  local key_dir
  key_dir="$(dirname "$KEY_FILE")"
  local cur_uid
  cur_uid="$(id -u)"

  if [[ -L "$key_dir" ]]; then
    echo "安全拦截：密钥父目录禁止为符号链接：$key_dir" >&2
    return 1
  fi
  if [[ ! -d "$key_dir" ]]; then
    if [[ "$readonly_only" == "1" ]]; then
      echo "安全拦截：密钥目录不存在：$key_dir" >&2
      return 1
    fi
    (umask 077 && mkdir -p "$key_dir")
  fi
  local duid
  duid="$(_local_ai_stat_uid "$key_dir")"
  if [[ -z "$duid" || "$duid" != "$cur_uid" ]]; then
    echo "安全拦截：密钥目录属主不匹配当前用户 (uid=$cur_uid)：$key_dir" >&2
    return 1
  fi
  if [[ "$readonly_only" != "1" ]]; then
    chmod 700 "$key_dir" 2>/dev/null || true
  fi

  if [[ -L "$KEY_FILE" ]]; then
    echo "安全拦截：密钥路径禁止为符号链接（含悬空软链）：$KEY_FILE" >&2
    return 1
  fi
  if [[ -e "$KEY_FILE" && ! -f "$KEY_FILE" ]]; then
    echo "安全拦截：密钥路径不是普通文件：$KEY_FILE" >&2
    return 1
  fi

  local raw_env="${IBKR_ENGINE_LOCAL_AI_KEY:-${IBKR_LOCAL_AI_KEY:-}}"
  local env_key
  env_key="$(_local_ai_trim "$raw_env")"

  if [[ "$readonly_only" == "1" ]]; then
    _local_ai_validate_existing_key "$KEY_FILE" "$cur_uid" "$env_key"
    return $?
  fi

  local need_create=0
  local empty_existing=0
  if [[ ! -e "$KEY_FILE" ]]; then
    need_create=1
  else
    local existing_line
    existing_line="$(_local_ai_first_key_line "$KEY_FILE")"
    if [[ -z "$existing_line" ]]; then
      local fuid
      fuid="$(_local_ai_stat_uid "$KEY_FILE")"
      if [[ -z "$fuid" || "$fuid" != "$cur_uid" ]]; then
        echo "安全拦截：空密钥文件属主异常：$KEY_FILE" >&2
        return 1
      fi
      need_create=1
      empty_existing=1
    fi
  fi

  if [[ "$need_create" == "1" ]]; then
    local cand_key="$env_key"
    if [[ -z "$cand_key" ]]; then
      cand_key="$(_local_ai_gen_key)"
    fi
    if [[ -z "$cand_key" || ${#cand_key} -lt 12 || "$cand_key" =~ [[:space:]] ]]; then
      echo "安全拦截：待物化密钥无效或过短（需 >=12 位无空白）" >&2
      return 1
    fi
    local tmp_file
    tmp_file="$(umask 077 && mktemp "$key_dir/.local_ai.key.tmp.XXXXXX")"
    printf '%s\n' "$cand_key" >"$tmp_file"
    chmod 600 "$tmp_file"
    if [[ "$empty_existing" == "1" ]]; then
      local lock_dir="$key_dir/.local_ai.key.lock"
      local got_lock=0
      local attempt=0
      while [[ $attempt -lt 60 ]]; do
        if mkdir "$lock_dir" 2>/dev/null; then
          printf '%s\n' "$$" >"$lock_dir/pid" 2>/dev/null || true
          got_lock=1
          break
        fi
        local lock_pid=""
        lock_pid="$(cat "$lock_dir/pid" 2>/dev/null || true)"
        if [[ -n "$lock_pid" && "$lock_pid" =~ ^[0-9]+$ ]] && ! kill -0 "$lock_pid" 2>/dev/null; then
          rm -f "$lock_dir/pid" 2>/dev/null || true
          rmdir "$lock_dir" 2>/dev/null || true
          continue
        fi
        sleep 0.05
        attempt=$((attempt + 1))
      done
      if [[ "$got_lock" != "1" ]]; then
        rm -f "$tmp_file"
        echo "安全拦截：等待空密钥文件初始化锁超时：$KEY_FILE" >&2
        return 1
      fi
      local recheck_line=""
      recheck_line="$(_local_ai_first_key_line "$KEY_FILE")"
      if [[ -z "$recheck_line" ]]; then
        mv -f "$tmp_file" "$KEY_FILE"
      else
        rm -f "$tmp_file"
      fi
      rm -f "$lock_dir/pid" 2>/dev/null || true
      rmdir "$lock_dir" 2>/dev/null || true
    else
      if ln "$tmp_file" "$KEY_FILE" 2>/dev/null; then
        rm -f "$tmp_file"
      else
        rm -f "$tmp_file"
      fi
    fi
  fi

  _local_ai_validate_existing_key "$KEY_FILE" "$cur_uid" "$env_key"
}
