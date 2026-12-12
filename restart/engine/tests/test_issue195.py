"""选股页文字和长条回到 8790 演示。列表仍是 14px。不改 app.css。"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
JS = (WEB / "static" / "desk.js").read_text(encoding="utf-8")
APP = (WEB / "static" / "app.css").read_text(encoding="utf-8")
TOKENS = (WEB / "static" / "desk-tokens.css").read_text(encoding="utf-8")


def _block(selector):
    needle = selector + " {"
    assert needle in CSS, selector
    return CSS.split(needle, 1)[1].split("}", 1)[0]


def test_list_stays_14px_and_app_css_is_untouched():
    cells = _block("#desk-tbl th,\n#desk-tbl td")
    assert "font-size: var(--fs-base)" in cells
    assert "letter-spacing: 0" in cells
    assert "line-height: var(--row-h)" in cells
    assert "vertical-align: middle" in cells
    head = _block("#desk-tbl thead th")
    assert "font-size: var(--fs-base)" in head
    assert "font-size: 11px" not in CSS
    assert CSS.count("font-size: 10px") == 1
    assert "--c-up: #00ADA2" in TOKENS
    assert "--c-down: #FF3874" in TOKENS
    assert "--topbar-h: 28px;" in TOKENS
    assert "--topbar-h: 48px" not in CSS
    assert ".panel-body .mode-banner { font-size: 11px; padding: 1px 6px; letter-spacing: 0.04em; }" in APP
    assert ".mode-banner {" not in CSS


def test_group_pills_beat_panel_body_rule():
    pill = _block("#desk-tabs .pill")
    assert "font-size: var(--fs-base)" in pill
    assert "font-weight: var(--fw-regular)" in pill
    assert "line-height: calc(var(--pill-h) - 2px)" in pill
    assert "letter-spacing: 0" in pill
    assert "padding: 0 10px" in pill
    assert "color: var(--c-text)" in pill
    on = _block("#desk-tabs .pill.on")
    assert "color: var(--c-brand)" in on


def test_search_inputs_reset_app_css_box():
    box = _block("#desk-q,\n#books-q,\n#cmdq,\n#ai-q")
    assert "padding: 0" in box
    assert "background: transparent" in box
    assert "border: 0" in box
    assert "letter-spacing: 0" in box
    assert "font-size: var(--fs-search)" in box
    cmd = _block("#cmdq")
    assert "font-size: var(--fs-base)" in cmd
    ai_q = _block(".ai-composer #ai-q")
    assert "border: 0" in ai_q
    assert "background: transparent" in ai_q
    assert re.search(r"}\s*#ai-q\s*\{", CSS) is None, "desk.css 不得保留覆盖 .ai-composer #ai-q 的独立边框规则"
    filt = _block(".desk-app .desk-filter input")
    assert "width: 72px" in filt
    assert "height: 24px" in filt
    assert "font-size: var(--fs-base)" in filt
    assert "letter-spacing: 0" in filt
    rng = _block(".desk-app .scr .rng input")
    assert "width: 110px" in rng
    assert "height: 32px" in rng
    assert "padding: 0 10px" in rng
    assert "font-size: var(--fs-base)" in rng


def test_change_is_stacked_and_bbo_tags_are_marked():
    ch = _block(".desk-app .dp .ch")
    assert "flex-direction: column" in ch
    assert "font-size: var(--fs-base)" in ch
    assert "font-weight: var(--fw-semibold)" in ch
    assert "line-height: 17px" in ch
    assert "gap: 0" in ch
    assert "letter-spacing: 0" in ch
    px = _block(".desk-app .dp .px")
    assert "font-size: var(--fs-price)" in px
    assert "font-weight: var(--fw-bold)" in px
    assert "line-height: 36px" in px
    assert "letter-spacing: -0.5px" in px
    assert 'class="ch-amt"' in JS
    assert 'class="ch-pct"' in JS
    lb = (WEB / "static" / "desk-longbridge.js").read_text(encoding="utf-8")
    assert 'class="tg tg-bid"' in lb
    assert 'class="tg tg-ask"' in lb
    assert "fmtNum(quote.bid, 2)" in lb
    assert "fmtNum(quote.ask, 2)" in lb
    assert "<span>\" + esc(fmtChg" not in JS


def test_bbo_and_ratio_bars_match_demo():
    bbo = _block(".desk-app .lb-bbo")
    assert "height: 26px" in bbo
    assert "padding: 0 14px" in bbo
    assert "gap: 8px" in bbo
    assert "rgba(0, 173, 162, .06) 50%" in bbo
    assert "rgba(255, 56, 116, .05) 50%" in bbo
    assert "grid-template-columns: auto auto auto 1fr auto auto auto" in CSS
    tag = _block(".desk-app .bbo .tg,\n.desk-app .lb-bbo .tg")
    assert "font-size: 10px" in tag
    assert "line-height: 14px" in tag
    assert "letter-spacing: 0" in tag
    assert "padding: 0 3px" in tag
    assert "color: #fff" in tag
    assert "background: var(--c-up)" in _block(".desk-app .bbo .tg-bid,\n.desk-app .lb-bbo .tg-bid")
    assert "background: var(--c-down)" in _block(".desk-app .bbo .tg-ask,\n.desk-app .lb-bbo .tg-ask")
    bs = _block(".desk-app .bs")
    assert "height: 28px" in bs
    assert "font-weight: var(--fw-semibold)" in bs
    assert "font-size: var(--fs-base)" in bs
    assert "padding: 0 14px" in bs
    assert "letter-spacing: 0" in bs
    assert "height: 3px" in _block(".desk-app .bs::after")


def test_tab_and_period_bars_match_demo():
    tabs = _block(".desk-app .dtabs")
    assert "height: 34px" in tabs
    dtab = _block(".desk-app .dtab")
    assert "height: 33px" in dtab
    assert "padding: 0 14px" in dtab
    assert "font-size: var(--fs-base)" in dtab
    assert "line-height: 33px" in dtab
    assert "letter-spacing: 0" in dtab
    on = _block(".desk-app .dtab.on")
    assert "background: var(--c-head)" in on
    assert "inset 0 -2px 0 var(--c-brand)" in on
    stabs = _block(".desk-app .stabs")
    assert "height: 32px" in stabs
    assert "gap: 22px" in stabs
    st = _block(".desk-app .st")
    assert "font-size: var(--fs-base)" in st
    assert "line-height: 32px" in st
    assert "font-weight: var(--fw-medium)" in _block(".desk-app .st.on")
    pbar = _block(".desk-app .pbar")
    assert "height: 32px" in pbar
    assert "gap: 2px" in pbar
    assert "padding: 0 8px" in pbar
    pd = _block(".desk-app .pd")
    assert "height: 32px" in pd
    assert "padding: 0 12px" in pd
    assert "font-size: var(--fs-base)" in pd
    assert "font-weight: var(--fw-medium)" in _block(".desk-app .pd.on")
    btabs = _block(".desk-app .btabs")
    assert "height: 32px" in btabs
    assert "gap: 4px" in btabs
    assert "padding: 0 8px" in btabs
    assert "height: 32px" in _block(".desk-app .bt")
    shead = _block(".desk-app .shead")
    assert "height: calc(var(--search-h) + 4px)" in shead
    assert "gap: 8px" in shead
    assert "padding: 0 10px" in shead


def test_screener_title_buttons_and_result_table():
    assert "gap: 10px" in _block(".desk-app .scr .scr-h")
    title = _block(".desk-app .scr .scr-h h1")
    assert "font-size: var(--fs-xl)" in title
    assert "font-weight: var(--fw-semibold)" in title
    assert "line-height: 28px" in title
    assert "letter-spacing: 0" in title
    btn = _block(".desk-app .scr .btn")
    assert "height: 40px" in btn
    assert "padding: 8px 16px" in btn
    assert "font-size: var(--fs-base)" in btn
    assert "font-weight: var(--fw-medium)" in btn
    seg = _block(".desk-app .scr .seg button")
    assert "height: 28px" in seg
    assert "padding: 0 12px" in seg
    assert "font-size: var(--fs-base)" in seg
    assert "gap: 8px" in _block(".desk-app .scr .seg")
    th = _block(".desk-app .scr .rt th")
    assert "height: 37px" in th
    assert "padding: 10px 12px" in th
    assert "font-size: var(--fs-sm)" in th
    assert "font-weight: var(--fw-medium)" in th
    td = _block(".desk-app .scr .rt td")
    assert "padding: 12px" in td
    assert "font-size: var(--fs-base)" in td
    assert "letter-spacing: 0" in td


def test_title_status_news_and_topbar_gap():
    assert "gap: 4px" in _block(".topbar")
    assert "height: var(--topbar-h)" in _block(".topbar")
    title = _block("#vList .title")
    assert "font-size: var(--fs-base)" in title
    assert "font-weight: var(--fw-medium)" in title
    assert "letter-spacing: 0" in title
    bar = _block(".desk-app .statusbar")
    assert "height: var(--status-h)" in bar
    assert "font-size: var(--fs-sm)" in bar
    assert "line-height: var(--status-h)" in bar
    assert "gap: 14px" in bar
    assert "letter-spacing: 0" in bar
    nt = _block(".desk-app .ni .nt")
    assert "font-size: var(--fs-base)" in nt
    assert "line-height: 20px" in nt
    assert "letter-spacing: 0" in nt
    qg = _block(".qg-lb")
    assert "minmax(0, auto) minmax(0, 1fr) minmax(0, auto) minmax(0, 1fr)" in qg
    assert "column-gap: 6px" in qg
    assert "repeat(4, max-content minmax(2.5em, 1fr))" not in CSS
    typed = _block(".desk-app .qg-lb")
    assert "font-size: var(--fs-detail)" in typed
    assert "letter-spacing: 0" in typed
    assert "grid-template-columns" not in typed
