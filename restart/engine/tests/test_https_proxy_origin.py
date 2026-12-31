"""用 https 远程网址（tailscale serve）打开面板时，按钮要能点；别的网站照样拦。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from ibkr_engine.order_preview import csrf_headers_error, panel_csrf_token
from ibkr_engine.web.app import create_app

HOST = "demo-mac.example-net.ts.net"


def _status(headers: dict[str, str], *, host: str = HOST, token: str = "t") -> int:
    raw = {"host": host, "content-type": "application/json", "x-csrf-token": token, **headers}
    scope = {
        "type": "http", "method": "POST", "scheme": "http", "path": "/", "query_string": b"", "server": ("127.0.0.1", 8787),
        "headers": [(k.encode(), v.encode()) for k, v in raw.items()],
    }  # fmt: skip
    err = csrf_headers_error(Request(scope), expected_token="t")
    return err.status_code if err else 200


@pytest.mark.parametrize("key", ["origin", "referer"])
def test_own_https_address_through_proxy_is_accepted(key: str) -> None:
    assert _status({key: f"https://{HOST}", "x-forwarded-proto": "https", "sec-fetch-site": "same-origin"}) == 200


@pytest.mark.parametrize("key", ["origin", "referer"])
def test_local_http_address_still_works(key: str) -> None:
    assert _status({key: "http://127.0.0.1:8787"}, host="127.0.0.1:8787") == 200


@pytest.mark.parametrize("key", ["origin", "referer"])
@pytest.mark.parametrize(
    "headers",
    [
        {"url": "https://evil.example.com", "x-forwarded-proto": "https"},               # 别的网站
        {"url": f"https://{HOST}.evil.example.com", "x-forwarded-proto": "https"},       # 长得像的网站
        {"url": f"https://{HOST}:8443", "x-forwarded-proto": "https"},                   # 同一台的别的端口
        {"url": f"https://{HOST}"},                                                      # 没经过代理却说是 https
        {"url": f"http://{HOST}", "x-forwarded-proto": "https"},                         # 明文页面冲着 https 面板来
        {"url": f"https://{HOST}", "x-forwarded-proto": "https", "sec-fetch-site": "cross-site"},
        {"url": "null", "x-forwarded-proto": "https"},
    ],
)  # fmt: skip
def test_everything_else_is_still_refused(key: str, headers: dict[str, str]) -> None:
    headers = dict(headers)
    assert _status({key: headers.pop("url"), **headers}) == 403


def test_token_is_still_required_through_proxy() -> None:
    assert _status({"origin": f"https://{HOST}", "x-forwarded-proto": "https"}, token="wrong") == 403


class _Updater:
    def check_for_updates(self, **_kw):
        return {"ok": True}


def test_check_update_button_works_from_https_address(engine) -> None:
    """整条路走一遍：设置页的「检查更新」。"""
    engine.auto_updater = _Updater()
    client = TestClient(create_app(engine))
    headers = {
        "Host": HOST, "Origin": f"https://{HOST}", "X-Forwarded-Proto": "https", "X-Forwarded-Host": HOST,
        "X-Forwarded-For": "100.64.0.9", "Sec-Fetch-Site": "same-origin", "X-CSRF-Token": panel_csrf_token(engine),
    }  # fmt: skip
    assert client.post("/api/system/update/check", json={}, headers=headers).status_code == 200
    evil = {**headers, "Origin": "https://evil.example.com"}
    assert client.post("/api/system/update/check", json={}, headers=evil).status_code == 403
