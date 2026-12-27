"""个人目录：把属于使用者本人的设置和名单，与程序自带的中性默认值分开（ADR-0037）。

- 程序默认：``restart/engine/defaults/``，随升级更新，不放任何人的内容。
- 个人目录：``<数据目录>/user/``，不进 git，升级不碰。实盘、模拟盘各用各的数据目录，互不影响。
- 优先级：环境变量 > 个人目录 > 程序默认。

拆分前的安装把个人内容放在 ``restart/engine/config/``。首次启动时复制进个人目录：
只补缺的文件，不覆盖、不删除、不改原文件，所以退回旧版本时旧文件仍在原处。
"""

from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

from ibkr_engine.atomic_json import atomic_update_json, atomic_write_json, read_json_safe

ENGINE_ROOT = Path(__file__).resolve().parents[2]
DEFAULTS_DIR = ENGINE_ROOT / "defaults"
LEGACY_CONFIG_DIR = ENGINE_ROOT / "config"
DEFAULT_ENGINE_YAML = DEFAULTS_DIR / "engine.yaml"
USER_DIR_NAME = "user"
LAYOUT_FILE = ".layout.json"
LIVE_VIEW_FILE = ".live_view.json"
LAYOUT_VERSION = 1
USER_YAML_HEADER = "# 个人设置：只写和程序默认不同的项。升级不会改这个文件。\n"

PERSONAL_FILES = ("order_rules.yaml", "stock_picks.json", "stock_dossiers.json", "watchlist_panel.json")
# 旧 engine.yaml 里指向 config/ 的路径。文件搬走后不再需要，不带进个人设置。
_LEGACY_PATH_KEYS = {
    "strategy_yaml": "config/order_rules.yaml",
    "company_names_zh": "config/company_names_zh.yaml",
    "stock_picks_json": "config/stock_picks.json",
    "universe_largecap_json": "config/universe_largecap_hv.json",
    "watchlist_panel": "config/watchlist_panel.json",
}


class PersonalDirError(RuntimeError):
    pass


def user_dir(data_dir: Path | str) -> Path:
    return Path(data_dir) / USER_DIR_NAME


def content_path(data_dir: Path | str, name: str) -> Path:
    """个人目录里有就用个人的，没有就用程序自带的。"""
    mine = user_dir(data_dir) / name
    return mine if mine.is_file() else DEFAULTS_DIR / name


def editable_path(name: str) -> Path:
    """脚本读写名单的默认位置：面板启动过就用个人目录，否则用仓库里的旧位置。"""
    home = user_dir(os.environ.get("IBKR_ENGINE_DATA_DIR") or (ENGINE_ROOT / "data"))
    return home / name if home.is_dir() else LEGACY_CONFIG_DIR / name


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(loaded, dict):
        raise PersonalDirError(f"配置文件不是映射：{path}")
    return loaded


