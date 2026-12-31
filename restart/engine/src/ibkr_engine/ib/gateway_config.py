"""问 Gateway 的 API 设置里「Read-Only API」勾没勾。只读，不改设置。

盈透规定这个勾只能本人在 Gateway 界面里取消，接口改不了，所以合天只负责看，勾着就教人去取消。
单独连一次、问完就断，不碰面板自己的连接。
"""

from __future__ import annotations

import threading

from ibkr_engine.constants import LOCAL_HOSTS
from ibkr_engine.ib.readonly import is_readonly_confirmation, parse_ib_error

CLIENT_ID = 990


def read_only_checked(host: str, port: int, *, client_id: int = CLIENT_ID, timeout: float = 6.0) -> bool | None:
    """True 勾着，False 没勾，None 没问出来（没连上，或 Gateway 太旧）。"""
    if host not in LOCAL_HOSTS:
        raise ValueError("只能问本机上的 IB Gateway / TWS。")
    from ibapi.client import EClient
    from ibapi.protobuf.ConfigRequest_pb2 import ConfigRequest
    from ibapi.wrapper import EWrapper

    answer: list[bool] = []
    ready, done = threading.Event(), threading.Event()

    class _Ask(EWrapper, EClient):
        def __init__(self) -> None:
            EClient.__init__(self, self)

        def nextValidId(self, orderId: int) -> None:  # noqa: N802
            ready.set()

        def error(self, *args, **kwargs) -> None:  # noqa: ANN002, ANN003
            _, code, message = parse_ib_error(*args, **kwargs)
            if is_readonly_confirmation(code, message):
                answer.append(True)
                done.set()

        def configResponseProtoBuf(self, configResponseProto) -> None:  # noqa: N802, N803
            settings = configResponseProto.api.settings
            if settings.HasField("readOnlyApi"):
                answer.append(bool(settings.readOnlyApi))
            done.set()

    app = _Ask()
    try:
        app.connect(host, port, client_id)
        if not app.isConnected():
            return None
        threading.Thread(target=app.run, name="gateway-config", daemon=True).start()
        if ready.wait(timeout) and not done.is_set():
            app.reqConfigProtoBuf(ConfigRequest(reqId=1))
            done.wait(timeout)
    except OSError:
        return None
    finally:
        app.disconnect()
    return answer[0] if answer else None
