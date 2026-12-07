"""桌面面板按资料代际保存可迁移的展示偏好。"""

import json
import re
import secrets

from fastapi import HTTPException

from ibkr_engine.atomic_json import atomic_write_json


def _text(value):
    return isinstance(value, str) and len(value) <= 128 and not re.search(r"[<>\x00-\x1f]", value)


def _symbol(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[\w.^:/=+ -]{1,40}", value, re.ASCII))


def _array(value, test, limit):
    return isinstance(value, list) and len(value) <= limit and all(test(item) for item in value)


def _mapping(value, checks):
    return isinstance(value, dict) and all(k in checks and checks[k](v) for k, v in value.items())


def _between(value, low, high):
    return type(value) is int and low <= value <= high


def _bounds(value):
    return _array(value, _text, 2) and len(value) == 2


_RANGES = {name: _bounds for name in ("cap", "pe", "dy", "adr20", "ivr", "spread", "rs", "liq")}
_CRITERIA = {**_RANGES, "sectors": lambda v: _array(v, _text, 256), "up": lambda v: type(v) is bool}
_SORT = {"key": _text, "k": _text, "dir": lambda v: _between(v, -1, 1), "mode": lambda v: v in ("abs", "val")}
_SCREEN = {
    **_CRITERIA, "preset": lambda v: v is None or _between(v, 0, 4096), "cg": _text,
    "sort": lambda v: _mapping(v, _SORT), "page": lambda v: _between(v, 0, 100000),
    "mine": lambda v: _array(v, lambda saved: _mapping(saved, {**_CRITERIA, "n": _text}), 256),
}
_KEYS = {
    "desk.watch": lambda v: _array(v, _symbol, 4096),
    "desk.recent": lambda v: _array(v, _symbol, 30),
    "desk.gCells": lambda v: _array(v, lambda s: s is None or _symbol(s), 9),
    "desk.gLay": lambda v: type(v) is int and v in (1, 2, 4, 6, 9),
    "desk.gSrc": _text,
    "desk.gPeriod": lambda v: v in ("day", "week", "month", "quarter", "year", "1min", "5min", "15min", "30min", "60min"),
    "desk.view": lambda v: v in ("list", "grid"),
    "desk.filters": lambda v: _mapping(v, {k: _text for k in ("pctMin", "pctMax", "priceMin", "priceMax", "volMin")}),
    "desk.scr": lambda v: _mapping(v, _SCREEN),
    **{key: lambda v: type(v) is bool for key in ("desk.sideHidden", "desk.navCollapsed", "desk.stockSimple", "desk.bookOpen")},
    **{key: lambda v: _between(v, 1, 8192) for key in ("desk.detailW", "desk.stockDetailW", "desk.bookW")},
}


def validated_preferences(value: dict) -> dict:
    if not _mapping(value, _KEYS) or len(json.dumps(value, ensure_ascii=False).encode()) > 64 * 1024:
        raise ValueError("桌面偏好格式无效或超过上限")
    return value


def register_desktop_prefs(app, state, *, watchlist_add=None):
    scope = secrets.token_urlsafe(24)
    directory = state.data_dir
    bound = bool(state.profile_id) and not getattr(state, "recovery_problem", "")
    path = directory / "desktop_prefs.json"

    def active():
        return bound and not state.restart and directory == state.data_dir

    def check_scope(body):
        if not active() or body.get("scope") != scope:
            raise HTTPException(409, "账户资料已切换，请刷新页面")

    def read():
        if path.is_symlink():
            raise ValueError("偏好文件不能是符号链接")
        if not path.exists():
            return {}
        if path.stat().st_size > 256 * 1024:
            raise ValueError("偏好文件过大")
        return validated_preferences(json.loads(path.read_text(encoding="utf-8")))

    def boot():
        data = {"scope": "", "keys": list(_KEYS), "values": {}}
        if active():
            try:
                # 文件以原子替换发布。读取无需等待正在上传的备份，发布前再核对代际。
                values = read()
                if active():
                    data.update(scope=scope, values=values)
            except (ValueError, OSError, RecursionError):
                data["error"] = "桌面偏好文件无法读取。请检查该资料或从备份恢复。"
        return data

    @app.post("/desktop/preferences")
    def save(body: dict):
        with state.lock:
            check_scope(body)
            try:
                patch = validated_preferences(body.get("values"))
                prefs = read()
                prefs.update(patch)
                atomic_write_json(path, validated_preferences(prefs), fsync=True)
            except (ValueError, OSError, RecursionError):
                raise HTTPException(400, "桌面偏好无法保存，请检查设置或本地资料") from None
            return {"ok": True}

    if watchlist_add is not None:
        @app.post("/desktop/preferences/watchlist")
        def add_watch(body: dict):
            with state.lock:
                check_scope(body)
                symbol = body.get("symbol")
                if not _symbol(symbol):
                    raise HTTPException(400, "股票代码无效")
                return watchlist_add(symbol)

    return boot