def merge_settings(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = merge_settings(out[key], value)
        else:
            out[key] = value
    return out


def read_engine_settings(config_path: Path | str | None, data_dir: Path | str | None) -> dict[str, Any]:
    """程序默认叠加个人设置。用 --config 指定别的文件时，那份就是完整配置，不再叠加。"""
    path = Path(config_path) if config_path else DEFAULT_ENGINE_YAML
    base = _read_yaml(path)
    if data_dir is None or path.resolve() != DEFAULT_ENGINE_YAML.resolve():
        return base
    return merge_settings(base, _read_yaml(user_dir(data_dir) / "engine.yaml"))


def _diff_settings(base: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    """old 相对 base 的差异。old 里没有的项写成 null，读取时等同没写。"""
    out: dict[str, Any] = {}
    for key in [*old, *(k for k in base if k not in old)]:
        if key not in old:
            out[key] = None
        elif isinstance(old[key], dict) and isinstance(base.get(key), dict):
            sub = _diff_settings(base[key], old[key])
            if sub:
                out[key] = sub
        elif key not in base or old[key] != base[key]:
            out[key] = old[key]
    return out


def legacy_settings_overlay(legacy_yaml: Path) -> dict[str, Any]:
    old = _read_yaml(legacy_yaml)
    section = old.get("engine")
    if isinstance(section, dict):
        old["engine"] = {k: v for k, v in section.items() if _LEGACY_PATH_KEYS.get(k) != v}
    return _diff_settings(_read_yaml(DEFAULT_ENGINE_YAML), old)


def _write_text_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def prepare_personal_dir(data_dir: Path | str, *, legacy_dir: Path | None = None) -> str:
    """启动前调用一次。返回 ready（早已就绪）/ fresh（全新安装）/ migrated（已接管旧设置）。

    判据：``.layout.json`` 总在建库之前写下。所以有库却没有它，就是拆分前的老安装。
    老安装的旧配置读不到时抛错、不启动：绝不拿中性默认顶替使用者原来的账户模式和名单。
    """
    data = Path(data_dir)
    home = user_dir(data)
    layout = home / LAYOUT_FILE
    if layout.is_file():
        return "ready"
    db = data / "engine.db"
    is_legacy = db.is_file() and db.stat().st_size > 0
    home.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    if is_legacy:
        source = Path(legacy_dir) if legacy_dir else LEGACY_CONFIG_DIR
        old_yaml = source / "engine.yaml"
        if not old_yaml.is_file():
            raise PersonalDirError(
                f"检测到旧版本的数据，但找不到原来的设置 {old_yaml}。为避免账户模式和名单被默认值顶替，已停止启动。"
                f"请把原来的 engine.yaml 放到 {home}，再新建 {layout}（内容写 {{}}）后重试。"
            )
        target = home / "engine.yaml"
        if not target.exists():
            overlay = legacy_settings_overlay(old_yaml)
            text = USER_YAML_HEADER
            if overlay:
                text += yaml.safe_dump(overlay, allow_unicode=True, sort_keys=False)
            _write_text_atomic(target, text)
            copied.append("engine.yaml")
        for name in PERSONAL_FILES:
            src, dst = source / name, home / name
            if src.is_file() and not dst.exists():
                tmp = dst.with_name(f".{name}.tmp-{os.getpid()}")
                shutil.copy2(src, tmp)
                os.replace(tmp, dst)
                copied.append(name)
    mark: dict[str, Any] = {
        "version": LAYOUT_VERSION,
        "origin": "migrated" if is_legacy else "fresh",
        "files": copied,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if not is_legacy:
        mark["setup"] = {"status": "pending", "step": ""}
    atomic_write_json(layout, mark)
    return "migrated" if is_legacy else "fresh"


def setup_state(data_dir: Path | str) -> dict[str, Any] | None:
    """首次配置向导的进度（ADR-0038）。只有新装时才写下这项；没有就是老安装，不弹向导。"""
    mark = read_json_safe(user_dir(data_dir) / LAYOUT_FILE, {})
    state = mark.get("setup") if isinstance(mark, dict) else None
    return dict(state) if isinstance(state, dict) else None


def save_setup_state(data_dir: Path | str, *, step: str | None = None, status: str | None = None) -> None:
    """老安装没有这项，不写，文件保持原样。"""
    if setup_state(data_dir) is None:
        return

    def _update(mark: Any) -> Any:
        state = dict(mark["setup"])
        if step is not None:
            state["step"] = step
        if status is not None:
            state["status"] = status
        return {**mark, "setup": state}

    atomic_update_json(user_dir(data_dir) / LAYOUT_FILE, _update, default={})


def live_view_confirmed(data_dir: Path | str) -> bool:
    """本人在网页里手动确认过「实盘只看」。和 engine.yaml 分开存，只改其中一处不算数。"""
    mark = read_json_safe(user_dir(data_dir) / LIVE_VIEW_FILE, {})
    return isinstance(mark, dict) and mark.get("live_view") is True


def set_live_view_confirmed(data_dir: Path | str, confirmed: bool) -> None:
    path = user_dir(data_dir) / LIVE_VIEW_FILE
    if confirmed:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(
            path, {"live_view": True, "confirmed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        )
    else:
        path.unlink(missing_ok=True)


def read_user_settings(data_dir: Path | str) -> dict[str, Any]:
    return _read_yaml(user_dir(data_dir) / "engine.yaml")


def write_user_settings(data_dir: Path | str, settings: dict[str, Any]) -> bool:
    """写个人设置。内容没变就不碰文件；变了先留一份 engine.yaml.bak（重写会丢掉手写的注释）。"""
    path = user_dir(data_dir) / "engine.yaml"
    if path.is_file():
        if _read_yaml(path) == settings:
            return False
        shutil.copy2(path, path.with_name("engine.yaml.bak"))
    elif not settings:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    body = yaml.safe_dump(settings, allow_unicode=True, sort_keys=False) if settings else ""
    _write_text_atomic(path, USER_YAML_HEADER + body)
    return True


def system_timezone_name() -> str:
    """本机时区名。取不到名字时用整点偏移的 Etc/GMT±N，再不行用 UTC。"""
    env = (os.environ.get("TZ") or "").strip().lstrip(":")
    try:
        if env:
            return ZoneInfo(env).key
    except (ValueError, ZoneInfoNotFoundError):
        pass
    try:
        real = os.path.realpath("/etc/localtime")
        if "zoneinfo/" in real:
            return real.split("zoneinfo/", 1)[1]
    except OSError:
        pass
    offset = datetime.now().astimezone().utcoffset()
    hours = (offset.total_seconds() / 3600) if offset else 0
    if hours and hours == int(hours):
        return f"Etc/GMT{-int(hours):+d}"
    return "UTC"
