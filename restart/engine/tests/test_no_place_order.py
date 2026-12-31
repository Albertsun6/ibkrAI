from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from ibkr_engine.constants import ALLOWED_ECLIENT_METHODS
from ibkr_engine.ib.allowlist import AllowlistedClient, MethodNotAllowed, assert_allowed
from ibkr_engine.ib.fake import FakeBroker
from ibkr_engine.ib.safe_client import (
    OrderSubmitForbidden,
    SafeBroker,
    WriteAccessForbidden,
    install_ibapi_guard,
)

ROOT = Path(__file__).resolve().parents[1]
# 报单调用只允许出现在 trading/submit.py。假客户端里的同名方法只负责抛错。
ALLOW_PLACEORDER = {
    ROOT / "src" / "ibkr_engine" / "trading" / "submit.py",
    ROOT / "src" / "ibkr_engine" / "ib" / "fake.py",
    ROOT / "src" / "ibkr_engine" / "orderd" / "wire.py",
    ROOT / "tests" / "test_no_place_order.py",
    ROOT / "tests" / "test_orderd_basics.py",
}
CALL_RE = re.compile(r"""(?<![A-Za-z_])placeOrder\s*\(""")
GLOBAL_CANCEL_RE = re.compile(r"""(?<![A-Za-z_])reqGlobalCancel\s*\(""")
ALLOW_GLOBAL_CANCEL = {
    ROOT / "src" / "ibkr_engine" / "orderd" / "manual_wire.py",
    ROOT / "src" / "ibkr_engine" / "trading" / "submit.py",
    ROOT / "tests" / "test_no_place_order.py",
    ROOT / "tests" / "test_confirmed_submit.py",
    ROOT / "tests" / "test_conditions_and_oca.py",
}
TRANSMIT_RE = re.compile(r"""\btransmit\s*=\s*True\b|\.transmit\s*=\s*True\b""")
BIND_CALL_RE = re.compile(r"""(?<![A-Za-z_])req(?:OpenOrders|AutoOpenOrders)\s*\(""")
ALLOW_BIND = {
    ROOT / "src" / "ibkr_engine" / "orderd" / "manual_wire.py",
    ROOT / "src" / "ibkr_engine" / "ib" / "safe_client.py",
    ROOT / "tests" / "test_no_place_order.py",
}


def _py_files() -> list[Path]:
    files = list((ROOT / "src").rglob("*.py")) + list((ROOT / "tests").rglob("*.py"))
    return [p for p in files if ".venv" not in p.parts]


def test_placeorder_call_only_inside_the_guard():
    """只查调用 `placeOrder(`。注释和字符串里提到这个名字是为了封死它。"""
    offenders: list[str] = []
    allowed = {p.resolve() for p in ALLOW_PLACEORDER}
    for path in _py_files():
        if path.resolve() in allowed:
            continue
        text = path.read_text(encoding="utf-8")
        if CALL_RE.search(text):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == [], f"placeOrder(...) 只允许出现在守卫里：{offenders}"


def test_no_placeorder_call_outside_guard():
    offenders: list[str] = []
    for path in _py_files():
        if path.resolve() in {p.resolve() for p in ALLOW_PLACEORDER}:
            continue
        text = path.read_text(encoding="utf-8")
        if CALL_RE.search(text):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_new_modules_are_checked_too():
    """别的子工程也查。以后新加的模块不在名单里，写了报单就会在这里失败。"""
    repo = ROOT.parents[1]
    if ROOT.parent.name != "restart" or not (repo / ".git").exists():
        pytest.skip("独立部署：没有完整仓库")
    names = subprocess.run(["git", "-C", str(repo), "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.py"], capture_output=True, check=True).stdout
    allowed = ("restart/engine/", "restart/papertrader/src/papertrader/guard.py", "restart/papertrader/src/papertrader/gateway.py", "restart/papertrader/tests/",
               "restart/macbook-kit/", "restart/starter-kit/")  # 后两个是教学用的旧套件，各有自己的客户端和测试
    offenders = []
    for name in filter(None, os.fsdecode(names).split("\0")):
        if name.startswith(allowed) or not (repo / name).is_file():
            continue
        text = (repo / name).read_text(encoding="utf-8")
        if CALL_RE.search(text) or GLOBAL_CANCEL_RE.search(text) or TRANSMIT_RE.search(text):
            offenders.append(name)
    assert offenders == []


