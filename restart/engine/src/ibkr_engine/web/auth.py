"""面板 Tailscale/Token 访问门禁、助手 Bearer/HMAC 鉴权与请求速率限制器。"""

from __future__ import annotations

import hashlib
import hmac
import time
from collections import deque

from ibkr_engine.config import EngineConfig
from ibkr_engine.constants import (
    LOCAL_HOSTS,
    PANEL_AUTH_TAILSCALE,
    TAILSCALE_FORBIDDEN_ZH,
    TAILSCALE_USER_LOGIN_HEADER,
)
from ibkr_engine.state_machine import EngineStore

# Starlette TestClient 的默认对端名；生产环境 TCP 对端只会是 IP。
_TEST_CLIENT_HOSTS = frozenset({"testclient"})


def is_loopback_client(host: str | None) -> bool:
    h = (host or "").strip().lower().split("%")[0]
    return h in LOCAL_HOSTS or h in _TEST_CLIENT_HOSTS


def socket_peer_host(request) -> str:
    """只用 TCP 对端。不要读 X-Forwarded-For / X-Real-IP。

    uvicorn 默认 proxy_headers=True 时，会把 request.client 改成
    X-Forwarded-For 里的访客 IP。本函数假定调用方已经关掉那项，
    并且这里也不去读转发头，避免再误用访客 tailnet 地址做 loopback 检查。
    """
    client = getattr(request, "client", None)
    if client is None:
        return ""
    return getattr(client, "host", None) or ""


def tailscale_login_from(headers: dict[str, str] | None, raw_get=None) -> str:
    if raw_get is not None:
        return (raw_get(TAILSCALE_USER_LOGIN_HEADER) or raw_get(TAILSCALE_USER_LOGIN_HEADER.lower()) or "").strip()
    if not headers:
        return ""
    lowered = {str(k).lower(): str(v) for k, v in headers.items()}
    return (lowered.get(TAILSCALE_USER_LOGIN_HEADER.lower()) or "").strip()


def check_tailscale_panel(
    cfg: EngineConfig,
    *,
    client_host: str | None,
    login: str,
) -> tuple[bool, str]:
    """通过返回 (True, login)；失败返回 (False, 中文原因)。"""
    if not is_loopback_client(client_host):
        return False, TAILSCALE_FORBIDDEN_ZH
    if not login:
        return False, TAILSCALE_FORBIDDEN_ZH
    allowed = cfg.tailscale_allowed_logins
    if allowed and login not in allowed:
        return False, f"拒绝访问面板。Tailscale 登录 {login} 不在允许名单。"
    return True, login


def panel_actor(cfg: EngineConfig, login: str | None = None) -> str:
    if cfg.panel_auth == PANEL_AUTH_TAILSCALE:
        return (login or "").strip() or "unknown"
    return "fengge"


def check_panel_connection_gate(cfg: EngineConfig, conn) -> tuple[bool, str]:
    """统一校验 HTTP Request 与 WebSocket HTTPConnection 面板访问门禁，返回 (ok, login_or_error)。"""
    if cfg.panel_auth != PANEL_AUTH_TAILSCALE:
        return True, panel_actor(cfg)
    raw_headers = getattr(conn, "headers", None)
    login = tailscale_login_from(None, raw_get=raw_headers.get) if raw_headers is not None else ""
    return check_tailscale_panel(cfg, client_host=socket_peer_host(conn), login=login)


class RateLimiter:
    def __init__(self, per_minute: int) -> None:
        self.per_minute = max(1, int(per_minute))
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str, now: float | None = None) -> bool:
        t = time.time() if now is None else now
        q = self._hits.setdefault(key, deque())
        cutoff = t - 60.0
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.per_minute:
            return False
        q.append(t)
        return True


def verify_assistant(
    cfg: EngineConfig,
    store: EngineStore,
    *,
    bearer: str,
    timestamp: str,
    nonce: str,
    signature: str,
    method: str,
    path: str,
    body: bytes,
    now: float | None = None,
) -> tuple[bool, str]:
    if bearer:
        if cfg.assistant_token and hmac.compare_digest(bearer, cfg.assistant_token):
            return True, "token"
        return False, "token 无效"
    if not (timestamp and nonce and signature and cfg.assistant_hmac_secret):
        return False, "缺少 HMAC 头或未配置密钥"
    try:
        ts = int(timestamp)
    except ValueError:
        return False, "时间戳无效"
    now_i = int(time.time() if now is None else now)
    if abs(now_i - ts) > cfg.assistant_replay_window_sec:
        return False, "时间戳超出窗口"
    if not store.remember_nonce(nonce, ts):
        return False, "nonce 重放"
    msg = f"{timestamp}\n{nonce}\n{method.upper()}\n{path}\n".encode("utf-8") + body
    expect = hmac.new(cfg.assistant_hmac_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expect, signature.lower()):
        return False, "签名不匹配"
    return True, "hmac"
