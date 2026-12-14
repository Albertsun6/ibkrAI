"""本机回环语音转写客户端（仅连 127.0.0.1:18081 Qwen3-ASR / whisper-server，严禁静默上云）。

安全红线：
1. 物理隔离任何发单模块（绝不导入 trading.*）。
2. 强制回环地址校验（127.0.0.1 / localhost / ::1）、trust_env=False、follow_redirects=False。
3. 热词仅允许提取持仓与自选合法股票代码，禁止混入买入/卖出等方向词以防声调偏置。
4. 本地服务不可用或失败时直接返回明确中文错误，绝不悄悄把音频外发到云端或回退旧 web_speech。
"""

from __future__ import annotations

import hmac
import logging
import os
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

log = logging.getLogger(__name__)

MAX_LOCAL_AUDIO_BYTES = 2 * 1024 * 1024
MIN_LOCAL_AUDIO_BYTES = 100
DEFAULT_LOCAL_STT_URL = "http://127.0.0.1:18081"
DEFAULT_KEY_FILE = Path.home() / ".local/share/ibkr-local-ai/local_ai.key"
_SYM_RE = re.compile(r"^[A-Z][A-Z0-9.]{0,14}$")

_STT_PROBE_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_STT_PROBE_TTL = 3.0


def _resolve_local_ai_key_path() -> Path:
    explicit = (os.environ.get("IBKR_LOCAL_AI_KEY_FILE") or "").strip()
    if explicit:
        return Path(explicit).expanduser()
    home = (os.environ.get("IBKR_LOCAL_AI_HOME") or "").strip()
    if home:
        return Path(home).expanduser() / "local_ai.key"
    return DEFAULT_KEY_FILE


def _read_safe_key_file(path: Path) -> str:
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


def resolve_local_ai_key() -> str:
    """统一解析本机 18081/18082 语音侧车共享密钥（全路径防软链/异属主/宽权限/冲突分裂）。"""
    env_key = (os.environ.get("IBKR_ENGINE_LOCAL_AI_KEY") or os.environ.get("IBKR_LOCAL_AI_KEY") or "").strip()
    key_path = _resolve_local_ai_key_path()
    if key_path.is_symlink() or key_path.parent.is_symlink():
        log.warning("本机语音密钥路径或其父目录为符号链接，Fail-Closed 拒绝使用：%s", key_path)
        return ""
    if os.path.lexists(key_path):
        file_key = _read_safe_key_file(key_path)
        if not file_key:
            log.warning("本机语音密钥文件不可信（权限/属主/内容无效），Fail-Closed 拒绝使用：%s", key_path)
            return ""
        if env_key and not hmac.compare_digest(env_key, file_key):
            log.warning("IBKR_ENGINE_LOCAL_AI_KEY 与密钥文件不一致，Fail-Closed 拒绝使用：%s", key_path)
            return ""
        return file_key
    if env_key and len(env_key) >= 12 and not any(ch.isspace() for ch in env_key):
        return env_key
    return ""


def local_stt_config() -> dict[str, str]:
    base_url = (os.environ.get("IBKR_ENGINE_LOCAL_STT_URL") or DEFAULT_LOCAL_STT_URL).strip().rstrip("/")
    model = (os.environ.get("IBKR_ENGINE_LOCAL_STT_MODEL") or "Qwen3-ASR-1.7B-4bit").strip()
    api_key = resolve_local_ai_key()
    return {"base_url": base_url, "model": model, "api_key": api_key}


def _is_loopback_url(url: str) -> bool:
    host = (urlsplit(url).hostname or "").strip().lower()
    return host in {"127.0.0.1", "localhost", "::1"}


def _auth_headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}


def build_ticker_hotwords(engine: Any, *, limit: int = 40) -> list[str]:
    """仅提取持仓与自选合法 Ticker，绝不拼入方向词。"""
    seen: list[str] = []
    seen_set: set[str] = set()

    def _add(raw: Any) -> None:
        if len(seen) >= limit:
            return
        sym = str(raw or "").strip().upper()
        if sym and _SYM_RE.match(sym) and sym not in seen_set:
            seen_set.add(sym)
            seen.append(sym)

    try:
        broker = getattr(engine, "broker", None)
        if broker is not None and callable(getattr(broker, "positions", None)):
            for p in broker.positions() or []:
                _add(getattr(p, "symbol", "") or (p.get("symbol") if isinstance(p, dict) else ""))
    except Exception:
        pass
    try:
        wl = getattr(engine, "watchlist", None)
        if wl is not None and callable(getattr(wl, "symbols", None)):
            for sym in wl.symbols() or []:
                _add(sym)
    except Exception:
        pass
    try:
        cfg = getattr(engine, "cfg", None)
        picks_path = getattr(cfg, "stock_picks_path", None)
        if picks_path and Path(picks_path).is_file():
            from ibkr_engine.stock_picks import load_stock_picks

            data = load_stock_picks(picks_path)
            for item in (data.get("watchlist") or []) + (data.get("stocks") or []):
                if isinstance(item, dict):
                    _add(item.get("symbol"))
    except Exception:
        pass
    return seen


