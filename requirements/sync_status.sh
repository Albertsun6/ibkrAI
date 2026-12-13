#!/usr/bin/env bash
# 需求状态总表生成脚本（只读）
# 从 GitHub Issues（标签「需求」）读取所有需求，重新生成 requirements/STATUS.md。
# 只读 issues，不修改任何 issue、标签或看板。依赖：已登录的 gh（自带 jq 引擎，不需要另装 jq）。
#
# 用法：
#   requirements/sync_status.sh            # 写到脚本同目录的 STATUS.md
#   requirements/sync_status.sh -          # 打印到标准输出
#   REPO=owner/name requirements/sync_status.sh
set -euo pipefail

REPO="${REPO:-Albertsun6/ibkrAI}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="${1:-$SCRIPT_DIR/STATUS.md}"

read -r -d '' JQ_PROG <<'JQ' || true
def lab($p): [.labels[].name | select(startswith($p)) | ltrimstr($p)];
def st: (lab("状态:") | first) // "未标状态";
def pri: (lab("优先级:") | first) // "-";
def mods: (lab("模块:") | join("、")) | if . == "" then "-" else . end;
def esc: gsub("\\|"; "\\|");
["待讨论","已确认","开发中","待审","已完成","搁置","未标状态"] as $order
| . as $all
| ( "## 汇总", "",
    "| 状态 | 条数 |", "|---|---|",
    ( $order[] as $s
      | ($all | map(select(st == $s)) | length) as $c
      | select($c > 0)
      | "| \($s) | \($c) |" ),
    "| **合计** | **\($all | length)** |", "",
    ( $order[] as $s
      | ($all | map(select(st == $s)) | sort_by(.number)) as $g
      | select(($g | length) > 0)
      | "## \($s)（\($g | length)）", "",
        "| # | 标题 | 优先级 | 模块 | Issue 开/关 |", "|---|---|---|---|---|",
        ( $g[] | "| [#\(.number)](\(.url)) | \(.title | esc) | \(pri) | \(mods) | \(if .state == "OPEN" then "开" else "关" end) |" ),
        "" )
  )
JQ

BODY="$(gh issue list -R "$REPO" --label "需求" --state all --limit 500 \
  --json number,title,state,labels,url --jq "$JQ_PROG")"

if [[ "$BODY" == *"| **合计** | **0** |"* && "$OUT" != "-" && "${FORCE_EMPTY:-0}" != "1" && -f "$OUT" ]]; then
  echo "跳过覆盖：$REPO 当前标签「需求」的 GitHub Issues 为 0 条；历史归档快照保持不变（现行唯一待办真源见仓库根目录 TODO.md）。如需强制覆写空表请设 FORCE_EMPTY=1。" >&2
  exit 0
fi

NOW="$(TZ=Asia/Hong_Kong date '+%Y-%m-%d %H:%M')"
CONTENT="# 需求状态总表（快照）

> 由 \`requirements/sync_status.sh\` 从 GitHub Issues（标签「需求」）自动生成，生成时间：${NOW} HKT。
> 这是快照，实时状态以 Issues / 看板为准：https://github.com/${REPO}/issues?q=is%3Aissue%20label%3A%E9%9C%80%E6%B1%82
> 请勿手工编辑本文件，重新运行脚本即可刷新。

${BODY}"

if [[ "$OUT" == "-" ]]; then
  printf '%s\n' "$CONTENT"
else
  tmp="$(mktemp)"
  printf '%s\n' "$CONTENT" > "$tmp"
  mv "$tmp" "$OUT"
  echo "已写入 $OUT"
fi
