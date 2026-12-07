"""真实 Chrome 验收设置页；直接运行本文件可输出深浅色桌面和窄屏截图。"""

import argparse
from contextlib import contextmanager
import json
import os
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from ibkr_engine import desktop_app, desktop_state
from ibkr_engine.desktop_state import DesktopState
from ibkr_engine.desktop_tws import account_profile
from ibkr_engine.web.app import TEMPLATES


BASE = "http://127.0.0.1:18791"
VIEWS = {"desktop": (1440, 900), "narrow": (390, 844)}
# 原有设置操作必须在相应条件下可达。这里只核对控件，不触发交易、迁移或云操作。
ACTIONS = {
    "quit", "probe", "connect", "disconnect", "paper-trading", "disable-trading", "select-profile",
    "ai", "remove-ai", "configure-cloud", "send-code", "login", "logout", "recovery-code", "confirm-code",
    "bind-cloud", "backup-options", "backup", "export", "list", "restore", "import", "migrate", "rollback",
}


class MemoryKeys(dict):
    def get(self, name):
        return super().get(name, "")

    def set(self, name, value):
        self[name] = value


@contextmanager
def isolated_app(root: Path, mode=None):
    with patch.dict(os.environ):
        desktop_app.desktop_environment()
        with patch.object(desktop_state, "ENGINE_ROOT", root):
            state = DesktopState(root, keys=MemoryKeys())
        if mode:
            port = 7497 if mode == "paper" else 7496
            account = "DU00000000" if mode == "paper" else "U00000000"
            pid = account_profile(account, mode)[1]
            state.set_probe(port, {"profile_id": pid, "masked_account": "•••00"}, mode=mode, terminal="tws")
            state.connect_probed(pid)
            state.disconnect()
            state.restart = False
        app, engine, _, _ = desktop_app.build_app(state, "isolated-ui-test", port=18791)
        try:
            with TestClient(app, base_url=BASE) as client:
                yield state, client
        finally:
            engine.stop()
            engine.store.conn.close()


@contextmanager
def page_for(browser, state, client, viewport, theme, baseline=None, status_changes=None):
    width, height = viewport
    context = browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme,
                                  locale="zh-CN", service_workers="block")
    page = context.new_page()
    page.set_default_timeout(5000)
    writes, errors = [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))

    def handle(route):
        request = route.request
        url = urlsplit(request.url)
        path = url.path
        if url.netloc != "127.0.0.1:18791":
            route.abort()
            return
        if request.method not in {"GET", "HEAD"} and path != "/desktop/enter":
            writes.append(path)
            route.fulfill(status=403, json={"detail": "测试禁止写操作"})
            return
        if path in {"/desktop/open", "/desktop/enter", "/desktop/settings", "/desktop/status", "/"} or path.startswith("/static/"):
            headers = {k: v for k, v in request.headers.items() if k not in {"content-length", "accept-encoding"}}
            res = client.request(request.method, path, headers=headers, content=request.post_data_buffer)
            output = {k: v for k, v in res.headers.items() if k in {"content-type", "set-cookie", "cache-control"}}
            body = res.content
            if baseline and path == "/desktop/settings" and res.is_success:
                body = TEMPLATES.env.from_string(baseline).render(desktop_view="baseline").encode()
            if status_changes and path == "/desktop/status" and res.is_success:
                # 只模拟服务器推来的连接状态，实际渲染与轮询仍由页面执行。
                body = json.dumps({**res.json(), **status_changes}).encode()
            route.fulfill(status=res.status_code, headers=output, body=body)
        elif path.endswith("/stream") or request.resource_type == "eventsource":
            route.fulfill(status=204)
        else:
            route.fulfill(json={})

    page.route("**/*", handle)
    try:
        page.goto(BASE + "/desktop/open#" + desktop_app.issue_ticket(state.root))
        page.wait_for_url(BASE + "/desktop/settings")
        page.wait_for_function("document.querySelector('#data-dir')?.textContent.trim().length > 0")
        yield page, writes, errors
    finally:
        context.close()


