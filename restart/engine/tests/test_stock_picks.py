"""选股页：只读 JSON，不连 IB。"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.picks_market import PICKS_LINE_BUDGET, plan_picks_market_data
from ibkr_engine.stock_picks import (
    BUCKET_ORDER,
    bilingual_label,
    company_label,
    format_adv_usd,
    format_spread_pct,
    load_stock_picks,
    score_view,
)
from ibkr_engine.web.app import create_app

ENGINE_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_PICKS = ENGINE_ROOT / "tests" / "fixtures" / "stock_picks_example.json"
REAL_PICKS = ENGINE_ROOT / "config" / "stock_picks.json"
# 峰哥手动加的自选股：reason 里写「自选加入」，不占 30 只规则名额，不按流动性评分排名。
MANUAL_PICK_MARK = "自选加入"


def _rule_based(stocks):
    """按 #50 规则选出的那 30 只（去掉峰哥手动加的自选股）。"""
    return [s for s in stocks if MANUAL_PICK_MARK not in (s.get("reason") or "")]


def test_example_file_renders_columns(engine):
    # 读测试样例（EXAMPLE 占位），不依赖会随时更新的真实 config/stock_picks.json
    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/picks")
    assert page.status_code == 200
    text = page.text
    assert "<title>选股</title>" in text
    assert 'href="#picks"' in text
    assert ">选股</a>" in text
    for column in ("板块", "代码", "名称", "总部", "老板", "市净率", "股息率", "5 日涨幅", "所属行业", "流动性"):
        assert f'data-label="{column}"' in text
    picks_table = text[text.index('id="picks-table"') : text.index("</table>", text.index('id="picks-table"'))]
    for column in ("英文名", "总部（英文）", "老板（英文）"):
        assert f'data-label="{column}"' not in picks_table
    assert text.count('class="picks-table"') == 1
    assert text.count('class="picks-row"') == 3
    # #52：不再有下拉展开行；代码、公司名是详情页链接。
    assert "picks-detail" not in text and "picks-toggle" not in text
    assert 'href="#stock/AAPL"' in text
    assert "AAPL" in text
    assert "苹果" in text and "Apple Inc." in text
    assert "Apple Inc.（苹果）" not in text
    assert "Apple Inc. · 苹果" not in text
    assert "（苹果） · 苹果" not in text
    assert "Tim Cook" in text
    assert "筛选方法" in text
    assert "临时取值，等峰哥定" in text
    help_text = text[text.index('id="help-picks"') : text.index('id="help-names"')]
    assert "2026-10-03" in help_text
    picks_page = text[text.index('id="page-picks"') : text.index('id="page-watch"')]
    picks_summary = picks_page.split('id="picks-summary"', 1)[1].split("</p>", 1)[0]
    assert "3 只" in picks_summary and "数据截至" not in picks_summary and "只读" not in picks_summary
    assert "EXAMPLE" in text
    assert "科技" in text and "金融" in text and "能源" in text
    picks = text[text.index('id="page-picks"') : text.index('id="page-watch"')]
    assert "<h3>" not in picks
    assert "<details" not in picks
    # 说明文字搬到 #help 的「选股」一节，选股页只留一个小链接。
    assert 'href="#help?s=picks"' in picks
    help_picks = text[text.index('id="help-picks"') : text.index('id="help-names"')]
    for title in ("数据说明", "筛选方法", "临时取值，等峰哥定", "备注"):
        assert f"<h4>{title}</h4>" in help_picks
    assert 'id="picks-summary"' in picks
    assert "S&P" not in picks.split('id="picks-summary"', 1)[1].split("</p>", 1)[0]
    assert "/static/list-table.js" in text
    assert 'data-type="num"' in picks
    assert 'data-sort="score"' in picks


def test_missing_file_is_200(engine, tmp_path):
    engine.cfg = replace(engine.cfg, stock_picks_path=tmp_path / "missing.json")
    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/picks")
    assert page.status_code == 200
    assert "选股数据文件不存在" in page.text
    assert "<title>选股</title>" in page.text


