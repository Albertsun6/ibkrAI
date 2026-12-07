"""即使备份持有设置锁，桌面也能立即恢复只读，并废弃之前的启用请求。"""

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from ibkr_engine import desktop_app
from ibkr_engine.desktop_state import DesktopState
from ibkr_engine.desktop_tws import _BoundCallbacks, account_profile
from test_desktop_app import Keys, ORIGIN, enter
from test_desktop_tws import CallbackRecorder


def test_revoke_during_backup_invalidates_pending_enable(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_app.os, "environ", desktop_app.os.environ.copy())
    desktop_app.desktop_environment()
    state = DesktopState(tmp_path, keys=Keys())
    raw_id = "DU00000000"
    pid = account_profile(raw_id, "paper")[1]
    state.set_probe(7497, {"profile_id": pid, "masked_account": "DU***00"})
    state.connect_probed(pid)
    state.restart = False
    app, engine, broker, _ = desktop_app.build_app(state, "test-session")
    try:
        gate = broker._gate = _BoundCallbacks(broker, CallbackRecorder())
        gate.managedAccounts(raw_id)
        gate.nextValidId(1)
        gate.positionEnd()
        gate.openOrderEnd()
        broker.enable_session_trading(broker.trading_session_id)
        payload = {"confirmed": True, "profile_id": pid, "mode": "paper", "session_id": broker.trading_session_id}
        with TestClient(app, base_url="http://127.0.0.1:8788") as client, ThreadPoolExecutor(2) as pool:
            enter(state, client)
            with state.lock:
                enable = pool.submit(client.post, "/desktop/action/enable-trading", headers=ORIGIN, json=payload)
                stop = pool.submit(client.post, "/desktop/action/disable-trading", headers=ORIGIN, json={})
                assert stop.result(timeout=2).status_code == 200
                assert not broker.session_trading_enabled and not engine.cfg.trading_enabled
            assert enable.result(timeout=2).status_code == 400
            assert not broker.session_trading_enabled
    finally:
        engine.stop()
        engine.store.conn.close()