def no_overflow(page):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def check_states(page, mode, writes):
    badge = page.locator("#mode-badge").inner_text()
    if mode is None:
        assert badge == "未绑定账户"
        assert "模拟盘" not in page.locator("header").first.inner_text()
    else:
        assert ("模拟盘账本" if mode == "paper" else "实盘账本") in badge and "•••00" in badge
        assert ("实盘账本" if mode == "paper" else "模拟盘账本") not in badge
    current_status = page.locator("#tws-status").inner_text()
    assert ACTIONS <= set(page.locator("button[data-do]").evaluate_all("els=>els.map(el=>el.dataset.do)"))
    for target, terminal, port in [("live", "ibgateway", 4001), ("paper", "ibgateway", 4002),
                                   ("paper", "tws", 7497), ("live", "tws", 7496)]:
        page.locator("#mode").select_option(target)
        page.locator("#terminal").select_option(terminal)
        assert page.locator("#port").input_value() == str(port)
        assert page.locator("#mode-badge").inner_text() == badge
        assert page.locator("#tws-status").inner_text() == current_status
    assert not writes


def check_status_polling(page, changes, writes):
    # 在模拟盘账本上起草实盘 Gateway 配置。后台切换状态时不能清掉用户的输入。
    page.locator("#mode").select_option("live")
    page.locator("#terminal").select_option("ibgateway")
    page.locator("#port").fill("19008")
    original_badge = page.locator("#mode-badge").inner_text()
    for connected, reconciled, trading, connection_text, permission_text in (
        (True, False, False, "对账中", "只读"),
        (True, True, False, "已对账", "只读"),
        (True, True, True, "已对账", "本次交易已启用"),
        (False, False, False, "本地离线", "交易关闭"),
    ):
        changes.update(online=connected, connected=connected, reconciled=reconciled, trading=trading)
        page.wait_for_function(
            "([c,p])=>document.querySelector('#tws-status').textContent.includes(c) && "
            "document.querySelector('#trade-status').textContent === p", arg=[connection_text, permission_text])
        assert page.locator("#enable-trade").is_visible() == (reconciled and not trading)
        assert page.locator("#disable-trade").is_visible() == trading
        assert page.locator("#mode-badge").inner_text() == original_badge
        assert [page.locator("#" + key).input_value() for key in ("mode", "terminal", "port")] == [
            "live", "ibgateway", "19008",
        ]
    assert not writes


def check_navigation_and_theme(page, initial):
    def active_section(anchor):
        assert urlsplit(page.url).fragment == anchor
        page.wait_for_function(
            "id=>document.querySelector('a[href=\"#'+id+'\"]').getAttribute('aria-current') === 'location'",
            arg=anchor)

    for anchor in ("broker", "assistant", "backup"):
        link = page.locator('a[href="#' + anchor + '"]').first
        link.focus()
        page.keyboard.press("Enter")
        active_section(anchor)
        assert page.locator("#" + anchor).is_visible()
    page.go_back()
    active_section("assistant")
    page.go_forward()
    active_section("backup")
    theme = page.locator("#theme-toggle")
    assert page.locator("html").get_attribute("data-theme") == initial
    theme.focus()
    page.keyboard.press("Space")
    changed = "dark" if initial == "light" else "light"
    assert page.locator("html").get_attribute("data-theme") == changed
    assert page.evaluate("localStorage.getItem('ibkr-theme')") == changed
    page.get_by_role("link", name="打开本地面板").click()
    page.wait_for_url(BASE + "/")
    page.wait_for_selector("#theme-toggle", state="attached")
    assert page.locator("html").get_attribute("data-theme") == changed
    page.locator("#theme-toggle").focus()
    page.keyboard.press("Enter")
    page.locator('button[data-nav="reports"]').click()
    page.locator('#fly-reports a[href="/desktop/settings"]').click()
    page.wait_for_url(BASE + "/desktop/settings")
    assert page.locator("html").get_attribute("data-theme") == initial


