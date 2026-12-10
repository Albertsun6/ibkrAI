"""AI 副驾自然女声朗读合成器（首选 Gemini 3.8 Flash-Lite TTS `Aoede` 同源女声，失败回退 `edge-tts` 晓晓神经女声）。

安全与隐私红线：
1. 仅由已通过面板同源鉴权与 CSRF 校验的 `/api/ai/tts` 路由调用。
2. 当请求方声明纯离线模式（`allow_cloud=False`）时绝不发起任何外部网络请求，直接返回 `fallback="browser"`。
3. Gemini Interactions API 强制 `store=False`，不留存服务端历史；文本长度硬上限 360 字符。
"""

from __future__ import annotations

import asyncio
import base64
import io
import os
import re
import shutil
import tempfile
import wave
from collections import OrderedDict
from pathlib import Path
from typing import Any

import httpx

from ibkr_engine.gemini_live import _resolve_external_proxy, get_gemini_api_key

GEMINI_INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
GEMINI_TTS_MODELS: tuple[str, ...] = ("gemini-3.8-flash-lite-tts", "gemini-3.8-flash-tts")
DEFAULT_GEMINI_TTS_VOICE = "Aoede"
DEFAULT_EDGE_TTS_VOICE = "zh-CN-XiaoxiaoNeural"
MAX_TTS_CHARS = 360
_CACHE_MAX_ITEMS = 48
_CACHE_MAX_ITEM_BYTES = 1_500_000
_TTS_CACHE: OrderedDict[tuple[str, str], tuple[bytes, str, str, str]] = OrderedDict()

