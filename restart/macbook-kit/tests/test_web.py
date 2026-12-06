from fastapi.testclient import TestClient

from fengge.webapp import app


def test_core_pages_render():
    client = TestClient(app)
    for path in ("/", "/briefings", "/alerts", "/orders", "/trades", "/settings"):
        resp = client.get(path)
        assert resp.status_code == 200, path
        assert "美股监控" in resp.text
