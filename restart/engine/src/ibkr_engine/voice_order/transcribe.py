"""可选服务端音频转写兜底（Whisper 兼容 HTTP 接口）。

默认零配置时返回 fallback="web_speech"，由前端直接走浏览器原生流式语音识别。
"""

from __future__ import annotations

import os
from typing import Any


def transcribe_audio(audio_bytes: bytes, *, content_type: str = "audio/webm") -> dict[str, Any]:
    url = (os.environ.get("IBKR_ENGINE_STT_URL") or "").strip()
    key = (os.environ.get("IBKR_ENGINE_STT_API_KEY") or "").strip()
    if not url or not key:
        return {
            "ok": False,
            "fallback": "web_speech",
            "text": "",
            "message": "未配置服务端语音转写密钥，请使用浏览器麦克风识别或系统听写",
        }
    if not audio_bytes:
        return {"ok": False, "fallback": "web_speech", "text": "", "message": "录音为空"}
    try:
        import httpx

        ext = "wav" if "wav" in content_type else ("mp4" if "mp4" in content_type else "webm")
        model = (os.environ.get("IBKR_ENGINE_STT_MODEL") or "whisper-1").strip()
        resp = httpx.post(
            url,
            headers={"Authorization": f"Bearer {key}"},
            data={"model": model, "language": "zh"},
            files={"file": (f"voice.{ext}", audio_bytes, content_type)},
            timeout=15.0,
        )
        if resp.status_code != 200:
            return {"ok": False, "fallback": "web_speech", "text": "", "message": f"转写服务返回 {resp.status_code}"}
        body = resp.json()
        text = str(body.get("text") or "").strip()
        if not text:
            return {"ok": False, "fallback": "web_speech", "text": "", "message": "未听清语音内容"}
        return {"ok": True, "fallback": "", "text": text, "message": ""}
    except Exception:
        return {"ok": False, "fallback": "web_speech", "text": "", "message": "转写服务暂时不可用"}
