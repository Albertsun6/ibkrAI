"""18081/18082 本机语音侧车全端点 Fail-Closed 鉴权、密钥原子自举与客户端短路门禁测试。"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import stat
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine import local_stt, voice_local_intent

ENGINE_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ENGINE_ROOT / "scripts"


def _load_local_stt_server_module():
    spec = importlib.util.spec_from_file_location("local_stt_server_failclosed_test", SCRIPTS_DIR / "local_stt_server.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_18081_all_endpoints_fail_closed_and_multipart_short_circuit(tmp_path, monkeypatch):
    mod = _load_local_stt_server_module()
    missing_key = tmp_path / "missing.key"
    monkeypatch.delenv("IBKR_LOCAL_AI_KEY", raising=False)
    monkeypatch.delenv("IBKR_ENGINE_LOCAL_AI_KEY", raising=False)
    monkeypatch.setenv("IBKR_LOCAL_AI_KEY_FILE", str(missing_key))

    assert mod.app.openapi_url is None
    assert not hasattr(mod, "_check_auth"), "禁止保留 Fail-Open 的 _check_auth"

    decode_called = []
    monkeypatch.setattr(mod, "_decode_to_pcm16k", lambda *a, **kw: decode_called.append(1))
    client = TestClient(mod.app)

    # 1) 无密钥时全部 HTTP 端点（含 /openapi.json / /health / /v1/models / /v1/audio/transcriptions）一律 403
    assert client.get("/openapi.json").status_code == 403
    assert client.get("/health").status_code == 403
    assert client.get("/v1/models").status_code == 403
    assert client.get("/v1/audio/wake-status").status_code == 403
    assert client.post("/v1/audio/wake-validate", json={"keyword": "旺财旺财"}).status_code == 403
    assert client.post("/v1/audio/transcriptions", files={"file": ("a.wav", b"RIFF0000WAVE" + b"\x00" * 128, "audio/wav")}).status_code == 403
    assert decode_called == []

    # 2) 配置有效密钥后：错密钥 / 带 Origin / 非回环 Host 一律 403；正确回环无 Origin 放行
    key_file = tmp_path / "local_ai.key"
    key_file.write_text("valid-sidecar-secret-123456\n", encoding="utf-8")
    os.chmod(key_file, 0o600)
    monkeypatch.setenv("IBKR_LOCAL_AI_KEY_FILE", str(key_file))
    ok_hdr = {"Authorization": "Bearer valid-sidecar-secret-123456"}

    assert client.get("/v1/models", headers={"Authorization": "Bearer wrong-key"}).status_code == 403
    assert client.get("/v1/models", headers={**ok_hdr, "Origin": "https://evil.example"}).status_code == 403
    assert client.get("/v1/models", headers={**ok_hdr, "Host": "evil.example:18081"}).status_code == 403
    assert client.post(
        "/v1/audio/transcriptions",
        headers={**ok_hdr, "Origin": "https://evil.example"},
        files={"file": ("a.wav", b"RIFF0000WAVE" + b"\x00" * 128, "audio/wav")},
    ).status_code == 403
    assert decode_called == []

    # 正确凭据访问 /v1/models 成功，/openapi.json 已彻底关闭返回 404
    r_models = client.get("/v1/models", headers=ok_hdr)
    assert r_models.status_code == 200
    assert client.get("/openapi.json", headers=ok_hdr).status_code == 404

    # 3) 软链密钥文件 Fail-Closed
    sym_key = tmp_path / "sym.key"
    sym_key.symlink_to(key_file)
    monkeypatch.setenv("IBKR_LOCAL_AI_KEY_FILE", str(sym_key))
    assert client.get("/v1/models", headers=ok_hdr).status_code == 403


def test_clients_fail_closed_without_valid_key(tmp_path, monkeypatch):
    missing = tmp_path / "no_such.key"
    monkeypatch.delenv("IBKR_ENGINE_LOCAL_AI_KEY", raising=False)
    monkeypatch.delenv("IBKR_LOCAL_AI_KEY", raising=False)
    monkeypatch.setenv("IBKR_LOCAL_AI_KEY_FILE", str(missing))

    called = []

    class _BoomClient:
        def __init__(self, *a, **kw):
            called.append(1)
            raise AssertionError("无密钥时客户端严禁发起任何网络请求")

    monkeypatch.setattr(local_stt.httpx, "Client", _BoomClient)
    monkeypatch.setattr(local_stt.httpx, "AsyncClient", _BoomClient)
    monkeypatch.setattr(voice_local_intent.httpx, "Client", _BoomClient)
    monkeypatch.setattr(voice_local_intent.httpx, "AsyncClient", _BoomClient)

    st = local_stt.local_stt_status(force=True)
    assert st["ok"] is False and st["ready"] is False
    tr = asyncio.run(local_stt.transcribe_local_audio(b"RIFF\x00\x00\x00\x00WAVE" + b"\x00" * 200, content_type="audio/wav"))
    assert tr["ok"] is False and "密钥" in tr["error"]

    ist = voice_local_intent.local_intent_status(force=True)
    assert ist["ok"] is False and ist["ready"] is False
    il = asyncio.run(voice_local_intent._call_local_intent_llm("买十股苹果", frozen_ctx={}))
    assert il["ok"] is False and "密钥" in il["error"]
    assert called == []


def test_shell_key_atomic_bootstrap_conflict_symlink_and_18082_flags(tmp_path):
    helper = SCRIPTS_DIR / "_local_ai_key.sh"
    intent_sh = SCRIPTS_DIR / "local_intent_llm.sh"

    # 1) 并发双进程原子自举：零 tmp 残留，两进程拿到完全一致的 0600 密钥
    ai_home = tmp_path / "ai_home"
    cmd = f'source "{helper}" && ensure_local_ai_key 0 && printf "%s" "$RESOLVED_LOCAL_AI_KEY"'
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(tmp_path),
        "IBKR_LOCAL_AI_HOME": str(ai_home),
    }
    p1 = subprocess.Popen(["bash", "-c", cmd], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    p2 = subprocess.Popen(["bash", "-c", cmd], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    o1, e1 = p1.communicate(timeout=10)
    o2, e2 = p2.communicate(timeout=10)
    assert p1.returncode == 0, e1
    assert p2.returncode == 0, e2
    assert len(o1) >= 32 and o1 == o2
    key_file = ai_home / "local_ai.key"
    assert stat.S_IMODE(key_file.stat().st_mode) == 0o600
    assert list(ai_home.glob(".local_ai.key.tmp.*")) == []

    # 2) 环境变量密钥与已有文件冲突 -> 直接 exit 1 阻断
    conflict_env = {**env, "IBKR_ENGINE_LOCAL_AI_KEY": "conflicting-key-value-9999"}
    r_conf = subprocess.run(["bash", "-c", cmd], env=conflict_env, capture_output=True, text=True, timeout=10)
    assert r_conf.returncode != 0 and "不一致" in r_conf.stderr

    # 3) 悬空软链 -> 直接 exit 1 阻断
    dangling = tmp_path / "dangling.key"
    dangling.symlink_to(tmp_path / "does_not_exist.target")
    sym_env = {**env, "IBKR_LOCAL_AI_KEY_FILE": str(dangling)}
    r_sym = subprocess.run(["bash", "-c", cmd], env=sym_env, capture_output=True, text=True, timeout=10)
    assert r_sym.returncode != 0 and "符号链接" in r_sym.stderr

    # 4) 文件缺失但设了环境变量 -> 原子物化该环境值而非随机分裂
    mat_home = tmp_path / "mat_home"
    mat_env = {**env, "IBKR_LOCAL_AI_HOME": str(mat_home), "IBKR_ENGINE_LOCAL_AI_KEY": "env-materialized-secret-888"}
    r_mat = subprocess.run(["bash", "-c", cmd], env=mat_env, capture_output=True, text=True, timeout=10)
    assert r_mat.returncode == 0 and r_mat.stdout == "env-materialized-secret-888"
    assert (mat_home / "local_ai.key").read_text(encoding="utf-8").strip() == "env-materialized-secret-888"

    # 5) 18082 local_intent_llm.sh 对缺少安全参数的 llama-server 拒绝降级启动
    fake_model = tmp_path / "fake.gguf"
    fake_model.write_bytes(b"GGUF")
    bad_llama = tmp_path / "bad-llama-server"
    bad_llama.write_text("#!/usr/bin/env bash\necho '--api-key-file --no-slots'\n", encoding="utf-8")
    os.chmod(bad_llama, 0o755)
    r_bad = subprocess.run(
        ["bash", str(intent_sh), str(fake_model)],
        env={**env, "IBKR_LLAMA_SERVER_BIN": str(bad_llama)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert r_bad.returncode != 0 and "--no-webui" in r_bad.stderr

    # 6) B-F11：预置空密钥文件时双进程并发自举必须收敛到同一把密钥（无竞争分裂）
    empty_home = tmp_path / "empty_race_home"
    empty_home.mkdir(mode=0o700)
    empty_key = empty_home / "local_ai.key"
    empty_key.write_text("# comment only\n\n", encoding="utf-8")
    os.chmod(empty_key, 0o600)
    race_env = {**env, "IBKR_LOCAL_AI_HOME": str(empty_home)}
    p_e1 = subprocess.Popen(["bash", "-c", cmd], env=race_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    p_e2 = subprocess.Popen(["bash", "-c", cmd], env=race_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    eo1, ee1 = p_e1.communicate(timeout=10)
    eo2, ee2 = p_e2.communicate(timeout=10)
    assert p_e1.returncode == 0 and p_e2.returncode == 0, (ee1, ee2)
    assert len(eo1) >= 32 and eo1 == eo2
    assert empty_key.read_text(encoding="utf-8").strip() == eo1

    # 7) B-F13：local_intent_llm.sh 使用 --cors-origins "" 且经由 local_llm_auth_proxy.py 保护
    intent_txt = intent_sh.read_text(encoding="utf-8")
    assert '--cors-origins ""' in intent_txt
    assert "local_llm_auth_proxy.py" in intent_txt


def test_default_home_key_conflict_and_18082_proxy_all_endpoints_fail_closed(tmp_path, monkeypatch):
    """B-F12 + B-F13：全路径冲突/权限/软链校验 + 18082 代理对 /health、/v1/health、/v1/models、/v1/chat/completions 全端点 401/403/200。"""
    import http.server
    import threading

    import httpx

    from ibkr_engine import local_stt

    stt_mod = _load_local_stt_server_module()
    proxy_path = Path(__file__).resolve().parents[1] / "scripts" / "local_llm_auth_proxy.py"
    spec = importlib.util.spec_from_file_location("local_llm_auth_proxy_test", proxy_path)
    assert spec and spec.loader
    proxy_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(proxy_mod)

    home = tmp_path / "ai_home"
    home.mkdir(mode=0o700)
    kf = home / "local_ai.key"
    kf.write_text("file-trusted-key-20261214\n", encoding="utf-8")
    os.chmod(kf, 0o600)

    # B-F12：未设 IBKR_LOCAL_AI_KEY_FILE 仅设 IBKR_LOCAL_AI_HOME 时，环境变量与文件冲突也必须 Fail-Closed
    monkeypatch.delenv("IBKR_LOCAL_AI_KEY_FILE", raising=False)
    monkeypatch.setenv("IBKR_LOCAL_AI_HOME", str(home))
    monkeypatch.setenv("IBKR_ENGINE_LOCAL_AI_KEY", "different-env-key-99999999")
    assert stt_mod._read_api_key() == ""
    assert local_stt.resolve_local_ai_key() == ""
    assert proxy_mod.read_api_key() == ""

    # 文件权限过宽（0644）时即使设了环境变量也必须 Fail-Closed
    os.chmod(kf, 0o644)
    monkeypatch.setenv("IBKR_ENGINE_LOCAL_AI_KEY", "file-trusted-key-20261214")
    assert stt_mod._read_api_key() == ""
    assert local_stt.resolve_local_ai_key() == ""

    # 恢复 0600 且一致 -> 解析成功
    os.chmod(kf, 0o600)
    assert stt_mod._read_api_key() == "file-trusted-key-20261214"
    assert local_stt.resolve_local_ai_key() == "file-trusted-key-20261214"
    assert proxy_mod.read_api_key() == "file-trusted-key-20261214"

    # B-F13：启动模拟上游 + 18082 鉴权代理，实测全端点 HTTP 行为
    class _DummyUpstream(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _ok(self):
            body = b'{"status":"ok","data":[{"id":"qwen"}]}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = _ok
        do_POST = _ok

    up_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _DummyUpstream)
    up_port = up_srv.server_address[1]
    up_th = threading.Thread(target=up_srv.serve_forever, daemon=True)
    up_th.start()

    px_srv = proxy_mod.make_proxy_server("127.0.0.1", 0, upstream_host="127.0.0.1", upstream_port=up_port)
    px_port = px_srv.server_address[1]
    px_th = threading.Thread(target=px_srv.serve_forever, daemon=True)
    px_th.start()
    try:
        base = f"http://127.0.0.1:{px_port}"
        auth_h = {"Authorization": "Bearer file-trusted-key-20261214"}
        with httpx.Client(trust_env=False, timeout=5.0) as client:
            for ep in ("/health", "/v1/health", "/v1/models", "/slots"):
                assert client.get(f"{base}{ep}").status_code == 401
                assert client.get(f"{base}{ep}", headers={"Origin": "https://evil.example", **auth_h}).status_code == 403
                assert client.get(f"{base}{ep}", headers=auth_h).status_code == 200
            assert client.post(f"{base}/v1/chat/completions", json={"messages": []}).status_code == 401
            assert client.post(f"{base}/v1/chat/completions", json={"messages": []}, headers=auth_h).status_code == 200
    finally:
        px_srv.shutdown()
        px_srv.server_close()
        up_srv.shutdown()
        up_srv.server_close()
