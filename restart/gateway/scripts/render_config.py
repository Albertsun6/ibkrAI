#!/usr/bin/env python3
"""把钥匙串里的用户名和密码填进 IBC 配置模板。

密码只从环境变量 IBC_RENDER_LOGIN_ID、IBC_RENDER_PASSWORD 读。
不接受命令行参数里的密码，标准输出也不打印密码。
生成文件权限 600。IBC 用 Java Properties（Latin-1）读这个文件。
"""

from __future__ import annotations

import argparse
import os
import re
import stat
import sys
from pathlib import Path

AUTO_RESTART_RE = re.compile(r"^(0[1-9]|1[0-2]):[0-5][0-9] [AP]M$")
COLD_RESTART_RE = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")


class RenderError(Exception):
    """渲染失败。异常文字里不放用户名或密码。"""


def escape_properties(value: str, label: str) -> str:
    """把值写成 Java Properties 能读回来的形式。label 只用来报错，不拼接原值。"""
    if any(ch in value for ch in ("\r", "\n", "\x00")):
        raise RenderError(f"{label}含有换行或空字符，IBC 的配置文件存不下")
    parts: list[str] = []
    for index, ch in enumerate(value):
        code = ord(ch)
        if code < 32 or code > 255:
            raise RenderError(f"{label}含有 IBC 配置文件无法原样保存的字符（IBC 按 Latin-1 读取）")
        if ch == "\\":
            parts.append("\\\\")
        elif ch == " " and value[:index].strip() == "":
            parts.append("\\ ")
        else:
            parts.append(ch)
    return "".join(parts)


def set_key(text: str, key: str, value: str) -> str:
    prefix = f"{key}="
    found = False
    out: list[str] = []
    for line in text.splitlines(keepends=True):
        newline = "\n" if line.endswith("\n") else ""
        raw = line[:-1] if newline else line
        left, sep, _right = raw.partition("=")
        if sep and left == key:
            if found:
                raise RenderError(f"模板里 {key} 出现了多次")
            out.append(f"{prefix}{value}{newline}")
            found = True
        else:
            out.append(line)
    if not found:
        raise RenderError(f"模板缺少 {key}")
    return "".join(out)


def _yes_no(value: str, label: str) -> str:
    text = value.strip().lower()
    if text not in {"yes", "no"}:
        raise RenderError(f"{label} 只能是 yes 或 no")
    return text


def _read_only(value: str) -> str:
    text = value.strip().lower()
    if text not in {"", "yes", "no"}:
        raise RenderError("IBC_READ_ONLY_API 只能是空、yes 或 no")
    return text


def render_text(
    template: str,
    *,
    login_id: str,
    password: str,
    api_port: int,
    trading_mode: str,
    read_only_api: str,
    auto_restart_time: str,
    cold_restart_time: str,
    relogin_after_2fa: str,
    two_fa_timeout: int,
    two_fa_exit_interval: int,
) -> str:
    if not login_id or not password:
        raise RenderError("用户名或密码是空的")
    if api_port < 1 or api_port > 65535:
        raise RenderError("API 端口不在 1 到 65535")
    mode = trading_mode.strip().lower()
    if mode not in {"live", "paper"}:
        raise RenderError("TradingMode 只能是 live 或 paper")
    if not AUTO_RESTART_RE.fullmatch(auto_restart_time.strip()):
        raise RenderError("自动重启时间必须是 HH:MM AM/PM，例如 12:15 PM")
    if not COLD_RESTART_RE.fullmatch(cold_restart_time.strip()):
        raise RenderError("周日冷重启时间必须是 24 小时制 HH:MM，例如 15:00")
    if two_fa_timeout < 1 or two_fa_exit_interval < 1:
        raise RenderError("2FA 等待秒数必须是正整数")

    text = template
    # 固定项不从外部随便改，避免把「接受任意连接」或「跳过 2FA」写进去。
    fixed = {
        "FIX": "no",
        "ReadOnlyLogin": "no",
        "ExitAfterSecondFactorAuthenticationTimeout": "no",
        "AutoLogoffTime": "",
        "AcceptIncomingConnectionAction": "reject",
        "TrustedTwsApiClientIPs": "",
        "OverrideTwsMasterClientID": "",
        "IbDir": "",
        "MinimizeMainWindow": "no",
        "ExistingSessionDetectedAction": "manual",
        "CommandServerPort": "0",
        "LogStructureWhen": "never",
        "AcceptNonBrokerageAccountWarning": "yes",
        "IbLoginId": escape_properties(login_id, "用户名"),
        "IbPassword": escape_properties(password, "密码"),
        "TradingMode": mode,
        "OverrideTwsApiPort": str(api_port),
        "ReadOnlyApi": _read_only(read_only_api),
        "ReloginAfterSecondFactorAuthenticationTimeout": _yes_no(relogin_after_2fa, "2FA 超时重试"),
        "SecondFactorAuthenticationTimeout": str(two_fa_timeout),
        "SecondFactorAuthenticationExitInterval": str(two_fa_exit_interval),
        "AutoRestartTime": auto_restart_time.strip(),
        "ColdRestartTime": cold_restart_time.strip(),
    }
    for key, value in fixed.items():
        text = set_key(text, key, value)
    text = drop_non_latin1_comments(text)
    _assert_safe(text)
    return text


