#!/usr/bin/env bash
# 在 Mac 上生成独立的合天应用和 SHA-256 校验文件。构建缓存及临时数据只放在临时目录。
set -euo pipefail
engine="$(cd "$(dirname "$0")/.." && pwd -P)"
repo="$(cd "$engine/../.." && pwd -P)"
out="${DESKTOP_DIST_DIR:-$repo/dist}"
cloud=""
check_only=0
while (($#)); do
    case "$1" in
        --check) check_only=1 ;;
        --with-cloud)
            if [[ $# -gt 1 && "$2" != --* ]]; then
                cloud="$2"
                shift
            else
                cloud="${DESKTOP_CLOUD_CONFIG:-$engine/.local/desktop-cloud.json}"
            fi
            [[ -f "$cloud" ]] || { echo "请准备运营用的公开连接配置，或在 --with-cloud 后指定其文件。" >&2; exit 2; }
            ;;
        --help|-h)
            echo "用法：bash scripts/build-mac.sh [--check] [--with-cloud [文件]]"
            exit 0 ;;
        *) echo "不支持的构建参数，请运行 --help。" >&2; exit 2 ;;
    esac
    shift
done
[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "需要 Apple Silicon Mac。" >&2; exit 1; }
work="$(mktemp -d "${TMPDIR:-/tmp}/hetian-mac.XXXXXXXX")"
echo "构建目录 $work"
export PYINSTALLER_CONFIG_DIR="$work/cache"
export PYTHONNOUSERSITE=1
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH PYTHONHOME
if [[ -n "${BUILD_PYTHON:-}" ]]; then
    builder="$BUILD_PYTHON"
