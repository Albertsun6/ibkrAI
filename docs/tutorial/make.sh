#!/bin/bash
# 重录教程视频：bash docs/tutorial/make.sh [输出目录]
# 版本号取自仓库根目录 VERSION；数据全部虚构，不连 Gateway、不碰真实账本和钥匙串。
# 需要：node、ffmpeg、Google Chrome、能联网（配音用微软在线语音，会把旁白文字发过去），以及引擎的 Python 环境（可用 PY 指定）。
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../.." && pwd); VER=$(cat "$REPO/VERSION")
OUT=$(mkdir -p "${1:-$HERE/out}" && cd "${1:-$HERE/out}" && pwd); PORT=${PORT:-8796}
PY=${PY:-$REPO/restart/engine/.venv/bin/python}
WORK=${WORK:-$(mktemp -d)}; mkdir -p "$WORK/demos" "$WORK/doc"; rm -rf "$WORK/data"; mkdir "$WORK/data"; cd "$WORK"
cp "$HERE/argo.config.js" .; cp "$HERE/tutorial.demo.ts" demos/
cp "$HERE/title.html" doc/; cp "$REPO/docs/images/home/logo.svg" doc/; cp "$REPO/docs/hetian-install.html" doc/install.html
python3 - "$HERE/scenes.json" "$VER" > demos/tutorial.scenes.json <<'P'
import json, sys
rows = json.loads(open(sys.argv[1], encoding="utf-8").read().replace("{VERSION}", sys.argv[2]))
print(json.dumps([{"scene": r["scene"], "text": r["text"], "overlay": {"type": "lower-third", "text": r["cap"], "placement": "bottom-center", "motion": "fade-in", "autoBackground": True}} for r in rows], ensure_ascii=False))
P
if [ ! -d node_modules/@argo-video ]; then
  [ -f package.json ] || npm init -y >/dev/null; npm pkg set type=module >/dev/null; PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm i -D @argo-video/cli@0.42.1 >/dev/null
fi
# 旧版 edge-tts 会被配音服务拒绝（403），所以用自己的一份
[ -x ttsenv/bin/edge-tts ] || { "$PY" -m venv ttsenv; ttsenv/bin/python -m pip install -q "edge-tts>=7.4.3"; }
curl -s -o /dev/null "http://127.0.0.1:$PORT/" && { echo "端口 $PORT 已被占用，换一个：PORT=8799 bash $0"; exit 1; }
PYTHONPATH="$REPO/restart/engine/src" "$PY" "$HERE/demo_panel.py" "$WORK/data" "$PORT" > panel.log 2>&1 & P=$!
trap 'kill $P 2>/dev/null || true' EXIT
for _ in $(seq 40); do sleep .5; curl -s "http://127.0.0.1:$PORT/healthz" | grep -q '"connected":true' && ok=1 && break; done
[ "${ok:-}" ] || { echo "演示面板没起来"; tail panel.log; exit 1; }
# 录屏组件直接用系统的 ffmpeg，浏览器用系统的 Chrome，都不另外下载
export PLAYWRIGHT_BROWSERS_PATH="$WORK/pw"
FF=$(node -e 'const b=JSON.parse(require("fs").readFileSync("node_modules/playwright-core/browsers.json")).browsers.find(x=>x.name==="ffmpeg");console.log("ffmpeg-"+b.revision)')
case "$(uname)" in Darwin) BIN=ffmpeg-mac ;; *) BIN=ffmpeg-linux ;; esac
mkdir -p "pw/$FF"; ln -sf "$(command -v ffmpeg)" "pw/$FF/$BIN"; touch "pw/$FF/INSTALLATION_COMPLETE"
export HT_PANEL="http://127.0.0.1:$PORT/" HT_DOC="file://$WORK/doc" HT_VERSION="$VER" HT_TTS="$WORK/ttsenv/bin/edge-tts"
npx argo pipeline tutorial
cp videos/tutorial.mp4 "$OUT/hetian-tutorial-$VER.mp4"
echo "成片：$OUT/hetian-tutorial-$VER.mp4"
