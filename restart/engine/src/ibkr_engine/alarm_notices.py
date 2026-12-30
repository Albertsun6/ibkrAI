"""面板告警消息。和成交消息进同一个右上角列表。

关掉一条之后，同一轮不再弹。条件先结束、之后又发生，才算新的一轮。
354（没有实时行情、改延时）是提示，不是告警。
1100 在 1101/1102 恢复时由会话清掉，这里只负责记住有没有被关掉。
"""

from __future__ import annotations

from typing import Any

HINT_KEYS = frozenset({"delayed-354"})
HINT_CODES = frozenset({354})
SEVERE_CODES = frozenset({1100})

SEVERITY_ZH = {"yellow": "黄", "orange": "橙", "red": "红"}


def alarm_kind(alarm: dict) -> str:
    kind = str(alarm.get("kind") or "")
    if kind in {"hint", "severe", "alarm"}:
        return kind
    key = str(alarm.get("key") or "")
    code = alarm.get("code")
    try:
        code_i = int(code) if code is not None and code != "" else None
    except (TypeError, ValueError):
        code_i = None
    if key in HINT_KEYS or code_i in HINT_CODES:
        return "hint"
    if key in {"err-1100", "connection:down"} or (key or "").startswith("margin:") or code_i in SEVERE_CODES:
        return "severe"
    return "alarm"


def panel_alarm_items(
    broker_alarms: list,
    *,
    connected: bool,
    saw_connection: bool,
    severity: str,
    cushion: float | None,
    phrase: str,
) -> list[dict[str, Any]]:
    """这一轮要挂在消息列表上的告警。保证金和断线是严重项。"""
    items: list[dict[str, Any]] = []
    for alarm in broker_alarms or []:
        if not isinstance(alarm, dict):
            continue
        key = str(alarm.get("key") or "")
        if not key:
            continue
        code = alarm.get("code")
        try:
            code_i = int(code) if code is not None and code != "" else 0
        except (TypeError, ValueError):
            code_i = 0
        items.append(
            {
                "key": key,
                "message": str(alarm.get("message") or ""),
                "code": code_i,
                "kind": alarm_kind(alarm),
            }
        )
    if saw_connection and not connected:
        items.append(
            {
                "key": "connection:down",
                "message": "未连接。行情和账户数字可能停在断开前。",
                "code": 0,
                "kind": "severe",
            }
        )
    if severity in {"yellow", "orange", "red"}:
        if cushion is None:
            cush = "—"
        else:
            cush = f"{float(cushion) * 100:.2f}%"
        items.append(
            {
                "key": f"margin:{severity}",
                "message": f"保证金警示：{SEVERITY_ZH[severity]}。缓冲 {cush}。{phrase}",
                "code": 0,
                "kind": "severe",
            }
        )
    return items


def alarm_message_id(key: str, occurrence: int) -> str:
    return f"alarm:{key}:{int(occurrence)}"


def parse_alarm_message_id(notice_id: str) -> tuple[str, int] | None:
    text = str(notice_id or "")
    if not text.startswith("alarm:"):
        return None
    body = text[len("alarm:") :]
    key, sep, occ = body.rpartition(":")
    if not sep or not key:
        return None
    try:
        return key, int(occ)
    except ValueError:
        return None


def alarm_message_view(row: Any) -> dict[str, Any]:
    occurrence = int(row["occurrence"])
    key = str(row["alarm_key"])
    kind = str(row["kind"] or "alarm")
    active = bool(row["active"])
    severe = kind == "severe"
    return {
        "id": alarm_message_id(key, occurrence),
        "kind": "hint" if kind == "hint" else "alarm",
        "text": str(row["message"] or ""),
        "message": str(row["message"] or ""),
        "read": bool(row["read_at"]),
        "pinned": severe and active,
        "severe": severe,
        "hint": kind == "hint",
        "active": active,
        "symbol": "",
        "side_zh": "",
        "qty_text": "",
        "price_text": "",
        "time_hkt": "",
        "source_zh": "",
        "commission": None,
    }
