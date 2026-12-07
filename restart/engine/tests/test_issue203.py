"""#203：左图标栏收起按钮。点一次收一次，刷新还在，热区够大，提示跟状态走。

右侧详情栏的「隐藏 / 显示」仍走原来的 data-side，不跟左栏绑在一起。
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
JS = (WEB / "static" / "desk.js").read_text(encoding="utf-8") + "\n" + (WEB / "static" / "desk-nav.js").read_text(encoding="utf-8")
CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
TOKENS = (WEB / "static" / "desk-tokens.css").read_text(encoding="utf-8")
FILL = (WEB / "templates" / "fill_notices.html").read_text(encoding="utf-8")

FACT = r"""
() => {
  const btn = document.getElementById("btn-side");
  const nav = document.querySelector(".sidenav");
  const detail = document.getElementById("detail");
  const r = btn.getBoundingClientRect();
  function covers(x, y) {
    const el = document.elementFromPoint(x, y);
    return !!(el && el.closest && el.closest("#btn-side"));
  }
  function box(el) {
    if (!el) return null;
    const b = el.getBoundingClientRect();
    return { x: b.x, y: b.y, w: b.width, h: b.height };
  }
  function overlap(a, b) {
    if (!a || !b || a.w <= 0 || b.w <= 0) return false;
    return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
  }
  const self = { x: r.x, y: r.y, w: r.width, h: r.height };
  const ai = box(document.getElementById("btn-ai"));
  const logout = box(document.getElementById("logout-btn"));
  const td = document.querySelector("#desk-tbl td, #desk-tbl th");
  const sel = document.querySelector("#desk-tb tr.sel");
  const cs = getComputedStyle(btn);
  const top = getComputedStyle(document.querySelector(".topbar"));
  return {
    theme: document.documentElement.getAttribute("data-theme"),
    label: btn.getAttribute("aria-label"),
    tip: btn.getAttribute("data-tip"),
    expanded: btn.getAttribute("aria-expanded"),
    bar: (btn.querySelector(".nav-bar") || {}).getAttribute ? btn.querySelector(".nav-bar").getAttribute("d") : "",
    box: self,
    color: cs.color,
    bg: cs.backgroundColor,
    topBg: top.backgroundColor,
    navW: Math.round(nav.getBoundingClientRect().width),
    navItems: Array.from(document.querySelectorAll(".sidenav .nv"), btn => btn.dataset.nav),
    detailOn: detail.classList.contains("on"),
    selected: sel ? sel.getAttribute("data-symbol") : "",
    stored: localStorage.getItem("desk.navCollapsed"),
    font: td ? getComputedStyle(td).fontSize : "",
    hits: [
      covers(r.left + r.width / 2, r.top + r.height / 2),
      covers(r.left + 1, r.top + 1),
      covers(r.right - 1, r.top + 1),
      covers(r.left + 1, r.bottom - 1),
      covers(r.right - 1, r.bottom - 1),
    ],
    overlapAi: overlap(self, ai),
    overlapLogout: overlap(self, logout),
    ai: (document.getElementById("btn-ai") || {}).textContent || "",
    logout: (document.getElementById("logout-btn") || {}).textContent || "",
  };
}
"""


def test_left_rail_source_stays_on_its_own_control():
    button = HTML.split('id="btn-side"', 1)[0].split("<button", 1)[-1] + HTML.split('id="btn-side"', 1)[1].split("</button>", 1)[0]
    assert 'id="sidenav"' in HTML
    assert "data-tip" in button and "aria-expanded" in button and "aria-controls" in button
    assert "nav-bar" in button
    listener = JS.split('var side = $("btn-side");', 1)[1].split('document.addEventListener("mouseover"', 1)[0]
    assert "toggleNav" in listener
    assert "toggleSide" not in listener
    assert 'saveJSON("desk.navCollapsed", navCollapsed)' in JS
    assert 'loadJSON("desk.navCollapsed", false)' in JS
    assert 'if (event.target.closest("[data-side]")) { ctx.toggleSide(); return; }' in JS
    assert "html.nav-collapsed .sidenav { display: none; }" in CSS
    assert "#btn-side { width: 44px; height: var(--topbar-h); color: var(--c-text); }" in CSS
    assert "--fs-base: 14px" in TOKENS
    assert 'return value == null || value === "" ? "--"' in JS
    assert "退出" in FILL
    assert 'id="btn-ai"' in HTML
    assert 'id="logout-btn"' in FILL
    assert "function cmdSeedChar" in JS
    assert 'window.addEventListener("pagehide"' in JS
    assert "clearDeskCaches" in JS
    assert "PageLifecycle.releaseAll" in HTML
    node = shutil.which("node")
    if node:
        subprocess.run([node, "--check", str(WEB / "static" / "desk.js")], check=True)


def _assert_hit(fact: dict, *, collapsed: bool) -> None:
    assert fact["box"]["w"] >= 40, fact["box"]
    assert fact["box"]["h"] >= 28, fact["box"]
    assert fact["hits"] == [True, True, True, True, True], fact
    assert fact["color"] != fact["topBg"]
    assert fact["overlapAi"] is False
    assert fact["overlapLogout"] is False
    assert fact["detailOn"] is False
    assert fact["selected"] == ""
    # 统一订单工作台接管了原先独立的成交、草稿和下单入口。
    assert fact["navItems"] == ["positions", "list", "overview", "ai", "orders", "news", "reports"]
    assert fact["font"] == "14px"
    assert fact["ai"].strip() == "AI"
    assert fact["logout"].strip() == "退出"
    if collapsed:
        assert fact["navW"] == 0
        assert fact["label"] == "展开"
        assert fact["tip"] == "展开"
        assert fact["expanded"] == "false"
        assert fact["bar"] == "M12.5 4v12"
        assert fact["stored"] == "true"
        assert fact["bg"] != "rgba(0, 0, 0, 0)"
    else:
        assert fact["navW"] == 60
        assert fact["label"] == "收起"
        assert fact["tip"] == "收起"
        assert fact["expanded"] == "true"
        assert fact["bar"] == "M7.5 4v12"


def test_left_rail_toggle_is_one_click_and_persists(engine):
    if not shutil.which("node"):
        pytest.skip("没有 node")
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    from ibkr_engine.web.app import create_app
    from test_panel_push import live_server

    engine.start()
    app = create_app(engine)
    with live_server(app) as base:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch(
                    channel="chrome",
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                )
            except Exception as exc:  # noqa: BLE001
                pytest.skip(f"没有可用的 Chrome：{exc}")
            try:
                for width in (1280, 1440, 1920):
                    for theme in ("dark", "light"):
                        context = browser.new_context(viewport={"width": width, "height": 800})
                        context.add_init_script(
                            f"localStorage.setItem('ibkr-theme', '{theme}');"
                        )
                        page = context.new_page()
                        page.goto(base + "/#picks")
                        page.locator('#desk-tabs button[data-g="关注"].on').wait_for()
                        opened = page.evaluate(FACT)
                        assert opened["theme"] == theme, opened
                        _assert_hit(opened, collapsed=False)
                        page.locator("#btn-side").click()
                        shut = page.evaluate(FACT)
                        _assert_hit(shut, collapsed=True)
                        page.locator("#btn-side").click()
                        back = page.evaluate(FACT)
                        _assert_hit(back, collapsed=False)
                        assert back["stored"] == "false"
                        context.close()

                context = browser.new_context(viewport={"width": 1440, "height": 800})
                context.add_init_script("localStorage.setItem('ibkr-theme', 'dark');")
                page = context.new_page()
                page.goto(base + "/#picks")
                page.locator('#desk-tabs button[data-g="关注"].on').wait_for()
                page.locator("#btn-side").click()
                page.reload()
                page.wait_for_selector("#btn-side")
                kept = page.evaluate(FACT)
                _assert_hit(kept, collapsed=True)
                page.locator("#btn-side").click()
                page.reload()
                page.locator('#desk-tabs button[data-g="关注"].on').wait_for()
                restored = page.evaluate(FACT)
                _assert_hit(restored, collapsed=False)
                page.locator(".sidenav button[data-nav='positions']").click()
                page.wait_for_function("() => location.hash.indexOf('positions') >= 0")
                assert page.evaluate("() => Math.round(document.querySelector('.sidenav').getBoundingClientRect().width)") == 60
                page.goto(base + "/#picks")
                page.locator('#desk-tabs button[data-g="全部"]').click()
                page.locator('#desk-tb tr[data-symbol] td[data-k="name"]').first.click()
                page.wait_for_selector("#desk-tb tr.sel")
                page.wait_for_selector("#detail.on")
                held = page.evaluate(
                    """() => document.querySelector('#desk-tb tr.sel').getAttribute('data-symbol')"""
                )
                page.locator("[data-side]").first.click()
                side = page.evaluate(
                    """() => ({
                      navW: Math.round(document.querySelector('.sidenav').getBoundingClientRect().width),
                      detailOn: document.getElementById('detail').classList.contains('on'),
                      selected: (document.querySelector('#desk-tb tr.sel') || {}).getAttribute
                        ? document.querySelector('#desk-tb tr.sel').getAttribute('data-symbol') : ''
                    })"""
                )
                assert side["navW"] == 60
                assert side["detailOn"] is False
                assert side["selected"] == held
                page.keyboard.press("Escape")
                page.keyboard.press("KeyN")
                page.wait_for_function("() => document.getElementById('cmd').hidden === false")
                assert page.evaluate("() => Math.round(document.querySelector('.sidenav').getBoundingClientRect().width)") == 60
                context.close()
            finally:
                browser.close()