def build_hotword_context_str(engine: Any, hotwords: list[str]) -> str:
    """将持仓/自选代码与中英文公司简称拼为语音识别热词提示，仅用于兜底离线模式。"""
    if not hotwords:
        return ""
    names_tbl: dict[str, Any] = {}
    try:
        from ibkr_engine.company_names import _shorten_en, cached_company_names

        cpath = getattr(getattr(engine, "cfg", None), "company_names_path", None)
        names_tbl = cached_company_names(cpath) if cpath else {}
    except Exception:
        _shorten_en = lambda s: s  # noqa: E731
    items: list[str] = []
    for sym in hotwords[:40]:
        entry = names_tbl.get(sym)
        if entry is not None:
            zh = str(getattr(entry, "zh", "") or "").strip()
            en = _shorten_en(str(getattr(entry, "en", "") or "").strip())
            tags = [t for t in (zh, en) if t and t.upper() != sym]
            items.append(f"{sym} ({'/'.join(tags)})" if tags else sym)
        else:
            items.append(sym)
    return f"Vocabulary: {', '.join(items)}."


def validate_audio_bytes(raw: bytes, content_type: str) -> tuple[str, str]:
    """校验音频体积与文件头魔数，返回 (norm_mime, ext) 或抛 ValueError。"""
    if not raw or len(raw) < MIN_LOCAL_AUDIO_BYTES:
        raise ValueError("录音过短，请按住空格说完再松开")
    if len(raw) > MAX_LOCAL_AUDIO_BYTES:
        raise ValueError("录音超过 2MB 上限（最长约 15 秒），请精简重说")

    ct = str(content_type or "").split(";", 1)[0].strip().lower()
    if ct in {"audio/webm", "video/webm"}:
        if raw.startswith(b"\x1a\x45\xdf\xa3"):
            return "audio/webm", "webm"
    elif ct == "audio/ogg":
        if raw.startswith(b"OggS"):
            return "audio/ogg", "ogg"
    elif ct in {"audio/mp4", "audio/m4a", "audio/x-m4a", "video/mp4"}:
        if len(raw) >= 8 and raw[4:8] == b"ftyp":
            return "audio/mp4", "m4a"
    elif ct in {"audio/wav", "audio/x-wav"}:
        if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WAVE":
            return "audio/wav", "wav"
    elif ct in {"audio/mpeg", "audio/mp3"}:
        if raw.startswith(b"ID3") or (len(raw) >= 2 and raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0):
            return "audio/mpeg", "mp3"

    # 若浏览器未准确填写 Content-Type，按已知音频魔数二次严格探测
    if raw.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio/webm", "webm"
    if raw.startswith(b"OggS"):
        return "audio/ogg", "ogg"
    if len(raw) >= 8 and raw[4:8] == b"ftyp":
        return "audio/mp4", "m4a"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WAVE":
        return "audio/wav", "wav"
    if raw.startswith(b"ID3") or (len(raw) >= 2 and raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0):
        return "audio/mpeg", "mp3"

    raise ValueError(f"不支持或损坏的音频格式：{ct or '未知'}")


def local_stt_status(*, probe_timeout: float = 0.25, force: bool = False) -> dict[str, Any]:
    now = time.monotonic()
    cached = _STT_PROBE_CACHE.get("data")
    if not force and isinstance(cached, dict) and (now - float(_STT_PROBE_CACHE.get("ts") or 0.0)) < _STT_PROBE_TTL:
        return dict(cached)

    cfg = local_stt_config()
    base = cfg["base_url"]
    if not _is_loopback_url(base):
        out = {
            "ok": False,
            "ready": False,
            "url": base,
            "model": cfg["model"],
            "error": "本地语音服务仅允许监听本机回环地址",
        }
        _STT_PROBE_CACHE.update({"ts": now, "data": out})
        return dict(out)

    if not cfg["api_key"]:
        out = {
            "ok": False,
            "ready": False,
            "url": base,
            "model": cfg["model"],
            "error": "本机语音密钥未配置或校验失败（Fail-Closed）",
        }
        _STT_PROBE_CACHE.update({"ts": now, "data": out})
        return dict(out)

    ready = False
    model_name = cfg["model"]
    rss_mb = 0.0
    try:
        with httpx.Client(timeout=probe_timeout, trust_env=False, follow_redirects=False) as client:
            resp = client.get(f"{base}/health", headers=_auth_headers(cfg["api_key"]))
            if resp.status_code == 200:
                body = resp.json() if resp.content else {}
                ready = bool(body.get("ok"))
                if body.get("model"):
                    model_name = str(body["model"])
                if body.get("rss_mb"):
                    rss_mb = float(body["rss_mb"])
    except Exception:
        ready = False

    out = {
        "ok": True,
        "ready": ready,
        "url": base,
        "model": model_name,
        "rss_mb": rss_mb,
    }
    _STT_PROBE_CACHE.update({"ts": now, "data": out})
    return dict(out)


