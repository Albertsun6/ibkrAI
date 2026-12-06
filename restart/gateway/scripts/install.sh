#!/usr/bin/env bash
# 下载并解压 IBC。可以重复执行：版本没变就跳过下载。
# 不启动 Gateway，不读钥匙串，不加载 launchd。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=lib.sh
source "${ROOT}/scripts/lib.sh"

if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
  echo "用法：bash scripts/install.sh"
  echo "把 IBC 解压到 ~/Library/Application Support/ibkr-ibc/ibc（可用 IBKR_IBC_SUPPORT 改目录）。"
  echo "版本和下载地址在 ibc.env。已安装同一版本时不会重新下载。"
  exit 0
fi

if [[ "${EUID:-$(id -u)}" -eq 0 ]]; then
  echo "请不要用 sudo 运行。" >&2
  exit 1
fi

load_ibc_env "${ROOT}/ibc.env"

: "${IBC_VERSION:?ibc.env 缺少 IBC_VERSION}"
: "${IBC_DOWNLOAD_URL:?ibc.env 缺少 IBC_DOWNLOAD_URL}"

case "$IBC_DOWNLOAD_URL" in
  *"${IBC_VERSION}"*) ;;
  *)
    echo "下载地址里没有版本号 ${IBC_VERSION}。请同时改 IBC_VERSION 和 IBC_DOWNLOAD_URL。" >&2
    exit 1
    ;;
esac

SUPPORT="$(support_dir)"
DEST="${SUPPORT}/ibc"
mkdir -p "$SUPPORT"
chmod 700 "$SUPPORT" || true

if ibc_install_is_current "$DEST" "$IBC_VERSION"; then
  echo "IBC ${IBC_VERSION} 已安装在 ${DEST}，跳过下载。"
else
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  zip="${IBC_ZIP:-${tmp}/ibc.zip}"
  if [[ -n "${IBC_ZIP:-}" ]]; then
    echo "使用本地压缩包 ${IBC_ZIP}"
  else
    echo "下载 ${IBC_DOWNLOAD_URL}"
    curl -fsSL -o "${tmp}/ibc.zip" "$IBC_DOWNLOAD_URL"
    zip="${tmp}/ibc.zip"
  fi
  extract_ibc_zip "$zip" "$DEST" "$IBC_VERSION"
  echo "已安装 IBC ${IBC_VERSION} 到 ${DEST}"
  trap - EXIT
  rm -rf "$tmp"
fi

apps="${IBC_TWS_PATH:-${HOME}/Applications}"
if ver="$(detect_gateway_major "$apps")"; then
  printf '%s\n' "$ver" > "${SUPPORT}/tws-major-version"
  chmod 600 "${SUPPORT}/tws-major-version" || true
  echo "检测到 IB Gateway 主版本 ${ver}（${apps}）。"
else
  echo "没有在 ${apps} 找到带 jars 目录的 IB Gateway。"
  echo "请先安装 IBKR 的离线版 Gateway。未检测到时，启动用 ibc.env 的 IBC_TWS_MAJOR_VERSION=${IBC_TWS_MAJOR_VERSION:-}。"
fi

echo "部署顺序：先在 MacBook 上调试，调好再迁到 Mac mini 常驻。同一时间只开一台自启。"
echo "MacBook：bash scripts/use-machine.sh macbook && bash scripts/set-credentials.sh"
echo "确认另一台是 off 之后：bash scripts/autostart.sh on --confirm-other-off"
echo "说明：${ROOT}/README.md"
warn_same_account_conflict
