"""#62 阶段 1：峰哥关注拆到 #watch；选股主表公司 / 总部 / CEO 拆成中英两列。

英文三列带 default_hidden，本阶段仍然显示。列配置（隐藏、调顺序）是阶段 2。
"""

from __future__ import annotations

import json
from pathlib import Path

from ibkr_engine.stock_picks import load_stock_picks, plain_english
from ibkr_engine.web.pages.lists import LIST_COLUMNS, _picks_table, _watch_table

ENGINE_ROOT = Path(__file__).resolve().parents[1]
REAL_PICKS = ENGINE_ROOT / "config" / "stock_picks.json"

PICK_LABELS = (
    "板块",
    "代码",
    "名称",
    "英文名",
    "总部",
    "总部（英文）",
    "老板",
    "老板（英文）",
    "市净率",
    "股息率",
    "5 日涨幅",
    "10 日涨幅",
    "近半年",
    "年初至今涨幅",
    "所属行业",
    "流动性",
    "今日范围",
)
ENGLISH_KEYS = ("name_en", "headquarters", "ceo_en")


def test_plain_english_strips_chinese_parens_and_keeps_english_parens():
    assert plain_english("NVIDIA Corporation（英伟达）") == "NVIDIA Corporation"
    assert plain_english("Apple Inc.（苹果）") == "Apple Inc."
    assert plain_english("Space Exploration Technologies Corp. (SpaceX)（太空探索技术公司）") == (
        "Space Exploration Technologies Corp. (SpaceX)"
    )
    assert plain_english("Alphabet Inc. (Class A)（谷歌母公司 Alphabet）") == "Alphabet Inc. (Class A)"
    assert plain_english("Costco Wholesale Corporation（开市客（好市多））") == "Costco Wholesale Corporation"
    assert plain_english("Jensen Huang（黄仁勋）") == "Jensen Huang"
    assert plain_english("Ted Sarandos、Greg Peters（联席 CEO）") == "Ted Sarandos、Greg Peters"
    assert plain_english("联席 CEO：Ted Sarandos、Greg Peters") == "Ted Sarandos、Greg Peters"
    assert plain_english("Co-CEO: Jane Doe") == "Co-CEO: Jane Doe"
    assert plain_english("Andy O'Brien (Andrew M. O'Brien)") == "Andy O'Brien (Andrew M. O'Brien)"
    assert plain_english("Lisa Su") == "Lisa Su"
    # 只剩中文时英文列留空，页面显示「—」。
    assert plain_english("联席 CEO：泰德·萨兰多斯、格雷格·彼得斯") == ""
    assert plain_english("（英伟达）") == ""
    assert plain_english("") == ""


def test_real_file_splits_name_and_ceo():
    loaded = load_stock_picks(REAL_PICKS)
    by_sym = {row["symbol"]: row for row in loaded["rows"]}
    assert by_sym["AAPL"]["name_zh"] == "苹果"
    assert by_sym["AAPL"]["name_en"] == "Apple Inc."
    assert by_sym["AAPL"]["ceo_zh"] == "约翰·特努斯"
    assert by_sym["AAPL"]["ceo_en"] == "John Ternus"
    assert by_sym["NVDA"]["ceo_en"] == "Jensen Huang"
    assert by_sym["NFLX"]["ceo_en"] == "Ted Sarandos、Greg Peters"
    assert by_sym["NFLX"]["ceo_zh"].startswith("联席 CEO")
    assert by_sym["SPCX"]["name_en"] == "Space Exploration Technologies Corp. (SpaceX)"
    assert by_sym["GOOGL"]["name_en"] == "Alphabet Inc. (Class A)"
    assert by_sym["COST"]["name_en"] == "Costco Wholesale Corporation"
    assert by_sym["AAPL"]["headquarters"] == "Cupertino, California, USA"
    assert by_sym["AAPL"]["headquarters_zh"] == "美国加州库比蒂诺"
    for row in loaded["rows"]:
        assert row["name_en"] and not any("\u4e00" <= ch <= "\u9fff" for ch in row["name_en"]), row["symbol"]
        assert row["ceo_en"] and not any("\u4e00" <= ch <= "\u9fff" for ch in row["ceo_en"]), row["symbol"]
    watch = {row["symbol"]: row for row in loaded["watchlist"]}
    assert watch["NOK"]["name_zh"] == "诺基亚"
    assert watch["NOK"]["name_en"] == "Nokia Oyj"


def test_pick_columns_default_hides_english_until_configured():
    cols = LIST_COLUMNS["picks"]
    assert [col["label"] for col in cols] == list(PICK_LABELS)
    hidden = [col["key"] for col in cols if col.get("default_hidden") == "1"]
    assert hidden == list(ENGLISH_KEYS) + ["day_range"]
    for col in cols:
        if col["key"] not in ENGLISH_KEYS and col["key"] != "day_range":
            assert "default_hidden" not in col
    html = _picks_table(load_stock_picks(REAL_PICKS))
    shown = (
        "板块",
        "代码",
        "名称",
        "总部",
        "老板",
        "市净率",
        "股息率",
        "5 日涨幅",
        "10 日涨幅",
        "近半年",
        "年初至今涨幅",
        "所属行业",
        "流动性",
    )
    for label in shown:
        assert f'data-label="{label}"' in html
    for label in ("英文名", "总部（英文）", "老板（英文）", "今日范围"):
        assert f'data-label="{label}"' not in html
    row = html[html.index('data-symbol="AAPL"') : html.index("</tr>", html.index('data-symbol="AAPL"'))]
    assert row.count("<td") == 13
    assert ">苹果</a>" in row and "Apple Inc." not in row
    assert ">美国加州库比蒂诺</td>" in row and "Cupertino" not in row
    assert ">约翰·特努斯</td>" in row and "John Ternus" not in row


def test_watch_table_links_symbol_like_the_main_table():
    picks = load_stock_picks(REAL_PICKS)
    html = _watch_table(picks)
    assert 'id="watch-table"' in html
    assert 'href="#stock/NOK"' in html
    assert "class=\"stock-link\"" in html
    # 原关注表的六列还在，公司名称仍是中英合在一起的那一格。
    assert "<th>代码</th>" in html
    assert '<th title="公司名称">名称</th>' in html
    assert "<th>AI 环节</th>" in html
    assert "<th>是否入选</th>" in html
    assert '<th title="流动性评分">流动性</th>' in html
    assert "<th>关注理由</th>" in html
    assert "Nokia Oyj（诺基亚）" in html
    assert "未入选" in html
    raw = json.loads(REAL_PICKS.read_text(encoding="utf-8"))
    assert raw["watchlist"][0]["watch_note"][:12] in html
    css = (ENGINE_ROOT / "src" / "ibkr_engine" / "web" / "static" / "app.css").read_text(encoding="utf-8")
    assert "#watch-table th" in css and "white-space: nowrap" in css
    assert "font-size" not in css.split("#watch-table th", 1)[1].split("}", 1)[0]