_CODE_FENCE_RE = re.compile(r"```[\s\S]*?```")
_INLINE_CODE_RE = re.compile(r"`[^`]+`")
_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
_MD_PREFIX_RE = re.compile(r"^[#>*\-\d.]+\s+", re.MULTILINE)
_EXEC_HASH_RE = re.compile(r"\b[0-9a-f]{6,}\.[0-9a-f]{6,}(?:\.\d+)*\b", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s+")
_SENT_SPLIT_RE = re.compile(r"(?<=[。！？!?；;\n])")


def clean_tts_text(raw_md: str, *, max_chars: int = MAX_TTS_CHARS) -> str:
    """将 Markdown 回复精简为自然流畅的口语播报摘要。"""
    clean = str(raw_md or "")
    clean = _CODE_FENCE_RE.sub("", clean)
    clean = _INLINE_CODE_RE.sub(lambda m: m.group(0).strip("`"), clean)
    clean = _BOLD_RE.sub(r"\1", clean)
    clean = _MD_PREFIX_RE.sub("", clean)
    clean = _EXEC_HASH_RE.sub("", clean)
    clean = _SPACE_RE.sub(" ", clean).strip()
    if not clean:
        return ""
    sentences = [s.strip() for s in _SENT_SPLIT_RE.split(clean) if s.strip()]
    picked = "".join(sentences[:3]).strip() if sentences else clean
    cap = max(20, min(int(max_chars or MAX_TTS_CHARS), MAX_TTS_CHARS))
    return picked[:cap].strip()


def _pcm16_to_wav(pcm: bytes, *, sample_rate: int = 24000, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return buf.getvalue()


def _extract_gemini_audio(body: dict[str, Any]) -> tuple[bytes, str] | None:
    steps = body.get("steps")
    if not isinstance(steps, list):
        return None
    picked_data = ""
    picked_mime = "audio/wav"
    for step in steps:
        if not isinstance(step, dict) or step.get("type") != "model_output":
            continue
        content = step.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if not isinstance(part, dict) or part.get("type") != "audio":
                continue
            b64 = str(part.get("data") or "").strip()
            if b64:
                picked_data = b64
                picked_mime = str(part.get("mime_type") or "audio/wav").strip() or "audio/wav"
    if not picked_data:
        return None
    try:
        raw = base64.b64decode(picked_data)
    except Exception:
        return None
    if not raw:
        return None
    low_mime = picked_mime.lower()
    if not raw.startswith(b"RIFF") and ("l16" in low_mime or "pcm" in low_mime):
        rate_m = re.search(r"rate=(\d+)", low_mime)
        rate = int(rate_m.group(1)) if rate_m else 24000
        return (_pcm16_to_wav(raw, sample_rate=rate), "audio/wav")
    return (raw, picked_mime.split(";", 1)[0].strip() or "audio/wav")


async def _try_gemini_tts(text: str, *, voice: str = DEFAULT_GEMINI_TTS_VOICE, timeout_sec: float = 10.0) -> dict[str, Any] | None:
    api_key = get_gemini_api_key()
    if not api_key:
        return None
    proxy_url = _resolve_external_proxy()
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    client_kw: dict[str, Any] = {"timeout": timeout_sec, "follow_redirects": False}
    if proxy_url:
        client_kw["proxy"] = proxy_url

    async with httpx.AsyncClient(**client_kw) as client:
        for model_name in GEMINI_TTS_MODELS:
            payload = {
                "model": model_name,
                "store": False,
                "input": [
                    {
                        "type": "user_input",
                        "content": [
                            {
                                "type": "text",
                                "text": text,
                                "annotations": [
                                    {
                                        "type": "speech_metadata",
                                        "style": "warm, clear, natural female assistant",
                                    }
                                ],
                            }
                        ],
                    }
                ],
                "response_format": {"type": "audio"},
                "generation_config": {"speech_config": [{"voice": voice}]},
            }
            try:
                resp = await client.post(GEMINI_INTERACTIONS_URL, headers=headers, json=payload)
            except Exception:
                return None
            if resp.status_code == 200:
                try:
                    data = resp.json()
                except Exception:
                    continue
                extracted = _extract_gemini_audio(data if isinstance(data, dict) else {})
                if extracted is not None:
                    audio_bytes, mime = extracted
                    return {
                        "ok": True,
                        "audio": audio_bytes,
                        "mime_type": mime,
                        "provider": model_name,
                        "voice": voice,
                    }
            elif resp.status_code not in {400, 404}:
                break
    return None


def _find_edge_tts_bin() -> str:
    found = shutil.which("edge-tts")
    if found:
        return found
    for cand in (
        str(Path.home() / ".local" / "bin" / "edge-tts"),
        "/opt/homebrew/bin/edge-tts",
        "/usr/local/bin/edge-tts",
    ):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return ""


async def _try_edge_tts(text: str, *, voice: str = DEFAULT_EDGE_TTS_VOICE, timeout_sec: float = 10.0) -> dict[str, Any] | None:
    bin_path = _find_edge_tts_bin()
    if not bin_path:
        return None
    tmp_path = ""
    try:
        fd, tmp_path = tempfile.mkstemp(prefix="ibkr_tts_", suffix=".mp3")
        os.close(fd)
        proc = await asyncio.create_subprocess_exec(
            bin_path,
            "--voice",
            voice,
            "--rate=+5%",
            "--text",
            text,
            "--write-media",
            tmp_path,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(proc.wait(), timeout=timeout_sec)
        except asyncio.TimeoutError:
            try:
                proc.kill()
            except Exception:
                pass
            return None
        if proc.returncode != 0 or not os.path.isfile(tmp_path):
            return None
        audio_bytes = Path(tmp_path).read_bytes()
        if not audio_bytes:
            return None
        return {
            "ok": True,
            "audio": audio_bytes,
            "mime_type": "audio/mpeg",
            "provider": "edge-tts",
            "voice": voice,
        }
    except Exception:
        return None
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def clear_tts_cache() -> None:
    _TTS_CACHE.clear()


async def synthesize_female_tts(
    raw_text: str,
    *,
    allow_cloud: bool = True,
    voice: str = DEFAULT_GEMINI_TTS_VOICE,
) -> dict[str, Any]:
    """合成自然女声语音：首选 Gemini Aoede，回退 edge-tts 晓晓；纯离线模式交由浏览器兜底。"""
    clean = clean_tts_text(raw_text)
    if not clean:
        return {"ok": False, "fallback": "browser", "error": "无可朗读文本"}
    if not allow_cloud:
        return {"ok": False, "fallback": "browser", "error": "本地离线模式不使用云端语音合成"}

    eff_voice = (voice or DEFAULT_GEMINI_TTS_VOICE).strip() or DEFAULT_GEMINI_TTS_VOICE
    cache_key = (eff_voice, clean)
    cached = _TTS_CACHE.get(cache_key)
    if cached is not None:
        _TTS_CACHE.move_to_end(cache_key)
        audio_bytes, mime, provider, used_voice = cached
        return {
            "ok": True,
            "audio": audio_bytes,
            "mime_type": mime,
            "provider": provider,
            "voice": used_voice,
            "cached": True,
        }

    res = await _try_gemini_tts(clean, voice=eff_voice)
    if res is None:
        res = await _try_edge_tts(clean, voice=DEFAULT_EDGE_TTS_VOICE)
    if res is None:
        return {"ok": False, "fallback": "browser", "error": "神经语音合成暂不可用"}

    audio_bytes = res["audio"]
    actual_voice = str(res.get("voice") or eff_voice).strip() or eff_voice
    if len(audio_bytes) <= _CACHE_MAX_ITEM_BYTES:
        # 仅按实际合成音色入缓存：主音色 Aoede 临时故障回退晓晓时，绝不污染 Aoede 主键
        write_key = (actual_voice, clean)
        _TTS_CACHE[write_key] = (audio_bytes, res["mime_type"], res["provider"], actual_voice)
        while len(_TTS_CACHE) > _CACHE_MAX_ITEMS:
            _TTS_CACHE.popitem(last=False)
    return res
