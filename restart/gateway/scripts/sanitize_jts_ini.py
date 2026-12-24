#!/usr/bin/env python3
"""启动 IB Gateway 前自愈校准 jts.ini：英文界面与清除内置代理。

纯标准库实现，严禁向 stdout/stderr 打印任何原始配置键值。
仅在目标文件存在且确实发生变更时，先生成权限 600 的 .bak 备份再原子覆写。
"""

from __future__ import annotations

import argparse
import os
import stat
import sys
import tempfile
from pathlib import Path

PROXY_KEYS = {"httpproxyhost", "httpproxyport"}


def _yes_no(value: str, label: str) -> bool:
    text = value.strip().lower()
    if text not in {"yes", "no"}:
        raise ValueError(f"{label} 只能是 yes 或 no")
    return text == "yes"


def _split_line(raw: str) -> tuple[str, str]:
    if raw.endswith("\r\n"):
        return raw[:-2], "\r\n"
    if raw.endswith("\n"):
        return raw[:-1], "\n"
    return raw, ""


def _default_eol(raw_text: str) -> str:
    return "\r\n" if "\r\n" in raw_text else "\n"


def sanitize_jts_ini_text(
    raw_text: str,
    *,
    enforce_english: bool,
    clear_proxy: bool,
) -> tuple[str, bool, list[str]]:
    """按 section 校准 jts.ini，保留注释、空行、键顺序与换行风格。"""
    if not enforce_english and not clear_proxy:
        return raw_text, False, []

    lines = raw_text.splitlines(keepends=True)
    eol = _default_eol(raw_text)
    out: list[str] = []
    actions: list[str] = []
    changed = False

    section = ""
    logon_found = False
    logon_has_locale = False
    locale_updated = False
    proxy_removed = False
    in_logon_last_content_idx: int | None = None

    def _maybe_insert_locale() -> None:
        nonlocal changed, logon_has_locale, in_logon_last_content_idx
        if enforce_english and section == "logon" and logon_found and not logon_has_locale:
            insert_at = (
                in_logon_last_content_idx + 1
                if in_logon_last_content_idx is not None
                else len(out)
            )
            if insert_at > 0 and out[insert_at - 1] and not out[insert_at - 1].endswith(("\n", "\r\n")):
                out[insert_at - 1] += eol
            out.insert(insert_at, f"Locale=en{eol}")
            logon_has_locale = True
            changed = True
            actions.append("补齐英文界面 Locale=en")
        in_logon_last_content_idx = None

    for raw in lines:
        content, line_eol = _split_line(raw)
        stripped = content.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            _maybe_insert_locale()
            section = stripped[1:-1].strip().lower()
            if section == "logon":
                logon_found = True
                in_logon_last_content_idx = len(out)
            out.append(raw)
            continue

        if section == "logon" and enforce_english:
            if stripped and not stripped.startswith(("#", ";")):
                left, sep, right = content.partition("=")
                if sep and left.strip().lower() == "locale":
                    logon_has_locale = True
                    if right.strip() != "en":
                        out.append(f"{left}=en{line_eol}")
                        changed = True
                        locale_updated = True
                    else:
                        out.append(raw)
                    in_logon_last_content_idx = len(out) - 1
                    continue
                in_logon_last_content_idx = len(out)
            out.append(raw)
            continue

        if section == "communication" and clear_proxy:
            if stripped and not stripped.startswith(("#", ";")):
                left, sep, _right = content.partition("=")
                if sep and left.strip().lower() in PROXY_KEYS:
                    changed = True
                    proxy_removed = True
                    continue
            out.append(raw)
            continue

        out.append(raw)

    _maybe_insert_locale()

    if locale_updated:
        actions.append("切换界面语言为英文")
    if proxy_removed:
        actions.append("清除内置代理键")

    return "".join(out), changed, actions


def _write_backup(bak_path: Path, data: bytes) -> None:
    fd = os.open(bak_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)
    os.chmod(bak_path, stat.S_IRUSR | stat.S_IWUSR)


def _atomic_write(target: Path, data: bytes, orig_mode: int) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=".jts_ini_", dir=target.parent)
    tmp_path = Path(tmp_name)
    try:
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
        os.chmod(tmp_path, orig_mode)
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def sanitize_file(path: Path, *, enforce_english: bool, clear_proxy: bool) -> list[str]:
    if not path.is_file():
        return []
    orig_bytes = path.read_bytes()
    orig_mode = stat.S_IMODE(path.stat().st_mode)
    raw_text = orig_bytes.decode("utf-8", errors="surrogateescape")
    new_text, changed, actions = sanitize_jts_ini_text(
        raw_text,
        enforce_english=enforce_english,
        clear_proxy=clear_proxy,
    )
    if not changed:
        return []
    bak_path = path.with_name(path.name + ".bak")
    _write_backup(bak_path, orig_bytes)
    _atomic_write(path, new_text.encode("utf-8", errors="surrogateescape"), orig_mode)
    return actions


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="安全校准 jts.ini（不打印原始配置值）。")
    parser.add_argument("--jts-ini", required=True, type=Path)
    parser.add_argument("--enforce-english", default="yes")
    parser.add_argument("--clear-proxy", default="yes")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        enforce_english = _yes_no(args.enforce_english, "--enforce-english")
        clear_proxy = _yes_no(args.clear_proxy, "--clear-proxy")
        actions = sanitize_file(
            args.jts_ini,
            enforce_english=enforce_english,
            clear_proxy=clear_proxy,
        )
    except (OSError, ValueError) as exc:
        print(f"校准 jts.ini 失败：{type(exc).__name__}", file=sys.stderr)
        return 1
    if actions:
        print(f"已校准 jts.ini：{'、'.join(actions)}（已备份为 .bak，权限 600）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
