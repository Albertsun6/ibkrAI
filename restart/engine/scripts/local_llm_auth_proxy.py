#!/usr/bin/env python3
"""18082 固定意图模型侧车 Fail-Closed 统一鉴权与跨源拦截代理（覆盖含 /health 与 /v1/health 在内的全部端点）。"""

from __future__ import annotations

import argparse
import hmac
import http.client
import json
import os
import signal
import socket
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

DEFAULT_KEY_PATH = Path.home() / ".local/share/ibkr-local-ai/local_ai.key"
_HOP_BY_HOP = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "host",
        "content-length",
    }
)


def _resolve_key_file() -> Path:
    explicit = (os.environ.get("IBKR_LOCAL_AI_KEY_FILE") or "").strip()
    if explicit:
        return Path(explicit).expanduser()
    home = (os.environ.get("IBKR_LOCAL_AI_HOME") or "").strip()
    if home:
        return Path(home).expanduser() / "local_ai.key"
    return DEFAULT_KEY_PATH


def _read_first_key_line(path: Path) -> str:
    try:
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            return ""
        st = path.lstat()
        if hasattr(os, "getuid") and st.st_uid != os.getuid():
            return ""
        if (st.st_mode & 0o077) != 0:
            return ""
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if len(line) < 12 or any(ch.isspace() for ch in line):
                return ""
            return line
    except Exception:
        return ""
    return ""


def read_api_key() -> str:
    env_k = (os.environ.get("IBKR_ENGINE_LOCAL_AI_KEY") or os.environ.get("IBKR_LOCAL_AI_KEY") or "").strip()
    key_path = _resolve_key_file()
    if key_path.is_symlink() or key_path.parent.is_symlink():
        return ""
    if os.path.lexists(key_path):
        file_k = _read_first_key_line(key_path)
        if not file_k:
            return ""
        if env_k and not hmac.compare_digest(env_k, file_k):
            return ""
        return file_k
    if env_k and len(env_k) >= 12 and not any(ch.isspace() for ch in env_k):
        return env_k
    return ""


def _pick_free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def make_proxy_server(host: str, port: int, *, upstream_host: str, upstream_port: int) -> ThreadingHTTPServer:
    class _AuthProxyHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)

        def _handle(self) -> None:
            if (self.headers.get("Origin") or "").strip():
                self._send_json(403, {"detail": "cross_origin_forbidden"})
                return
            expected = read_api_key()
            auth = (self.headers.get("Authorization") or "").strip()
            token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if not expected or not token or not hmac.compare_digest(token, expected):
                self._send_json(401, {"detail": "unauthorized"})
                return

            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length > 0 else b""
            fwd_headers = {
                k: v for k, v in self.headers.items()
                if k.lower() not in _HOP_BY_HOP and k.lower() != "origin"
            }
            fwd_headers["Authorization"] = f"Bearer {expected}"
            if body:
                fwd_headers["Content-Length"] = str(len(body))

            conn = http.client.HTTPConnection(upstream_host, upstream_port, timeout=60.0)
            try:
                conn.request(self.command, self.path, body=body if body else None, headers=fwd_headers)
                resp = conn.getresponse()
                resp_body = resp.read()
                self.send_response(resp.status)
                for k, v in resp.getheaders():
                    kl = k.lower()
                    if kl in _HOP_BY_HOP or kl.startswith("access-control-"):
                        continue
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(resp_body)))
                self.send_header("Connection", "close")
                self.end_headers()
                if resp_body:
                    self.wfile.write(resp_body)
            except Exception:
                self._send_json(502, {"detail": "upstream_unavailable"})
            finally:
                conn.close()

        do_GET = _handle
        do_POST = _handle
        do_PUT = _handle
        do_DELETE = _handle
        do_OPTIONS = _handle
        do_HEAD = _handle

    ThreadingHTTPServer.allow_reuse_address = True
    return ThreadingHTTPServer((host, int(port)), _AuthProxyHandler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="18082 Fail-Closed auth proxy")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18082)
    parser.add_argument("--upstream-port", type=int, default=0)
    args, rest = parser.parse_known_args(argv)
    child_cmd = rest[1:] if rest and rest[0] == "--" else rest

    if not read_api_key():
        print("安全拦截：18082 缺少有效密钥或密钥文件不可信，Fail-Closed 拒绝启动。", file=sys.stderr)
        return 1

    up_port = int(args.upstream_port) if int(args.upstream_port) > 0 else _pick_free_loopback_port()
    proc: subprocess.Popen[bytes] | None = None
    if child_cmd:
        full_cmd = [*child_cmd, "--host", "127.0.0.1", "--port", str(up_port)]
        proc = subprocess.Popen(full_cmd)

    server = make_proxy_server(args.host, args.port, upstream_host="127.0.0.1", upstream_port=up_port)

    def _stop(_signum: int, _frame: Any) -> None:
        server.shutdown()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