else
    command -v python3.12 >/dev/null || { echo "请安装 Apple Silicon 版 Python 3.12，或设置 BUILD_PYTHON 指向已准备好的构建环境。" >&2; exit 1; }
    python3.12 -m venv "$work/venv"
    builder="$work/venv/bin/python"
    pip_source=(--index-url https://pypi.org/simple)
    if [[ -n "${BUILD_WHEELHOUSE:-}" ]]; then
        pip_source=(--no-index --find-links "$BUILD_WHEELHOUSE")
    fi
    "$builder" -m pip --isolated --disable-pip-version-check install "${pip_source[@]}" \
        --only-binary=:all: --require-hashes -r "$engine/deploy/macos/requirements-build.lock"
fi
[[ -x "$builder" ]] || { echo "BUILD_PYTHON 需要指向可执行的 Python。" >&2; exit 1; }
export PYTHONPATH="$engine/src:$engine/vendor/ibapi-10.50.02"
"$builder" -c 'import platform,sys; assert sys.version_info[:2] == (3,12) and platform.machine() == "arm64", "需要原生 arm64 Python 3.12"'
"$builder" -c 'import cryptography, ibapi, google.protobuf, PyInstaller; from ibkr_engine.desktop_app import main; assert ibapi.__version__ == "10.50.2"'
"$builder" "$engine/deploy/macos/build_resources.py" "$engine" "$work/resources" "$cloud"
if ((check_only)); then
    echo "依赖、SDK 与发行资源检查通过。"
    exit 0
fi
export HETIAN_BUILD_RESOURCES="$work/resources"
"$builder" -m PyInstaller --noconfirm --log-level WARN \
    --distpath "$work/dist" --workpath "$work/build" "$engine/deploy/macos/合天.spec"

app="$work/dist/合天.app"
codesign --verify --deep --strict "$app"
"$builder" - "$app" <<'PY'
import json
import plistlib
import subprocess
import sys
from pathlib import Path
from ibkr_engine import __version__

app = Path(sys.argv[1])
info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
assert info["CFBundleShortVersionString"] == info["CFBundleVersion"] == __version__
exe = app / "Contents/MacOS" / info["CFBundleExecutable"]
request = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n'
rpc = subprocess.run([str(exe), "--mcp-helper"], input=request, text=True, capture_output=True,
                     timeout=20, check=True)
assert json.loads(rpc.stdout)["result"]["serverInfo"]["name"] == "ibkr_local_copilot"
resources = app / "Contents/Resources"
assert {p.name for p in (resources / "config").iterdir()} <= {
    "desktop-paper.yaml", "desktop-live.yaml", "desktop-rules.yaml", "desktop-cloud.json", "stock_picks.json", "company_names_zh.yaml",
    "company_profiles.json", "stock_dossiers.json", "market-ruler.csv",
}
seed = json.loads((resources / "config/stock_picks.json").read_text())
assert seed["stocks"] and seed["watchlist"] == []
assert all(set(stock) <= {"symbol", "name", "name_zh", "exchange", "country", "sector", "industry", "bucket",
                         "headquarters", "headquarters_zh", "ceo", "ceo_zh"}
           for stock in seed["stocks"])
from ibkr_engine.stock_detail import load_company_profiles, profiles_path
from ibkr_engine.stock_dossier import load_stock_dossiers, dossiers_path
from ibkr_engine.picks_volatility import load_pool_ruler
picks = resources / "config/stock_picks.json"
assert len(load_company_profiles(profiles_path(picks))) == 35
assert set(load_stock_dossiers(dossiers_path(picks))) == {"ANT", "SPCX", "SNDK", "IBKR"}
assert len(load_pool_ruler(resources / "config/market-ruler.csv")["adv_usd"]) == 300
for name in ("config/company_profiles.json", "config/stock_dossiers.json", "ibkr_engine/news/fixtures/headlines.json",
             "config/company_names_zh.yaml", "config/desktop-paper.yaml", "config/desktop-live.yaml", "config/desktop-rules.yaml", "licenses/ibapi/LICENSE",
             "ibkr_engine/web/templates/dashboard.html", "ibkr_engine/web/templates/desktop_settings.html"):
    assert (resources / name).is_file(), name
PY
mkdir -p "$out"
mkdir "$work/release"
mv "$app" "$work/release/合天.app"
cp "$engine/deploy/macos/先读我.txt" "$work/release/先读我.txt"
mkdir -p "$work/release/restart/engine/deploy/macos" "$work/release/restart/engine/deploy/supabase" "$work/release/docs/adr"
cp "$engine/deploy/macos/使用说明.md" "$engine/deploy/macos/变动说明.md" "$engine/deploy/macos/合天架构.svg" "$work/release/restart/engine/deploy/macos/"
cp "$engine/deploy/supabase/README.md" "$engine/deploy/supabase/bootstrap.sql" "$engine/deploy/supabase/test_rls.sql" "$engine/deploy/supabase/verify_hosted.sql" \
    "$work/release/restart/engine/deploy/supabase/"
cp "$engine/deploy/macos/README.md" "$work/release/restart/engine/deploy/macos/"
cp "$engine/../../docs/adr/0012-mac-paper-profiles-and-backups.md" "$engine/../../docs/adr/0013-desktop-live-and-backup-ownership.md" "$work/release/docs/adr/"
cp "$engine/deploy/macos/验收清单.md" "$work/release/restart/engine/deploy/macos/"
cp "$engine/../../docs/adr/0014-public-build-and-local-config.md" "$work/release/docs/adr/"
mkdir -p "$work/release/restart/engine/config"
cp "$work/resources/examples/desktop-cloud.example.json" "$work/release/restart/engine/config/"
cp "$work/resources/config/stock_picks.json" "$work/release/restart/engine/config/stock_picks.example.json"
cp "$engine/deploy/macos/requirements-build.lock" "$work/release/restart/engine/deploy/macos/"
cp -R "$work/resources/vendor" "$work/release/restart/engine/"
"$builder" "$engine/deploy/macos/build_resources.py" --verify-manuals "$work/release"
ditto -c -k --sequesterRsrc "$work/release" "$work/合天.app.zip"
unzip -tq "$work/合天.app.zip"
(cd "$work" && shasum -a 256 合天.app.zip > 合天.app.zip.sha256)
mv -f "$work/合天.app.zip" "$out/合天.app.zip"
mv -f "$work/合天.app.zip.sha256" "$out/合天.app.zip.sha256"
echo "已生成 $out/合天.app.zip 和校验文件。"
