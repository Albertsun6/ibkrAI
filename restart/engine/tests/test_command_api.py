from __future__ import annotations

import hashlib
import hmac
import json
import time

from fastapi.testclient import TestClient

from ibkr_engine.web.app import create_app


def _signed(secret: str, method: str, path: str, body: bytes, ts: str, nonce: str) -> str:
    msg = f"{ts}\n{nonce}\n{method.upper()}\n{path}\n".encode("utf-8") + body
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def test_bearer_status_and_pause(engine):
    engine.start()
    client = TestClient(create_app(engine))
    headers = {"Authorization": "Bearer asst-test-token"}
    r = client.post("/assistant/v1/command", headers=headers, json={"cmd": "status"})
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert r.json()["account_mode"] in {"paper", "live"}
    p = client.post("/assistant/v1/command", headers=headers, json={"cmd": "pause"})
    assert p.json()["paused"] is True
    assert engine.store.is_paused()
    client.post("/assistant/v1/command", headers=headers, json={"cmd": "resume"})
    assert not engine.store.is_paused()


def test_hmac_and_replay(engine):
    engine.start()
    client = TestClient(create_app(engine))
    body = json.dumps({"cmd": "positions"}, separators=(",", ":")).encode()
    ts = str(int(time.time()))
    nonce = "n-once-1"
    sig = _signed("hmac-test-secret", "POST", "/assistant/v1/command", body, ts, nonce)
    headers = {
        "X-Engine-Timestamp": ts,
        "X-Engine-Nonce": nonce,
        "X-Engine-Signature": sig,
        "Content-Type": "application/json",
    }
    r = client.post("/assistant/v1/command", headers=headers, content=body)
    assert r.status_code == 200
    replay = client.post("/assistant/v1/command", headers=headers, content=body)
    assert replay.status_code == 401
    assert "重放" in replay.json()["error"]


def test_stale_timestamp_rejected(engine):
    engine.start()
    client = TestClient(create_app(engine))
    body = b'{"cmd":"status"}'
    ts = str(int(time.time()) - 10_000)
    nonce = "old-nonce"
    sig = _signed("hmac-test-secret", "POST", "/assistant/v1/command", body, ts, nonce)
    r = client.post(
        "/assistant/v1/command",
        headers={
            "X-Engine-Timestamp": ts,
            "X-Engine-Nonce": nonce,
            "X-Engine-Signature": sig,
            "Content-Type": "application/json",
        },
        content=body,
    )
    assert r.status_code == 401


def test_unknown_and_submit_rejected(engine):
    engine.start()
    client = TestClient(create_app(engine))
    headers = {"Authorization": "Bearer asst-test-token"}
    r = client.post("/assistant/v1/command", headers=headers, json={"cmd": "submit"})
    assert r.status_code == 400
    assert r.json()["ok"] is False


def test_veto_via_api(engine):
    engine.start()
    engine.tick()
    draft = engine.store.list_drafts()[0]
    client = TestClient(create_app(engine))
    headers = {"Authorization": "Bearer asst-test-token"}
    r = client.post("/assistant/v1/command", headers=headers, json={"cmd": "veto", "draft_id": draft.id})
    assert r.status_code == 200
    assert engine.store.get_draft(draft.id).state.value == "VETOED"


def test_unauth_rejected(engine):
    client = TestClient(create_app(engine))
    r = client.post("/assistant/v1/command", json={"cmd": "status"})
    assert r.status_code == 401