def test_no_transmit_true_outside_submit_entry():
    """正式报单的传送标志只允许写在确认后的报单入口。"""
    allowed = {
        (ROOT / "src" / "ibkr_engine" / "trading" / "submit.py").resolve(),
        (ROOT / "src" / "ibkr_engine" / "orderd" / "manual_wire.py").resolve(),  # 0 号改单搬过来了
    }
    offenders: list[str] = []
    for path in _py_files():
        if path.resolve() in allowed:
            continue
        text = path.read_text(encoding="utf-8")
        if TRANSMIT_RE.search(text):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []
    submit_text = (ROOT / "src" / "ibkr_engine" / "trading" / "submit.py").read_text(encoding="utf-8")
    assert TRANSMIT_RE.search(submit_text)
    for banned in ("Deposit", "WireTransfer", "reqAccountUpdates", "suppress"):
        assert banned not in submit_text


def test_global_cancel_only_inside_submit_guard():
    """reqGlobalCancel 仅允许在 trading/submit.py 内经 panel 凭证放行，其它模块一律禁止。"""
    allowed = {p.resolve() for p in ALLOW_GLOBAL_CANCEL}
    offenders: list[str] = []
    for path in _py_files():
        if path.resolve() in allowed:
            continue
        text = path.read_text(encoding="utf-8")
        if GLOBAL_CANCEL_RE.search(text):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == [], f"reqGlobalCancel(...) 只允许出现在报单守卫里：{offenders}"


def test_safe_broker_place_order_raises():
    wrapped = SafeBroker(FakeBroker())
    with pytest.raises(OrderSubmitForbidden):
        wrapped.placeOrder(1, None, None)
    with pytest.raises(OrderSubmitForbidden):
        wrapped.place_order(1, None, None)


def test_unwrapped_fake_also_raises():
    with pytest.raises(OrderSubmitForbidden):
        FakeBroker().placeOrder(1, None, None)


def test_ibapi_guard_patches_eclient_if_present():
    installed = install_ibapi_guard()
    try:
        from ibapi.client import EClient
    except ImportError:
        pytest.skip("ibapi 未安装")
    assert installed
    client = EClient(None)
    with pytest.raises(OrderSubmitForbidden):
        client.placeOrder(1, None, None)
    with pytest.raises(WriteAccessForbidden):
        client.reqOpenOrders()
    with pytest.raises(WriteAccessForbidden):
        client.reqAutoOpenOrders(True)


def test_no_bind_open_orders_call_outside_guard():
    """reqOpenOrders / reqAutoOpenOrders 会绑定 TWS 单，只读下弹写权限。"""
    offenders: list[str] = []
    allowed = {p.resolve() for p in ALLOW_BIND}
    for path in _py_files():
        if path.resolve() in allowed:
            continue
        text = path.read_text(encoding="utf-8")
        if BIND_CALL_RE.search(text):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == [], f"绑定类请求只允许出现在守卫里：{offenders}"


def test_safe_broker_bind_methods_raise():
    wrapped = SafeBroker(FakeBroker())
    with pytest.raises(WriteAccessForbidden):
        wrapped.reqOpenOrders()
    with pytest.raises(WriteAccessForbidden):
        wrapped.reqAutoOpenOrders(True)


