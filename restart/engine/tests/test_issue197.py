"""#197：顶栏去掉「实盘 / 只写草稿」胶囊；退出不再盖住旁边的字。"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
DESK_JS = (WEB / "static" / "desk.js").read_text(encoding="utf-8")
DESK_CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
FILL = (WEB / "templates" / "fill_notices.html").read_text(encoding="utf-8")


def _block(css: str, selector: str) -> str:
    needle = selector + " {"
    assert needle in css, selector
    return css.split(needle, 1)[1].split("}", 1)[0]


def _topbar() -> str:
    return HTML.split('<div class="topbar">', 1)[1].split("<header", 1)[0]


def test_topbar_drops_live_and_draft_pills():
    topbar = _topbar()
    assert 'id="desk-mode"' not in topbar
    assert "draft-badge" not in topbar
    assert "mode-banner" not in topbar
    assert "只写草稿" not in topbar
    assert "实盘" not in topbar
    assert "已去掉" not in topbar
    assert "不再显示" not in topbar
    assert ".draft-badge" not in DESK_CSS
    assert "desk-mode" not in DESK_JS
    assert "draft-badge" not in DESK_JS
    status = HTML.split('id="page-status"', 1)[1].split('id="page-help"', 1)[0]
    assert 'id="mode-badge"' in status
    assert "mode-banner" in status


def test_logout_row_has_no_overlap_styles():
    header = HTML.split("<header", 1)[1].split("</header>", 1)[0]
    assert '{% include "fill_notices.html" %}' in header
    assert 'id="logout-btn"' in FILL
    assert "退出" in FILL
    top = _block(DESK_CSS, ".topbar")
    assert "88px" not in top
    assert "position: absolute" not in top
    assert "white-space: nowrap" in top
    assert "gap: 4px" in top
    head = _block(DESK_CSS, ".desk-body header.top")
    assert "position: absolute" not in head
    assert "position: relative" in head
    assert "grid-column: 2" in head
    assert "white-space: nowrap" in head
    assert "right: 0" not in head
    tools = _block(DESK_CSS, ".desk-body .top-tools")
    assert "display: flex" in tools
    assert "gap: 6px" in tools
    assert "flex: 0 0 auto" in tools
    assert "white-space: nowrap" in tools
    assert "position: absolute" not in tools
    logout = _block(DESK_CSS, ".desk-body .top-tools .logout-btn")
    assert "position: static" in logout
    assert "flex: 0 0 auto" in logout
    assert "white-space: nowrap" in logout
    assert "font-size: var(--fs-base)" in logout
    assert "font-size: 13px" not in logout
    assert "font-size: 12px" not in logout
    assert "font-size: 11px" not in logout
    main = _block(DESK_CSS, ".desk-body .desk-main")
    assert "grid-template-columns: minmax(0, 1fr) auto" in main
    assert "column-gap: 0" in main
