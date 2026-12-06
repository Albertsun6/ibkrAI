"""给人看的名字统一叫「合天」（#109，峰哥 2026-10-05 定）。后台英文名不动。

旧称「炒股助手」「IBKR 引擎」只允许出现在 README 开头的命名说明里。
「炒股小助」是 AI 助手的名字，不是应用名，不在这条黑名单里。
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]  # restart/engine
RESTART = ROOT.parent  # restart/
NAME = "合天"
# 炒股助手是上一版应用名，放进黑名单防止回流。炒股助手儿是更早的口误写法。
OLD_NAMES = re.compile(r"IBKR ?引擎|IBKR ?(只读)?交易引擎|IPKR ?引擎|炒股助手儿|炒股助手")
ALLOWED_OLD_NAME_NOTE = "旧称「炒股助手」「IBKR 引擎」"


def test_home_uses_new_name_without_login(engine):
    client = TestClient(create_app(engine))
    html = client.get("/").text
    assert f"<title>{NAME} · " in html
    assert f"<strong>{NAME}</strong>" in html
    assert "登录 ·" not in html
    assert not OLD_NAMES.search(html)
    assert client.get("/login").status_code == 404


def test_panel_title_brand_and_buttons(engine):
    engine.start()
    client = TestClient(create_app(engine))
    html = client.get("/").text
    assert re.search(rf"<title>{NAME} · [^<]+</title>", html)
    assert f'data-default-title="{NAME} · ' in html
    assert f"<strong>{NAME}</strong>" in html
    assert "暂停运行" in html
    assert "暂停引擎" not in html and "恢复引擎" not in html
    assert not OLD_NAMES.search(html)


def test_live_js_title_uses_new_name():
    js = (ROOT / "src" / "ibkr_engine" / "web" / "static" / "panel-render.js").read_text(encoding="utf-8")
    assert f'document.title = "{NAME} · "' in js
    assert "暂停运行" in js and "恢复运行" in js
    assert not OLD_NAMES.search(js)


def _human_files():
    yield from (ROOT / "src").rglob("*.py")
    yield from (ROOT / "src").rglob("*.html")
    yield from (ROOT / "src").rglob("*.js")
    yield ROOT / "README.md"
    yield ROOT / "docs-pages.md"
    yield ROOT / "pyproject.toml"
    yield from (ROOT / "scripts").glob("*")
    yield from (ROOT / "deploy").rglob("*.md")
    yield from (RESTART / "docs").glob("*.md")
    yield from (RESTART / "docs").glob("*.html")
    gateway = RESTART / "gateway"
    yield from gateway.rglob("*.md")
    yield from gateway.rglob("*.sh")
    yield from gateway.rglob("*.env")
    yield from gateway.rglob("*.template")
    yield from gateway.rglob("*.py")


def test_no_old_name_left_in_code_and_docs():
    """restart/history/ 是旧版计划存档，不改；其余给人看的地方不再出现旧名字。

    README 命名说明里的「旧称「炒股助手」「IBKR 引擎」」是改名记录，允许这一处。
    """
    hits = []
    for path in _human_files():
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore").replace(ALLOWED_OLD_NAME_NOTE, "")
        for match in OLD_NAMES.finditer(text):
            hits.append(f"{path.relative_to(RESTART)}: {match.group(0)}")
    assert not hits, hits


def test_backend_english_identifiers_unchanged():
    # 改这些会影响部署和自动启动，按 #46 第 6 条不动。
    # 独立部署（~/ibkr-engine）只拷了 restart/engine/，目录名不同，这一条只在仓库里查。
    if (ROOT.parent / ".git").exists() or (ROOT.parent.parent / ".git").exists():
        assert (ROOT.name, ROOT.parent.name) == ("engine", "restart")
    assert 'name = "ibkr-engine"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'LABEL="com.fengge.ibkr-engine"' in (ROOT / "scripts" / "install-launchd.sh").read_text(encoding="utf-8")
    assert (ROOT / "deploy" / "launchd" / "com.fengge.ibkr-engine.plist.template").is_file()
    secrets = (ROOT / "src" / "ibkr_engine" / "secrets.py").read_text(encoding="utf-8")
    assert 'KEYCHAIN_SERVICE_PREFIX = "ibkr-engine"' in secrets
    assert 'ibkr-engine = "ibkr_engine.__main__:main"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_readme_records_naming_rule():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.startswith("# 合天")
    head = readme.split("\n## ", 1)[0]
    for ident in ("restart/engine", "~/ibkr-engine", "com.fengge.ibkr-engine", "ibkr-engine.*"):
        assert ident in head
    assert "给人看的名字统一叫「合天」" in head
    assert "峰哥 2026-10-05 定" in head
    assert ALLOWED_OLD_NAME_NOTE in head
    assert readme.count("炒股助手") == 1
