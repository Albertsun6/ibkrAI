"""全局提示词单一真源（prompts.json / prompts.py / DeskGlossary.msg）一致性与商业精简硬门禁。"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ibkr_engine import glossary, prompts

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"

BANNED_REDUNDANCIES = (
    "限价 LMT",
    "限价（LMT）",
    "限价单 (LMT)",
    "限价单（LMT）",
    "市价（MKT）",
    "止损限价（STP LMT）",
    "即成即撤（IOC）",
    "当日有效（DAY）",
    "看涨 Call",
    "看跌 Put",
    "正股（STK）",
    "单腿期权（OPT）",
    "请确认价格",
    "请核对限价",
    "请自行核对",
    "这张单没有生成",
    "避免没看见",
    "这个限价",
)


def test_prompts_ssot_schema_conciseness_and_safety_anchors():
    data = prompts.load_prompts()
    domains = set(data["domains"])
    assert domains == {"guard", "ticket", "max_qty", "ibkr", "submit", "modal"}

    entries = data["prompts"]
    assert len(entries) >= 90

    placeholder_re = re.compile(r"\{[a-zA-Z0-9_]+\}")
    bad_format_re = re.compile(r"\{[^}]*:[^}]*\}")

    for key, entry in entries.items():
        assert isinstance(entry, dict), key
        assert {"text", "domain", "level", "max_len", "frontend"} <= set(entry), key
        assert entry["domain"] in domains, key
        assert key.startswith(entry["domain"] + "."), f"key {key} must match domain {entry['domain']}"
        assert entry["level"] in {"error", "warn", "info"}, key

        text = str(entry["text"] or "").strip()
        assert text, f"empty prompt text for {key}"
        assert not text.endswith("。"), f"{key} 禁止以句号结尾: {text!r}"
        assert not bad_format_re.search(text), f"{key} 禁止使用 Python 专属格式修饰符: {text!r}"
        for banned in BANNED_REDUNDANCIES:
            assert banned not in text, f"{key} 包含禁用冗余词 {banned!r}: {text!r}"

        skeleton = placeholder_re.sub("", text)
        assert len(skeleton) <= int(entry["max_len"]), (
            f"{key} 静态骨架长度 {len(skeleton)} 超过预算 {entry['max_len']}: {text!r}"
        )

    # 核心风控与分类不变式锚词
    assert "盘外价格笼子" in prompts.msg("guard.ext_price_cage", ref="114.88", pct="13.0")
    assert "LULD" in prompts.msg("guard.ext_luld_reject", ref="114.88", pct="30.6")
    assert "盘外流动性偏薄" in prompts.msg("guard.ext_wide_spread", pct="2.1", bid="99.00", ask="101.10")
    assert "不是实时价" in prompts.msg("guard.quote_frozen") and "冻结" in prompts.msg("guard.quote_frozen")
    assert "不是实时价" in prompts.msg("guard.quote_delayed") and "延时" in prompts.msg("guard.quote_delayed")
    assert "whatIf 没有返回结果" in prompts.msg("submit.whatif_timeout")
    assert "保证金不足" in prompts.msg("ibkr.margin_gap", elv="$73,114.99", kind="初始保证金", req="$74,674.14", gap="$1,559.15", tag=" [#201]")
    assert "现金不足" in prompts.msg("ibkr.cash_gap", avail="$1,000.00", need="$2,000.00", gap="$1,000.00", tag=" [#201]")
    assert "融券" in prompts.msg("ibkr.short_restricted", tag=" [#201]") and "卖空" in prompts.msg("ibkr.short_restricted", tag=" [#201]")
    assert "只读" in prompts.msg("ibkr.readonly", tag=" [#321]")

    # 缺参安全兜底不抛错
    assert "{ref}" in prompts.msg("guard.ext_price_cage", pct="13.0")


def test_frontend_prompts_sync_and_node_vm_parity():
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "sync_glossary.py"), "--check"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout

    fe_prompts = prompts.export_frontend_prompts()
    assert len(fe_prompts) >= 12
    assert glossary.export_frontend_payload()["prompts"] == fe_prompts

    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const fe = JSON.parse(process.argv[2]);
const ctx = {
  window: null,
  document: { readyState: "complete", addEventListener() {}, getElementById() { return null; }, querySelector() { return null; } },
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
const G = ctx.window.DeskGlossary;
assert(typeof G.msg === "function", "DeskGlossary.msg missing");
for (const [k, expected] of Object.entries(fe)) {
  assert.strictEqual(G.msg(k, null, "FALLBACK"), expected, "mismatch for " + k);
}
assert.strictEqual(G.msg("nonexistent.key", null, "默认兜底"), "默认兜底");
console.log("PROMPTS_VM_OK");
"""
    vm_proc = subprocess.run(
        [node, "-e", script, str(STATIC / "desk-core.js"), json.dumps(fe_prompts, ensure_ascii=False)],
        capture_output=True,
        text=True,
    )
    assert vm_proc.returncode == 0, vm_proc.stderr or vm_proc.stdout
    assert "PROMPTS_VM_OK" in vm_proc.stdout


def test_order_modal_inline_fallbacks_match_prompts_ssot():
    """确保 order-modal.js、order-modal-views.js 与 order-ticket-form.js 中所有 _m("key", "fallback") 的回退字面量与 prompts.json 100% 字节级一致。"""
    src = (
        (STATIC / "order-modal.js").read_text(encoding="utf-8")
        + "\n"
        + (STATIC / "order-modal-views.js").read_text(encoding="utf-8")
        + "\n"
        + (STATIC / "order-ticket-form.js").read_text(encoding="utf-8")
    )
    fe = prompts.export_frontend_prompts()
    calls = re.findall(r'_m\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)', src)
    assert len(calls) >= 10
    for key, fb in calls:
        assert key in fe, f"order-modal.js 引用了未在 prompts.json 声明为 frontend=true 的键: {key}"
        assert fb == fe[key], f"order-modal.js 中 _m({key!r}) fallback {fb!r} 与 prompts.json {fe[key]!r} 不一致"