def chrome(pw):
    return pw.chromium.launch(channel="chrome", headless=True, args=["--disable-background-networking"])


def test_settings_control_and_navigation_contract():
    """无浏览器的测试环境仍核对实际渲染模板的功能入口。"""
    class Elements(HTMLParser):
        def handle_starttag(self, tag, attrs):
            nodes.append((tag, dict(attrs)))

    nodes = []
    rendered = TEMPLATES.get_template("desktop_settings.html").render(desktop_view="visual-regression")
    Elements().feed(rendered)
    ids = [attrs.get("id") for _, attrs in nodes if attrs.get("id")]
    assert len(ids) == len(set(ids))
    assert {"mode-badge", "tws-status", "mode", "terminal", "port", "theme-toggle"} <= set(ids)
    assert ACTIONS <= {attrs.get("data-do") for tag, attrs in nodes if tag == "button"}
    links = {attrs.get("href") for tag, attrs in nodes if tag == "a"}
    for anchor in ("broker", "assistant", "backup"):
        assert anchor in ids and "#" + anchor in links


def test_desktop_settings_accounts_navigation_and_theme(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as pw:
        try:
            browser = chrome(pw)
        except playwright.Error as exc:
            pytest.skip(f"当前测试环境缺少可用 Chrome：{exc}")
        try:
            for index, mode in enumerate((None, "paper", "live")):
                theme = "dark" if mode == "paper" else "light"
                size = VIEWS["narrow" if mode == "live" else "desktop"]
                with isolated_app(tmp_path / str(index), mode) as (state, client):
                    changes = {}
                    with page_for(browser, state, client, size, theme, status_changes=changes) as (page, writes, errors):
                        check_states(page, mode, writes)
                        if mode == "paper":
                            check_status_polling(page, changes, writes)
                        no_overflow(page)
                        if mode and os.environ.get("HETIAN_SETTINGS_ARTIFACTS"):
                            path = Path(os.environ["HETIAN_SETTINGS_ARTIFACTS"])
                            path.mkdir(parents=True, exist_ok=True)
                            page.screenshot(path=path / f"bound-{mode}.png", animations="disabled")
                        check_navigation_and_theme(page, theme)
                        assert not errors
        finally:
            browser.close()


def capture(output: Path, baseline: str | None = None):
    from playwright.sync_api import sync_playwright

    output.mkdir(parents=True, exist_ok=True)
    report = []
    with TemporaryDirectory(prefix="hetian-ui-") as tmp, isolated_app(Path(tmp)) as (state, client):
        with sync_playwright() as pw:
            browser = chrome(pw)
            try:
                for size, viewport in VIEWS.items():
                    for theme in ("light", "dark"):
                        with page_for(browser, state, client, viewport, theme, baseline) as (page, writes, errors):
                            no_overflow(page)
                            page.screenshot(path=output / f"settings-{size}-{theme}.png", animations="disabled")
                            page.screenshot(path=output / f"settings-{size}-{theme}-full.png", full_page=True, animations="disabled")
                            report.append({"size": size, "theme": theme, "badge": page.locator("#mode-badge").inner_text(),
                                           "screen": viewport, "errors": list(errors), "write_requests": list(writes)})
                            page.goto(BASE + "/")
                            page.wait_for_selector("#theme-toggle", state="attached")
                            page.screenshot(path=output / f"panel-{size}-{theme}.png", animations="disabled")
            finally:
                browser.close()
    (output / "checks.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="用隔离空资料保存设置页和主面板的截图")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline-template", type=Path)
    args = parser.parse_args()
    capture(args.output, args.baseline_template.read_text() if args.baseline_template else None)
