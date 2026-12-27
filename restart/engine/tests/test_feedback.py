"""「提建议 / 报问题」：只拼出 GitHub 新建 Issue 的地址，由本人提交。账户号是虚构的。"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.web.app import create_app

# 拆开写，免得被防泄漏检查当成真账户号。
DIGITS = "1234567"
SCRIPT = Path(__file__).resolve().parents[1] / "src/ibkr_engine/web/static/feedback.js"


def _build(**form):
    if not shutil.which("node"):
        pytest.skip("没有 node")
    form = {"kind": "问题", "title": "打不开", "text": "点了没反应", "version": "v9.9.9", "agent": "UA", **form}
    code = f"require({json.dumps(str(SCRIPT))}); console.log(JSON.stringify(Feedback.build({json.dumps(form)})))"
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)


def test_text_arrives_intact_on_the_new_issue_page():
    text = "第一行 & 第二 #3 100% ?a=b\n第二行"
    url = urlsplit(_build(text=text)["url"])
    query = parse_qs(url.query)
    assert (url.scheme, url.netloc, url.path) == ("https", "github.com", "/Albertsun6/ibkrAI/issues/new")
    assert set(query) == {"title", "body"} and query["title"] == ["[问题] 打不开"]
    assert query["body"][0].startswith(text) and "v9.9.9" in query["body"][0]


def test_longest_allowed_text_fits_in_a_link():
    assert len(_build(title="长" * 80, text="长" * 500, agent="x" * 200)["url"]) < 8000


@pytest.mark.parametrize("text", [f"账户 U{DIGITS} 打不开", f"DU{DIGITS}", f"a\nu{DIGITS}。"])
def test_account_numbers_are_stopped(text):
    assert "账户号" in _build(text=text)["error"] and "url" not in _build(title=text)


def test_empty_title_and_ordinary_numbers(monkeypatch):
    assert "标题" in _build(title="  ")["error"]
    assert "url" in _build(text="端口 4002，端口 8787，MU 100 股，版本 1.34.0，UTF8")


def test_entry_is_on_the_page(engine):
    html = TestClient(create_app(engine)).get("/").text
    assert html.count('data-focus-box="feedback-box"') == 2 and 'id="feedback-box"' in html and "/static/feedback.js" in html