async def transcribe_local_audio(
    audio_bytes: bytes,
    *,
    content_type: str = "audio/webm",
    engine: Any = None,
    language: str = "",
    timeout_sec: float = 8.0,
    partial: bool = False,
) -> dict[str, Any]:
    """异步调用本机回环 STT 服务将语音转成文字；失败不回退云端。"""
    t0 = time.monotonic()
    try:
        norm_mime, ext = validate_audio_bytes(audio_bytes, content_type)
    except ValueError as exc:
        return {"ok": False, "text": "", "error": str(exc)}

    cfg = local_stt_config()
    base = cfg["base_url"]
    if not _is_loopback_url(base):
        return {"ok": False, "text": "", "error": f"安全拦截：本地转写仅允许回环地址，当前为 {base}"}
    if not cfg["api_key"]:
        return {"ok": False, "text": "", "error": "安全拦截：本机语音密钥未配置或校验失败（18081），请先运行 local_ai_stack.sh start"}

    hotwords = build_ticker_hotwords(engine) if engine is not None else []
    context_str = build_hotword_context_str(engine, hotwords) if hotwords else ""
    headers = _auth_headers(cfg["api_key"])

    is_whisper_cpp = base.endswith("/inference")
    url = base if is_whisper_cpp else f"{base}/v1/audio/transcriptions"
    form_data: dict[str, str] = {"model": cfg["model"]}
    if language:
        form_data["language"] = language
    if partial and not is_whisper_cpp:
        form_data["partial"] = "1"
    if context_str:
        if is_whisper_cpp:
            form_data["prompt"] = context_str
        else:
            form_data["context"] = context_str
            form_data["prompt"] = context_str

    eff_timeout = min(float(timeout_sec), 2.2) if partial else float(timeout_sec)
    try:
        async with httpx.AsyncClient(timeout=eff_timeout, trust_env=False, follow_redirects=False) as client:
            resp = await client.post(
                url,
                headers=headers,
                data=form_data,
                files={"file": (f"ptt.{ext}", audio_bytes, norm_mime)},
            )
    except httpx.TimeoutException:
        if partial:
            return {"ok": False, "busy": True, "partial": True, "text": "", "error": "快照超时已跳过"}
        return {"ok": False, "text": "", "error": "本机语音转写超时（请缩短说话时长或检查 18081 服务）"}
    except Exception:
        return {"ok": False, "text": "", "error": "本机语音转写服务未启动（127.0.0.1:18081），请先运行 local_ai_stack.sh start"}

    if resp.status_code != 200:
        err_msg = ""
        try:
            err_msg = str((resp.json() or {}).get("error") or "")
        except Exception:
            err_msg = ""
        return {
            "ok": False,
            "text": "",
            "error": err_msg or f"本机语音转写返回 HTTP {resp.status_code}",
        }

    try:
        body = resp.json()
    except Exception:
        return {"ok": False, "text": "", "error": "本机语音转写响应格式无效"}

    if body.get("busy"):
        return {"ok": False, "busy": True, "partial": bool(partial), "text": "", "error": str(body.get("error") or "转写忙碌")}

    text = str(body.get("text") or "").strip()
    latency_ms = int(round((time.monotonic() - t0) * 1000))
    if not text:
        if partial:
            return {
                "ok": True,
                "partial": True,
                "text": "",
                "duration_sec": body.get("duration_sec"),
                "latency_ms": int(body.get("latency_ms") or latency_ms),
            }
        return {"ok": False, "text": "", "error": "未听清有效语音内容，请按住空格重说"}

    out = {
        "ok": True,
        "text": text,
        "language": str(body.get("language") or ""),
        "duration_sec": body.get("duration_sec"),
        "latency_ms": int(body.get("latency_ms") or latency_ms),
        "model": str(body.get("model") or cfg["model"]),
        "hotwords_count": len(hotwords),
    }
    if partial:
        out["partial"] = True
    return out