def test_bad_json_is_200(engine, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    engine.cfg = replace(engine.cfg, stock_picks_path=bad)
    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/picks")
    assert page.status_code == 200
    assert "选股数据无法解析" in page.text


def test_picks_open_without_login(engine):
    client = TestClient(create_app(engine))
    page = client.get("/picks", follow_redirects=False)
    assert page.status_code == 200
    assert "<title>选股</title>" in page.text
    assert 'action="/login"' not in page.text


def test_low_score_is_flagged(tmp_path):
    path = tmp_path / "one.json"
    path.write_text(
        json.dumps(
            {
                "title": "选股",
                "generated_at": "2026-10-04T00:00:00+08:00",
                "data_as_of": "2026-10-03",
                "stocks": [
                    {
                        "rank": 1,
                        "symbol": "LOW",
                        "name": "Low Score Co",
                        "bucket": "基本面",
                        "liquidity_score": 5,
                        "adv_usd": 1e8,
                        "avg_volume": 1e6,
                        "spread_pct": 0.2,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    loaded = load_stock_picks(path)
    assert loaded["ok"] is True
    row = loaded["groups"][0]["rows"][0]
    assert row["score_warn"] == "不符合规则"
    assert row["score_css"] == "score-low"
    assert score_view(9)["css"] == "score-high"
    assert score_view(6)["css"] == ""
    assert format_adv_usd(1.23e10) == "123 亿美元"
    assert format_spread_pct(0.012) == "0.012%"


def test_company_label_keeps_chinese_once():
    assert company_label("Apple Inc.", "苹果") == "Apple Inc.（苹果）"
    assert company_label("Apple Inc.（苹果）", "苹果") == "Apple Inc.（苹果）"
    assert company_label("JPMorgan Chase & Co.", "") == "JPMorgan Chase & Co."
    assert " · " not in company_label("Apple Inc.（苹果）", "苹果")


def test_real_config_file_loads():
    """真实选股文件能加载。不断言具体金额，数据更新后不必改测试。"""
    loaded = load_stock_picks(REAL_PICKS)
    assert loaded["ok"] is True, loaded["error"]
    raw = json.loads(REAL_PICKS.read_text(encoding="utf-8"))
    # 原先 30 只规则名额里的 BE 已改到「AI 电力基建」并写成自选加入，规则名额剩下 29 只。
    # 峰哥手动加的自选股另算，总数 = 文件里的条数。
    assert len(_rule_based(raw["stocks"])) == 29
    assert loaded["count"] == len(raw["stocks"])
    assert len(loaded["rows"]) == len(raw["stocks"])
    # #50：AI 产业链排最前（BE 移走后是 14 只），后面是分散底仓（科技/金融/医疗/消费/能源/工业 + 基本面）。
    # 峰哥自选分组接在后面：银行、黄金、AI 电力基建。
    order = ["AI 产业链", "科技", "金融", "医疗", "消费", "能源", "工业", "基本面", "银行", "黄金", "AI 电力基建"]
    groups = [group["bucket"] for group in loaded["groups"]]
    assert groups == [name for name in order if name in groups]
    assert list(BUCKET_ORDER) == order
    assert groups[-3:] == ["银行", "黄金", "AI 电力基建"]
    assert groups[0] == "AI 产业链" and len(loaded["groups"][0]["rows"]) == 15
    ai_syms = {item["symbol"] for item in raw["stocks"] if item["bucket"] == "AI 产业链"}
    assert {"ANT", "MU", "NVDA", "SPCX", "TSLA"} <= ai_syms  # 峰哥点名必进
    assert "BE" not in ai_syms
    by_sym = {row["symbol"]: row for row in loaded["rows"]}
    assert by_sym["AAPL"]["display_name"] == "Apple Inc.（苹果）"
    assert all(" · " + row["name_zh"] not in row["display_name"] for row in loaded["rows"] if row["name_zh"])
    # 黄金正好这 11 只，顺序固定。AI 电力基建正好 19 只，BE 在最后。这两组和 AI 产业链没有相同代码。
    # 各组代码互不重复；旧代码 GOLD 不进名单（巴里克 2025-05 起在纽交所用 B）。
    power_19 = ["CEG", "VST", "TLN", "NRG", "NEE", "ETR", "BEP", "D", "AEP", "SO", "DUK", "XEL", "PCG", "AES", "OKLO", "SMR", "CCJ", "GEV", "BE"]
    gold_11 = ["NEM", "AEM", "B", "AU", "GFI", "KGC", "WPM", "FNV", "RGLD", "SIG", "SII"]
    gold = next(group for group in loaded["groups"] if group["bucket"] == "黄金")
    power = next(group for group in loaded["groups"] if group["bucket"] == "AI 电力基建")
    assert [row["symbol"] for row in gold["rows"]] == gold_11
    assert [row["symbol"] for row in power["rows"]] == power_19
    assert len(power["rows"]) == 19
    assert by_sym["BE"]["group"] == "AI 电力基建"
    assert not ({row["symbol"] for row in gold["rows"]} | {row["symbol"] for row in power["rows"]}) & ai_syms
    buckets_by_sym = {}
    for item in raw["stocks"] + raw.get("watchlist", []):
        buckets_by_sym.setdefault(item["symbol"], []).append(item.get("bucket"))
    for sym in gold_11:
        assert buckets_by_sym[sym] == ["黄金"]
    assert "GLD" not in by_sym and "GOLD" not in by_sym
    assert by_sym["NEM"]["group"] == "黄金"
    assert by_sym["B"]["group"] == "黄金"
    assert by_sym["BEP"]["display_name"].startswith("Brookfield Renewable Partners L.P.")
    assert by_sym["D"]["symbol"] == "D"
    # 名单长过 40 行预算时只是多出来的不订，不报错，预算本身不放大。
    assert PICKS_LINE_BUDGET == 40
    assert len(loaded["rows"]) > PICKS_LINE_BUDGET
    plan = plan_picks_market_data(
        active=True,
        wanted=[row["symbol"] for row in loaded["rows"]],
        already=set(),
        owned=set(),
        keep=set(),
    )
    assert len(plan["subscribe"]) == PICKS_LINE_BUDGET
    assert plan["deferred"]
    assert "NEM" in plan["subscribe"] or "NEM" in plan["deferred"]


def test_real_picks_page_is_one_collapsed_table(engine):
    engine.cfg = replace(engine.cfg, stock_picks_path=REAL_PICKS)
    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/picks")
    assert page.status_code == 200
    text = page.text
    picks = text[text.index('id="page-picks"') : text.index('id="page-watch"')]
    loaded = load_stock_picks(REAL_PICKS)
    assert picks.count('class="picks-table"') == 1
    assert picks.count('class="picks-row"') == loaded["count"]
    assert "picks-detail" not in picks and "▸" not in picks
    # 默认只显示代码和中文名链接。英文名在格子数据里，打开那列才画出来。
    expect_links = sum(1 + bool(row["name_zh"]) for row in loaded["rows"])
    assert picks.count('class="stock-link" href="#stock/') == expect_links
    assert "板块" in picks
    assert ">苹果</a>" in picks and ">Apple Inc.</a>" not in picks
    assert "Apple Inc.（苹果）" not in picks
    assert "（苹果） · 苹果" not in picks
    assert "谷歌母公司 Alphabet） · 谷歌母公司 Alphabet" not in picks
    summary = picks.split('id="picks-summary"', 1)[1].split("</p>", 1)[0]
    assert f"{loaded['count']} 只" in summary and "数据截至" not in summary and "只读" not in summary
    assert "<details" not in picks
    help_picks = text[text.index('id="help-picks"') : text.index('id="help-names"')]
    for title in ("数据说明", "筛选方法", "临时取值，等峰哥定", "备注"):
        assert f"<h4>{title}</h4>" in help_picks
    summary = picks.split('id="picks-summary"', 1)[1].split("</p>", 1)[0]
    assert "候选全集" not in summary
    js = (ENGINE_ROOT / "src" / "ibkr_engine" / "web" / "static" / "list-table.js").read_text(encoding="utf-8")
    assert "sortRows" in js
    assert "ibkr-list-sort:" in js


def _row_in_view(locator) -> bool:
    """行要落在表格滚动容器里，并且容器本身在视口内。只看窗口高度会把容器下面的行算进去。"""
    return locator.evaluate(
        """el => {
          const r = el.getBoundingClientRect();
          const box = document.querySelector("#desk-tablewrap").getBoundingClientRect();
          return r.height > 0
            && r.top >= box.top - 1
            && r.bottom <= box.bottom + 1
            && box.top >= 0
            && box.bottom <= window.innerHeight + 1;
        }"""
    )


def test_mouse_wheel_scrolls_tjx_into_view(engine):
    """滚轮要能把最后一行滚进 1152x650 视口。证明滚的是表格容器，不是改 scrollTop。
    （原来最后一行是 TJX；#50 换名单后取文件里的最后一行，名单再变也不用改测试。）"""
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    from test_panel_push import live_server

    engine.cfg = replace(engine.cfg, stock_picks_path=REAL_PICKS)
    engine.start()
    app = create_app(engine)
    with live_server(app) as base:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel="chrome",
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            page = browser.new_page(viewport={"width": 1152, "height": 650})
            try:
                page.goto(base + "/picks")
                page.locator('#desk-tabs button[data-g="全部"]').click()
                page.wait_for_selector("#desk-tablewrap")
                scroller = page.locator("#desk-tablewrap")
                last_sym = load_stock_picks(REAL_PICKS)["rows"][-1]["symbol"]
                tjx = page.locator(f'#desk-tb tr[data-symbol="{last_sym}"]')
                assert tjx.count() == 1
                assert not _row_in_view(tjx)
                scroller.hover()
                before = scroller.evaluate("el => el.scrollTop")
                page.mouse.wheel(0, 500)
                page.wait_for_timeout(100)
                after = scroller.evaluate("el => el.scrollTop")
                assert after > before, "滚轮没有让选股表格容器滚动"
                for _ in range(40):
                    if _row_in_view(tjx):
                        break
                    page.mouse.wheel(0, 400)
                    page.wait_for_timeout(30)
                assert _row_in_view(tjx), f"滚轮滚完后 {last_sym} 仍不在视口里"
                header = page.locator("#desk-th th").first
                stuck = header.evaluate(
                    """el => {
                      const head = el.getBoundingClientRect();
                      const box = document.querySelector('#desk-tablewrap').getBoundingClientRect();
                      return head.top <= box.top + 2 && head.bottom > box.top;
                    }"""
                )
                assert stuck, "滚到底时表头没有吸住"
                page.locator('#desk-th th[data-k="code"]').click()
                assert page.locator('#desk-th th[data-k="code"]').get_attribute("aria-sort") == "ascending"
                assert "▲" in page.locator('#desk-th th[data-k="code"]').inner_text()
                page.locator('#desk-th th[data-k="code"]').click()
                assert page.locator('#desk-th th[data-k="code"]').get_attribute("aria-sort") == "descending"
                assert "▼" in page.locator('#desk-th th[data-k="code"]').inner_text()
            finally:
                browser.close()


# ---- 总部地址 / CEO 中英文双显示（峰哥 2026-10-04 20:41、20:43 HKT）----


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def test_bilingual_label_chinese_first_english_kept():
    assert bilingual_label("美国加州库比蒂诺", "Cupertino, California, USA") == "美国加州库比蒂诺（Cupertino, California, USA）"
    # 英文原文已带中文括注，不重复。
    assert bilingual_label("黄仁勋", "Jensen Huang（黄仁勋）") == "黄仁勋（Jensen Huang）"
    assert bilingual_label("联席 CEO：泰德·萨兰多斯、格雷格·彼得斯", "Ted Sarandos、Greg Peters（联席 CEO）") == (
        "联席 CEO：泰德·萨兰多斯、格雷格·彼得斯（Ted Sarandos、Greg Peters）"
    )
    # 英文里的英文括注保留。
    assert bilingual_label("安迪·奥布莱恩", "Andy O'Brien (Andrew M. O'Brien)") == "安迪·奥布莱恩（Andy O'Brien (Andrew M. O'Brien)）"
    # 只有一种语言时原样，都没有就是空串（页面显示「—」）。
    assert bilingual_label("", "Cupertino, California, USA") == "Cupertino, California, USA"
    assert bilingual_label("美国加州库比蒂诺", "") == "美国加州库比蒂诺"
    assert bilingual_label("", "") == ""


def test_real_config_every_stock_has_chinese_hq_and_ceo():
    raw = json.loads(REAL_PICKS.read_text(encoding="utf-8"))
    stocks = raw["stocks"]
    assert len(_rule_based(stocks)) == 29
    for item in stocks:
        sym = item["symbol"]
        # 英文原字段保留不动，新加中文字段。
        # #50 起有在美上市的外国公司（如台积电），总部不一定在美国。
        assert item["headquarters"].strip() and not _has_cjk(item["headquarters"]), sym
        assert _has_cjk(item["headquarters_zh"]), sym
        if item["headquarters"].endswith(", USA"):
            assert item["headquarters_zh"].startswith("美国"), sym
        assert item["ceo"].strip(), sym
        assert _has_cjk(item["ceo_zh"]), sym
    loaded = load_stock_picks(REAL_PICKS)
    by_sym = {row["symbol"]: row for row in loaded["rows"]}
    assert by_sym["AAPL"]["headquarters_label"] == "美国加州库比蒂诺（Cupertino, California, USA）"
    assert by_sym["MSFT"]["headquarters_label"] == "美国华盛顿州雷德蒙德（Redmond, Washington, USA）"
    assert by_sym["JPM"]["headquarters_label"] == "美国纽约州纽约市（New York, New York, USA）"
    assert by_sym["AAPL"]["ceo_label"] == "约翰·特努斯（John Ternus）"
    assert by_sym["NVDA"]["ceo_label"] == "黄仁勋（Jensen Huang）"
    assert by_sym["TSM"]["ceo_label"] == "魏哲家（C.C. Wei）"
    assert by_sym["TSM"]["headquarters_label"] == "中国台湾新竹市（Hsinchu, Taiwan）"
    for row in loaded["rows"]:
        assert row["headquarters_label"].startswith(row["headquarters_zh"] + "（")
        assert row["ceo_label"].startswith(row["ceo_zh"] + "（")


def test_picks_page_shows_hq_and_ceo_in_both_languages(engine):
    engine.cfg = replace(engine.cfg, stock_picks_path=REAL_PICKS)
    engine.start()
    client = TestClient(create_app(engine))
    text = client.get("/picks").text
    picks = text[text.index('id="page-picks"') : text.index('id="page-watch"')]
    # 默认只显示中文。英文格在 list-rows-picks 里，配置打开后才进表，导出跟着可见列走。
    assert 'title="美国加州库比蒂诺" data-k="headquarters_zh"' in picks
    assert ">美国加州库比蒂诺</td>" in picks
    assert "Cupertino, California, USA" not in picks
    assert 'title="约翰·特努斯" data-k="ceo_zh"' in picks
    assert "John Ternus" not in picks
    assert ">黄仁勋</td>" in picks
    assert "Jensen Huang" not in picks
    assert "<p>总部：" not in picks
    assert 'data-label="总部"' in picks and 'data-label="老板"' in picks
    assert 'data-full="总部地址"' in picks and 'data-full="CEO"' in picks
    assert 'data-label="总部（英文）"' not in picks and 'data-label="老板（英文）"' not in picks
    cells = text[text.index('id="list-rows-picks"') : text.index("</script>", text.index('id="list-rows-picks"'))]
    assert "Cupertino, California, USA" in cells and "John Ternus" in cells and "Jensen Huang" in cells


def test_missing_hq_shows_dash_and_no_detail_line(tmp_path):
    from ibkr_engine.web.pages.lists import _picks_table

    path = tmp_path / "picks.json"
    path.write_text(
        json.dumps(
            {
                "stocks": [
                    {"rank": 1, "symbol": "NOHQ", "name": "No HQ Co", "bucket": "科技"},
                    {"rank": 2, "symbol": "ENONLY", "name": "En Only", "bucket": "科技",
                     "headquarters": "Austin, Texas, USA", "ceo": "Jane Doe"},
                ]
            }
        ),
        encoding="utf-8",
    )
    loaded = load_stock_picks(path)
    html = _picks_table(loaded)
    nohq = html[html.index('data-symbol="NOHQ"') : html.index('data-symbol="ENONLY"')]
    assert "总部：" not in nohq
    assert 'data-k="headquarters_zh" data-type="text" data-v="">—</td>' in nohq
    assert "Austin" not in html and "Jane Doe" not in html
    from ibkr_engine.web.pages.lists import _picks_cell_map

    by_sym = {row["symbol"]: row for row in loaded["rows"]}
    en_cells = _picks_cell_map(by_sym["ENONLY"])
    # 没有中文译名时中文列是「—」，英文列留着原文，打开列配置才显示。
    assert 'data-k="headquarters_zh" data-type="text" data-v="">—</td>' in en_cells["headquarters_zh"]
    assert ">Austin, Texas, USA</td>" in en_cells["headquarters"]
    assert ">Jane Doe</td>" in en_cells["ceo_en"]
    assert 'data-v="">—</td>' in _picks_cell_map(by_sym["NOHQ"])["headquarters"]


def test_picks_column_widths_sum_to_100_and_font_unchanged():
    import re

    css = (ENGINE_ROOT / "src" / "ibkr_engine" / "web" / "static" / "app.css").read_text(encoding="utf-8")
    widths = [int(w) for w in re.findall(r'\.page-picks \.picks-table th\[data-col="[^"]+"\] \{ width: (\d+)%; \}', css)]
    assert len(widths) == 16 and sum(widths) == 100
    # 单行 + 省略号的规矩不变，字号不缩。
    assert ".page-picks .picks-row td { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }" in css
    assert "border-collapse: separate; border-spacing: 0; font-size: 14px;" in css