def drop_non_latin1_comments(text: str) -> str:
    """生成给 IBC 的文件必须是 Latin-1。中文说明留在仓库模板里，不写进生成文件。"""
    kept: list[str] = []
    for line in text.splitlines():
        try:
            line.encode("latin-1")
        except UnicodeEncodeError:
            stripped = line.lstrip()
            if stripped.startswith("#") or stripped == "":
                continue
            raise RenderError("配置值含有 Latin-1 放不下的字符") from None
        kept.append(line)
    return "\n".join(kept) + "\n"


def _assert_safe(text: str) -> None:
    trusted = _value(text, "TrustedTwsApiClientIPs")
    if trusted != "":
        raise RenderError("TrustedTwsApiClientIPs 必须留空")
    if _value(text, "AcceptIncomingConnectionAction") != "reject":
        raise RenderError("AcceptIncomingConnectionAction 必须是 reject")
    if _value(text, "ReadOnlyLogin") != "no":
        raise RenderError("ReadOnlyLogin 必须是 no")
    if _value(text, "FIX") != "no":
        raise RenderError("FIX 必须是 no")


def _value(text: str, key: str) -> str:
    for raw in text.splitlines():
        left, sep, right = raw.partition("=")
        if sep and left == key:
            return right
    raise RenderError(f"渲染结果缺少 {key}")


def write_config(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    # os.open 的 mode 会被 umask 削弱，写完再 chmod。
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, text.encode("latin-1"))
    except UnicodeEncodeError as exc:
        raise RenderError("配置里有 Latin-1 放不下的字符") from exc
    finally:
        os.close(fd)
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode != 0o600:
        raise RenderError(f"配置文件权限是 {mode:o}，不是 600")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="渲染 IBC config.ini。密码走环境变量。")
    parser.add_argument("--template", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--api-port", required=True, type=int)
    parser.add_argument("--trading-mode", required=True)
    parser.add_argument("--read-only-api", default="")
    parser.add_argument("--auto-restart-time", required=True)
    parser.add_argument("--cold-restart-time", required=True)
    parser.add_argument("--relogin-after-2fa", required=True)
    parser.add_argument("--two-fa-timeout", required=True, type=int)
    parser.add_argument("--two-fa-exit-interval", required=True, type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    for arg in argv:
        if arg.startswith("--password") or arg.startswith("--login"):
            print("不要把用户名或密码放在命令行参数里。", file=sys.stderr)
            return 2
    args = build_parser().parse_args(argv)
    login_id = os.environ.get("IBC_RENDER_LOGIN_ID", "")
    password = os.environ.get("IBC_RENDER_PASSWORD", "")
    try:
        text = render_text(
            args.template.read_text(encoding="utf-8"),
            login_id=login_id,
            password=password,
            api_port=args.api_port,
            trading_mode=args.trading_mode,
            read_only_api=args.read_only_api,
            auto_restart_time=args.auto_restart_time,
            cold_restart_time=args.cold_restart_time,
            relogin_after_2fa=args.relogin_after_2fa,
            two_fa_timeout=args.two_fa_timeout,
            two_fa_exit_interval=args.two_fa_exit_interval,
        )
        write_config(args.output, text)
    except (OSError, RenderError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"已写入 {args.output}（权限 600）。密码没有打印。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
