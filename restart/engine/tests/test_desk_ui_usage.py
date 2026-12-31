"""新页面必须用 window.DeskUI，老页面的手写控件只减不增。"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location("check_desk_ui_usage", REPO / "scripts" / "check_desk_ui_usage.py")
mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = mod
_spec.loader.exec_module(mod)

NEW_JS = f"{mod.WEB}/static/brand-new-page.js"
NEW_HTML = f"{mod.WEB}/templates/brand_new.html"
OLD_JS = f"{mod.WEB}/static/desk-books.js"
DASH = f"{mod.WEB}/templates/dashboard.html"


def _read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def _problems(extra: dict[str, str] | None = None) -> list[str]:
    return mod.check(mod.scan(REPO, extra), mod.load(REPO))


def test_pages_do_not_add_handwritten_controls():
    assert _problems() == []


@pytest.mark.parametrize(
    "rel, text, expected",
    [
        (NEW_JS, "el.innerHTML = '<button type=\"button\">保存</button>';", "手写控件新文件里有 1 处"),
        (NEW_JS, "var b = document.createElement('input');", "手写控件新文件里有 1 处"),
        (NEW_HTML, "<table><tr><td>1</td></tr></table>", "手写控件新文件里有 1 处"),
        (NEW_HTML, "<p>这一页用来看预测准不准。</p>", "<p> 段落新文件里有 1 处"),
        (NEW_JS, 'UI.input({ id: "x", placeholder: "例如 AAPL 或 TSLA" })', "输入框提示新文件里有 1 处"),
    ],
)
def test_new_page_is_caught(rel, text, expected):
    assert any(rel in p and expected in p for p in _problems({rel: text}))


def test_old_page_may_only_shrink():
    old = _read(OLD_JS)
    assert any(OLD_JS in p for p in _problems({OLD_JS: old + "\nvar x = '<button>新按钮</button>';\n"}))
    assert _problems({OLD_JS: old.replace("<button", "<span", 1)}) == []


def test_desk_ui_page_nav_and_help_are_allowed():
    dash = _read(DASH)
    nav = '<button type="button" class="nv" data-nav="new-page" title="新页">新页</button>'
    # 说明页里套着多个小节，加在最后一个小节里也要放行；说明页外面加则要拦
    removed = len(dash) - len(mod.without_help(dash))
    start = mod.HELP.search(dash).start()
    last = dash.rindex("</section>", start, start + removed - len("</section>"))
    more = dash[:last] + "<p>多一段说明</p>" + dash[last:] + nav
    outside = dash[:start] + "<p>多一段说明</p>" + dash[start:]
    assert any(DASH in p for p in _problems({DASH: outside}))
    ok_page = 'root.innerHTML = UI.topPanel([UI.button({ label: "保存" })]) + UI.input({ placeholder: "代码" });'
    assert _problems({NEW_JS: ok_page, DASH: more}) == []


def test_split_keeps_total_but_growth_is_refused():
    base = mod.load(REPO)
    moved = {**base, NEW_JS: base[OLD_JS]}
    moved.pop(OLD_JS)
    assert mod.grown(moved, base) == []
    assert mod.grown({**base, NEW_JS: {"controls": 1, "hints": 0, "paragraphs": 0}}, base)
