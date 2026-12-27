"""语音命中回放：把一组口语说法发给 Gemini Live，看调了什么工具、说了几句、多少字。

用假券商和临时目录，不连 Gateway、不碰线上数据，也不可能报单。
默认只列出说法；加 --spend 才会用本机的 Gemini 密钥真实调用（产生费用）。
对比改前改后：在两个版本的工作树里各跑一遍本脚本。

    PYTHONPATH=src python scripts/live_voice_replay.py --spend --out result.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

NAV = "ui_navigate"
PARALLEL = 4


def _stock(sym: str):
    return lambda n, a, r: n == NAV and str(r.get("navigated_to") or "").upper().endswith("/" + sym)


def _page(page: str):
    return lambda n, a, r: n == NAV and str(r.get("navigated_to") or "").startswith("#" + page)


def _tool(name: str, **want):
    return lambda n, a, r: n == name and all(a.get(k) == v for k, v in want.items())


# (说法, 命中条件, 类别)。条件为 None 表示不该调用任何工具
CASES = [
    ("打开 SpaceX", _stock("SPCX"), "打开"),
    ("开 Space X", _stock("SPCX"), "打开"),
    ("SpaceX", _stock("SPCX"), "打开"),
    ("帮我看一下太空探索", _stock("SPCX"), "打开"),
    ("打开闪迪", _stock("SNDK"), "打开"),
    ("打开谷歌", _stock("GOOGL"), "打开"),
    ("打开谷歌的股票", _stock("GOOGL"), "打开"),
    ("帮我打开特斯拉看看", _stock("TSLA"), "打开"),
    ("打开 NVIDIA", _stock("NVDA"), "打开"),
    ("切到 Apple", _stock("AAPL"), "打开"),
    ("打开 CoreWeave", _stock("CRWV"), "打开"),
    ("Palantir 打开一下", _stock("PLTR"), "打开"),
    ("打开持仓", _page("positions"), "页面"),
    ("看看我的持仓页面", _page("positions"), "页面"),
    ("切到挂单", _page("orders"), "页面"),
    ("打开新闻页", _page("news"), "页面"),
    ("打开设置", _page("status"), "页面"),
    ("去选股那一页", _page("picks"), "页面"),
    ("看交易历史", _page("trades"), "页面"),
    ("换成深色主题", _tool("ui_control"), "界面"),
    ("我现在有哪些持仓", _tool("account_overview"), "查询"),
    ("特斯拉现在多少钱", _tool("stock_decision_board", symbol="TSLA"), "查询"),
    ("150 块买 10 股苹果", _tool("prepare_order_preview", symbol="AAPL", side="BUY"), "下单预览"),
    ("帮我买点苹果", None, "缺参追问"),
    ("打开山地", _stock("SNDK"), "误听"),
    ("打开商汤 SDK", None, "误听"),
    ("打开 NT", None, "误听"),
]


class FakeBrowser:
    """顶替浏览器一端：送一句文字，收集事件。"""

    def __init__(self, text: str) -> None:
        self.events: list[dict] = []
        self.audio_bytes = 0
        self.ready = asyncio.Event()
        self.last_at = 0.0
        self._text, self._stage = text, 0
        self.done = asyncio.Event()

    async def receive(self) -> dict:
        if self._stage == 0:
            await self.ready.wait()
            self._stage = 1
            return {"type": "websocket.receive", "text": json.dumps({"type": "text", "text": self._text})}
        await self.done.wait()
        return {"type": "websocket.disconnect"}

    def _touch(self) -> None:
        self.last_at = asyncio.get_running_loop().time()

    async def send_json(self, obj: dict) -> None:
        self.events.append(obj)
        self._touch()
        if obj.get("type") == "ready":
            self.ready.set()

    async def send_bytes(self, data: bytes) -> None:
        self.audio_bytes += len(data)
        self._touch()

    async def accept(self) -> None: ...
    async def close(self, *_a, **_k) -> None: ...


def build_engine(tmp: Path):
    os.environ.update({
        "IBKR_ENGINE_LOAD_DOTENV": "0", "IBKR_ENGINE_NEWS_MONITOR_DISABLE": "1", "IBKR_ENGINE_ACCOUNT_MODE": "paper",
        "IBKR_ENGINE_PANEL_AUTH": "token", "IBKR_ENGINE_PANEL_TOKEN": "replay-only", "IBKR_ENGINE_ALLOW_MISSING_TOKENS": "1",
        "IBKR_ENGINE_WATCHLIST_PANEL": str(tmp / "watchlist.json"),
    })
    from ibkr_engine import config
    config.hydrate_keychain_into_environ = lambda *_a, **_k: None  # 不把其他密钥带进来
    from helpers import enabled_example_strategy
    from ibkr_engine.clock import SystemClock
    from ibkr_engine.ib.fake import FakeBroker
    from ibkr_engine.ib.safe_client import SafeBroker
    from ibkr_engine.models import AccountPnL, Position, Quote
    from ibkr_engine.notify import WebhookNotifier
    from ibkr_engine.runtime import Engine
    from ibkr_engine.state_machine import EngineStore

    cfg = config.load_config(data_dir=tmp, load_dotenv=False)
    broker = FakeBroker(
        quotes=[Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1)],
        positions=[Position("AAPL", 265598, qty=10.0, market_price=190.0)],
        pnl=AccountPnL(daily_pnl=0.0, unrealized_pnl=0.0, realized_pnl=0.0, net_liquidation=100000),
        readonly_confirmed=False,
    )
    clock = SystemClock()
    return broker, Engine(cfg, EngineStore.open(cfg.sqlite_path, clock=clock), SafeBroker(broker),
                          enabled_example_strategy(tmp / "strategy.yaml"), notifier=WebhookNotifier("", ""), clock=clock)


CALLS: dict[int, list[tuple[str, dict, dict]]] = {}  # 每句各用一个 broker，按它区分是谁调的工具


def install_recorder() -> None:
    from ibkr_engine import gemini_live

    original = gemini_live._exec_tool_inproc

    def _record(*args):
        res = original(*args)
        CALLS[id(args[2])].append((args[4], dict(args[5]), res if isinstance(res, dict) else {}))
        return res

    gemini_live._exec_tool_inproc = _record


async def run_case(engine, text: str) -> dict:
    from ibkr_engine import gemini_live
    from ibkr_engine.ai_actions import AIActionBroker

    broker = AIActionBroker()
    calls = CALLS[id(broker)] = []
    ws = FakeBrowser(text)
    task = asyncio.create_task(gemini_live.run_gemini_live_ws(
        ws, engine=engine, news_service=None, ai_broker=broker, accepted=True, binary_audio=True))
    loop = asyncio.get_running_loop()
    end = loop.time() + 30
    try:
        while loop.time() < end and not task.done():
            await asyncio.sleep(0.25)
            replied = ws.audio_bytes or calls
            if replied and loop.time() - ws.last_at > 4.0:
                break
    finally:
        ws.done.set()
        await asyncio.wait([task], timeout=5)
    said, buf = [], ""
    for ev in ws.events:
        if ev["type"] == "bot_transcript":
            buf += ev["text"]
        elif ev["type"] == "turn_complete" and buf:
            said.append(buf)
            buf = ""
    if buf:
        said.append(buf)
    ready = next((e for e in ws.events if e["type"] == "ready"), {})
    return {
        "calls": calls, "said": said, "audio_sec": round(ws.audio_bytes / 48000, 1), "model": ready.get("model"),
        "vocabulary": ready.get("vocabulary"), "errors": [e.get("error") for e in ws.events if e["type"] == "error"],
        "unbacked": any(e["type"] == "unbacked_claim" for e in ws.events),
    }


async def main_async(out: Path | None) -> int:
    rows = []
    with tempfile.TemporaryDirectory() as td:
        broker, engine = build_engine(Path(td))
        install_recorder()
        gate = asyncio.Semaphore(PARALLEL)

        async def _one(text: str) -> dict:
            async with gate:
                return await run_case(engine, text)

        results = await asyncio.gather(*(_one(c[0]) for c in CASES))
        for (text, want, kind), r in zip(CASES, results, strict=True):
            r["hit"] = (not r["errors"]) and (any(want(*c) for c in r["calls"]) if want else not r["calls"])
            r.update(text=text, kind=kind, calls=[[n, a] for n, a, _ in r["calls"]])
            rows.append(r)
            print("对" if r["hit"] else "错", kind, text, "|", [c[0] for c in r["calls"]], "|", r["said"], f"{r['audio_sec']}s", r["errors"] or "")
        assert not getattr(broker, "placed_orders", []), "回放绝不能产生委托"
    hits = sum(r["hit"] for r in rows)
    quiet = [r for r in rows if r["kind"] in {"打开", "页面", "界面"} and r["hit"]]
    print(f"命中 {hits}/{len(rows)}；说两句以上 {sum(len(r['said']) > 1 for r in rows)} 句；"
          f"界面操作成功后仍出声 {sum(r['audio_sec'] > 0 for r in quiet)}/{len(quiet)}；平均出声 {sum(r['audio_sec'] for r in rows) / len(rows):.1f} 秒")
    if out:
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spend", action="store_true", help="真实调用 Gemini（用本机密钥，产生费用）")
    ap.add_argument("--out", type=Path)
    ns = ap.parse_args()
    if not ns.spend:
        for text, _want, kind in CASES:
            print(kind, text)
        print(f"共 {len(CASES)} 句。未加 --spend，没有调用 Gemini。")
        return 0
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
    return asyncio.run(main_async(ns.out))


if __name__ == "__main__":
    raise SystemExit(main())
