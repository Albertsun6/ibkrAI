"""首次配置向导里的旺财：把一句话（文字或录音）变成要填的框。只填，不保存（ADR-0038 5.6）。

模型的回答按白名单过一遍，认不出、被环境变量固定、超出范围的一律丢掉。
密钥、密码、推送地址不归它管：像密钥的话在发出去之前就拦下，也不记日志。
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from typing import Any
from zoneinfo import available_timezones

import httpx

from ibkr_engine import features, gemini_live
from ibkr_engine.local_stt import validate_audio_bytes
from ibkr_engine.setup_wizard import STEPS, SetupError, _locked

MODELS = ("gemini-4-hydrogen", "gemini-3.5-flash-lite")
_URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
_PORTS = {("ibgateway", "live"): 4001, ("ibgateway", "paper"): 4002, ("tws", "live"): 7496, ("tws", "paper"): 7497}
_MAX_TEXT = 400
_MAX_AUDIO_B64 = 2_800_000  # 2MB 录音
# 一长串没有空格的字母数字，或者网址：多半是把密钥贴错了地方。
_SECRET_LIKE = re.compile(r"[A-Za-z0-9_\-+/=.]{20,}|https?://", re.ASCII)

_PROMPT = """你是「旺财」，在帮用户第一次配置股票软件「合天」。合天通过本机的 IB Gateway 或 TWS 连接盈透证券。
只返回一个 JSON 对象，不要别的文字：
{"heard": 用户原话, "fill": {...}, "reply": 给用户的一句话}
fill 里只放用户这句话明确说了的，没说的不要写，不要猜。可用的键：
- terminal："ibgateway" 或 "tws"
- account："live"（实盘、真钱）或 "paper"（模拟盘）
- port：用户说出来的端口数字
- timezone：IANA 时区名。说城市就换成时区，例如 上海 → Asia/Shanghai
- features：{功能名: true 或 false}。功能名只能从下面的列表里选
- me：用户自己想叫的名字
- people：要一起分账的其他人的名字，数组
reply 用简体中文，一句话，不超过 60 个字。用户在提问就回答；说得不清楚就问一个问题；已经填好就留空字符串。
不要说「已保存」。不要索要密码、验证码、密钥，那些由用户自己输入。不要给投资建议。"""


def _user_part(cfg: Any, step: str, form: dict[str, Any]) -> str:
    now = {k: str(form.get(k) or "")[:60] for k in ("terminal", "port", "timezone")}
    names = [{"name": f["name"], "label": f["label"], "on": f["on"]} for f in features.public(cfg) if not f["locked"]]
    return json.dumps({"当前这一步": step, "现在的值": now, "功能列表": names}, ensure_ascii=False)


def clean(cfg: Any, raw: Any, form: dict[str, Any]) -> dict[str, Any]:
    """只留认得出、能改的。返回 {settings, features, me, people}。"""
    raw = raw if isinstance(raw, dict) else {}
    locked = _locked(cfg)
    settings: dict[str, Any] = {}
    terminal = raw.get("terminal") if raw.get("terminal") in ("ibgateway", "tws") else None
    if terminal and not locked["terminal"]:
        settings["terminal"] = terminal
    if not locked["port"]:
        port = str(raw.get("port") or "").strip()
        now = settings.get("terminal") or ("tws" if form.get("terminal") == "tws" else "ibgateway")
        if port.isascii() and port.isdigit() and 1024 <= int(port) <= 65535 and int(port) != cfg.panel_port:
            settings["port"] = int(port)
        elif raw.get("account") in ("live", "paper"):
            settings["port"] = _PORTS[now, raw["account"]]
    if raw.get("timezone") in available_timezones() and not locked["timezone"]:
        settings["timezone"] = raw["timezone"]
    asked = raw.get("features") if isinstance(raw.get("features"), dict) else {}
    can = {f["name"] for f in features.public(cfg) if not f["locked"]}
    people = raw.get("people") if isinstance(raw.get("people"), list) else []
    return {
        "settings": settings,
        "features": {k: v for k, v in asked.items() if k in can and isinstance(v, bool)},
        "me": _name(raw.get("me")),
        "people": list(dict.fromkeys(n for n in map(_name, people[:8]) if n)),
    }


def _name(value: Any) -> str:
    text = " ".join(value.split()) if isinstance(value, str) else ""
    return text if len(text) <= 20 and text.isprintable() else ""


def _parts(body: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    text = str(body.get("text") or "").strip()
    if text:
        if len(text) > _MAX_TEXT:
            raise SetupError("太长了，分几句说。")
        if _SECRET_LIKE.search(text):
            raise SetupError("这像是密钥或网址。请贴到上面的框里，不要发给我。")
        return text, [{"text": "用户说：" + text}]
    blob = str(body.get("audio") or "")
    if not blob or len(blob) > _MAX_AUDIO_B64:
        raise SetupError("没有听到内容，再说一次。" if not blob else "说得太长了，分几句说。")
    try:
        mime, _ = validate_audio_bytes(base64.b64decode(blob, validate=True), str(body.get("mime") or ""))
    except (binascii.Error, ValueError) as exc:
        raise SetupError("没有录到声音，再说一次。") from exc
    return "", [{"text": "用户的话在这段录音里："}, {"inlineData": {"mimeType": mime, "data": blob}}]


async def ask(engine: Any, body: dict[str, Any]) -> dict[str, Any]:
    text, said = _parts(body)
    form = body.get("form") if isinstance(body.get("form"), dict) else {}
    step = body.get("step") if body.get("step") in STEPS else STEPS[0]
    key = gemini_live.get_gemini_api_key()
    if not key:
        raise SetupError("先填好 Gemini 密钥，我才能帮忙。")
    out = await _call(key, [{"text": _user_part(engine.cfg, step, form)}, *said])
    heard = text or str(out.get("heard") or "").strip()[:_MAX_TEXT]
    return {"ok": True, "heard": heard, "fill": clean(engine.cfg, out.get("fill"), form), "reply": str(out.get("reply") or "").strip()[:200]}


async def _call(key: str, parts: list[dict[str, Any]]) -> dict[str, Any]:
    kw: dict[str, Any] = {"timeout": 20.0, "headers": {"x-goog-api-key": key}}
    proxy = gemini_live._resolve_external_proxy()
    if proxy:
        kw["proxy"] = proxy
    problem = "旺财没有回应，再试一次。"
    async with httpx.AsyncClient(**kw) as client:
        for model in MODELS:
            body = {
                "systemInstruction": {"parts": [{"text": _PROMPT}]},
                "contents": [{"role": "user", "parts": parts}],
                "generationConfig": {
                    "temperature": 0.0, "maxOutputTokens": 1024, "responseMimeType": "application/json",
                    "thinkingConfig": {"thinkingLevel": gemini_live._THINKING_LEVEL_BY_MODEL[model]},
                },
            }
            try:
                resp = await client.post(_URL.format(model), json=body)
            except httpx.HTTPError:
                problem = "连不上 Gemini，检查一下网络。"
                continue
            if resp.status_code in (400, 401, 403):
                raise SetupError("Gemini 不接受这个密钥，请重新复制一次。" if resp.status_code != 400 or "API key" in resp.text else problem)
            if resp.status_code == 429:
                problem = "Gemini 说用得太多了，等一会儿再试。"
                continue
            if resp.status_code != 200:
                continue
            try:
                found = resp.json()["candidates"][0]["content"]["parts"]
                out = json.loads("".join(str(p.get("text") or "") for p in found if not p.get("thought")))
            except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                continue
            if isinstance(out, dict):
                return out
    raise SetupError(problem)