def test_eclient_allowlist_runtime():
    for name in (
        "connect",
        "disconnect",
        "run",
        "isConnected",
        "reqCurrentTime",
        "reqMarketDataType",
        "reqMktData",
        "cancelMktData",
        "reqPositions",
        "cancelPositions",
        "reqAccountSummary",
        "cancelAccountSummary",
        "reqPnL",
        "cancelPnL",
        "reqPnLSingle",
        "cancelPnLSingle",
        "reqAllOpenOrders",
        "reqExecutions",
        "reqAccountUpdates",
    ):
        assert name in ALLOWED_ECLIENT_METHODS
        assert_allowed(name)
    with pytest.raises(MethodNotAllowed):
        assert_allowed("cancelAccountUpdates")
    with pytest.raises(OrderSubmitForbidden):
        assert_allowed("placeOrder")
    with pytest.raises(WriteAccessForbidden):
        assert_allowed("reqOpenOrders")
    with pytest.raises(WriteAccessForbidden):
        assert_allowed("reqAutoOpenOrders")
    # 已完成的只读订单回放已列入 ALLOWED_ECLIENT_METHODS，仅允许只读同步
    assert_allowed("reqCompletedOrders")
    with pytest.raises(OrderSubmitForbidden):
        assert_allowed("reqGlobalCancel")
    # #52 第一版把 reqContractDetails / reqHistoricalData 加进了只读名单；ADR-0014 新增只读 Scanner 频道。
    assert_allowed("reqScannerSubscription")
    assert_allowed("cancelScannerSubscription")
    with pytest.raises(MethodNotAllowed):
        assert_allowed("reqFundamentalData")
    with pytest.raises(MethodNotAllowed):
        assert_allowed("reqWshMetaData")

    class Dummy:
        def reqPositions(self) -> str:
            return "ok"

        def reqCompletedOrders(self, api_only: bool) -> str:
            return f"completed:{api_only}"

        def reqWshMetaData(self) -> None:
            raise AssertionError("不该走到真方法")

    wrapped = AllowlistedClient(Dummy())
    assert wrapped.reqPositions() == "ok"
    assert wrapped.reqCompletedOrders(False) == "completed:False"
    with pytest.raises(MethodNotAllowed):
        wrapped.reqWshMetaData()


def test_verify_readonly_script_never_binds():
    text = (ROOT / "scripts" / "verify_readonly.py").read_text(encoding="utf-8")
    sh = (ROOT / "scripts" / "verify-readonly.sh").read_text(encoding="utf-8")
    assert "reqOpenOrders(" not in text
    assert "reqAutoOpenOrders(" not in text
    assert "reqCompletedOrders(" not in text
    assert "placeOrder(" not in text
    assert "127.0.0.1" in sh
    assert "4001" in sh
    import importlib.util

    spec = importlib.util.spec_from_file_location("verify_readonly", ROOT / "scripts" / "verify_readonly.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    report = mod.build_report(
        host="127.0.0.1",
        port=4001,
        minutes=5,
        client_id=71,
        counts={"reqAllOpenOrders": 1, "reqExecutions": 1, "reqPositions": 1},
        errors=[{"code": 321, "message": "Read-Only mode"}],
        saw_open_orders=True,
        saw_executions=False,
        all_open_orders_321=False,
        executions_321=True,
    )
    assert report["reqAllOpenOrders"]["got_data"] is True
    assert report["reqExecutions"]["error_321"] is True
    assert "reqAllOpenOrders" in report["per_method_counts"]


def test_local_voice_modules_never_import_trading():
    import ast

    for rel in (
        "src/ibkr_engine/local_stt.py",
        "src/ibkr_engine/voice_local_intent.py",
        "src/ibkr_engine/voice_slot_probing.py",
    ):
        src = (ROOT / rel).read_text(encoding="utf-8")
        tree = ast.parse(src, filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("ibkr_engine.trading"), f"{rel} imported {alias.name}"
            elif isinstance(node, ast.ImportFrom):
                mod = str(node.module or "")
                assert not mod.startswith("ibkr_engine.trading"), f"{rel} imported {mod}"
        assert not CALL_RE.search(src)
        assert not GLOBAL_CANCEL_RE.search(src)
        assert not TRANSMIT_RE.search(src)

