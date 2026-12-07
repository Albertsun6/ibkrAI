"""#50：选股页的「AI·环节」板块格和「峰哥关注」栏。

单独成文件，避免和 #52（个股详情页）改 test_stock_picks.py 冲突。
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.stock_picks import bucket_label, load_stock_picks
from ibkr_engine.web.app import create_app
from ibkr_engine.web.pages.lists import _watch_table

ENGINE_ROOT = Path(__file__).resolve().parents[1]
REAL_PICKS = ENGINE_ROOT / "config" / "stock_picks.json"


def _stock(symbol: str, bucket: str, **extra) -> dict:
    row = {
        "symbol": symbol,
        "name": f"{symbol} Inc.",
        "name_zh": None,
        "headquarters": "Somewhere, CA",
        "ceo": "Someone",
        "sector": "科技",
        "industry": "半导体",
        "bucket": bucket,
        "liquidity_score": 8,
        "adv_usd": 1e9,
        "avg_volume": 1e7,
        "spread_pct": 0.02,
        "spread_source": "估算（待开盘实测重跑）",
        "reason": "测试理由",
        "sources": [],
    }
    row.update(extra)
    return row


def _write(tmp_path: Path, *, watchlist=None, spread_status="点差为估算，待开盘实测重跑") -> Path:
    data = {
        "title": "选股",
        "data_as_of": "2026-10-02",
        "spread_status": spread_status,
        "method_summary": ["测试"],
        "stocks": [
            _stock("MU", "AI 产业链", ai_segment="存储", must_include=True),
            _stock("NVDA", "AI 产业链", ai_segment="算力芯片", must_include=True),
            _stock("JPM", "金融", sector="金融"),
        ],
    }
    if watchlist is not None:
        data["watchlist"] = watchlist
    path = tmp_path / "picks.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def _page(engine, path: Path) -> str:
    engine.cfg = replace(engine.cfg, stock_picks_path=path)
    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/picks")
    assert page.status_code == 200
    return page.text


def test_bucket_label():
    assert bucket_label("AI 产业链", "存储") == "AI·存储"
    assert bucket_label("AI 产业链", "") == "AI 产业链"
    assert bucket_label("金融", "") == "金融"
    # 只有 AI 产业链才拼环节，分散部分即使误带 ai_segment 也照原样
    assert bucket_label("科技", "存储") == "科技"


def test_rows_keep_group_key_and_show_segment(tmp_path):
    picks = load_stock_picks(_write(tmp_path))
    by_sym = {r["symbol"]: r for r in picks["rows"]}
    assert by_sym["MU"]["bucket"] == "AI·存储"
    assert by_sym["MU"]["group"] == "AI 产业链"
    assert by_sym["MU"]["ai_segment"] == "存储"
    assert by_sym["MU"]["must_include"] is True
    assert by_sym["JPM"]["bucket"] == by_sym["JPM"]["group"] == "金融"
    # 分组仍按原始名额，不会拆成「AI·存储」「AI·算力芯片」两组
    assert [g["bucket"] for g in picks["groups"]] == ["AI 产业链", "金融"]
    assert [r["symbol"] for r in picks["groups"][0]["rows"]] == ["MU", "NVDA"]
    assert picks["spread_status"] == "点差为估算，待开盘实测重跑"
    assert picks["watchlist"] == [] and picks["watch_count"] == 0


def test_page_shows_ai_segment_in_bucket_cell(engine, tmp_path):
    text = _page(engine, _write(tmp_path))
    assert re.search(r'<td[^>]*data-k="bucket"[^>]*>AI·存储</td>', text)
    assert re.search(r'<td[^>]*data-k="bucket"[^>]*>AI·算力芯片</td>', text)
    assert re.search(r'<td[^>]*data-k="bucket"[^>]*>金融</td>', text)
    assert 'id="picks-summary"' in text
    summary = text.split('id="picks-summary"', 1)[1].split("</p>", 1)[0]
    assert "3 只" in summary and "数据截至" not in summary and "只读" not in summary
    assert '<span id="picks-spread-status">点差为估算，待开盘实测重跑</span>' in text
    # 没有关注股：选股页仍有链接，关注页写「没有关注股」，主表不嵌小表。
    picks = text[text.index('id="page-picks"') : text.index('id="page-watch"')]
    assert 'href="#watch"' in picks
    assert 'id="picks-watch"' not in text
    assert 'id="watch-table"' not in text
    assert 'id="watch-empty"' in text


def test_page_shows_watchlist_outside_30(engine, tmp_path):
    watch = [
        _stock(
            "NOK", "峰哥关注", ai_segment="光通信", liquidity_score=6,
            watch_note="峰哥点名关注（光通信设备）", in_main_list="未入选：光通信环节排第 6",
        ),
        _stock("XYZ", "峰哥关注", liquidity_score=3, watch_note="测试低分", in_main_list="未入选：流动性不足"),
    ]
    text = _page(engine, _write(tmp_path, watchlist=watch))
    picks = text[text.index('id="page-picks"') : text.index('id="page-watch"')]
    watch_page = text[text.index('id="page-watch"') : text.index('id="page-stock"')]
    nav = text.split('<nav class="page-nav"', 1)[1].split("</nav>", 1)[0]
    assert 'href="#watch"' in picks
    assert 'href="#watch"' not in nav
    assert 'id="picks-watch"' not in text
    assert "峰哥关注" in watch_page and "2 只" in watch_page
    assert "不占 30 个名额" not in watch_page
    watch_html = watch_page[watch_page.index('id="watch-table"') : watch_page.index("</table>")]
    assert "NOK" in watch_html and "AI·光通信" in watch_html
    assert 'href="#stock/NOK"' in watch_html
    assert "未入选：光通信环节排第 6" in watch_html
    assert "峰哥点名关注（光通信设备）" in watch_html
    assert "不符合规则" in watch_html  # 3 分也照样显示，并标红
    # 关注股不算进主表：主表还是 3 行，摘要还是 3 只
    assert picks.count('class="picks-row"') == 3
    picks_summary = picks.split('id="picks-summary"', 1)[1].split("</p>", 1)[0]
    assert "3 只" in picks_summary and "数据截至" not in picks_summary
    assert "NOK" not in picks


def test_watch_table_empty_when_not_ok():
    assert _watch_table({"ok": False, "watchlist": [{"symbol": "NOK"}]}) == ""
    assert _watch_table({}) == ""
    assert _watch_table(None) == ""


def test_bad_watchlist_entries_ignored(tmp_path):
    picks = load_stock_picks(_write(tmp_path, watchlist=["NOK", 3, None]))
    assert picks["ok"] and picks["watchlist"] == []
    path = _write(tmp_path, watchlist={"NOK": 1})
    assert load_stock_picks(path)["watchlist"] == []


def test_real_file_ai_segments_and_watchlist():
    picks = load_stock_picks(REAL_PICKS)
    assert picks["ok"], picks["error"]
    ai = picks["groups"][0]
    assert ai["bucket"] == "AI 产业链" and len(ai["rows"]) >= 15
    for row in ai["rows"]:
        assert row["ai_segment"], row["symbol"]
        assert row["bucket"] == f"AI·{row['ai_segment']}"
    for group in picks["groups"][1:]:
        for row in group["rows"]:
            assert not row["bucket"].startswith("AI·"), row["symbol"]
    syms = {r["symbol"] for r in picks["rows"]}
    assert picks["watch_count"] >= 1
    for row in picks["watchlist"]:
        assert row["watch_note"] and row["in_main_list"]
        # 不在 30 只里的关注股，状态要写「未入选」
        if row["symbol"] not in syms:
            assert row["in_main_list"].startswith("未入选"), row
    assert "NOK" in {r["symbol"] for r in picks["watchlist"]}
