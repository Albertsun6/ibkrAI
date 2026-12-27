"""安装的后半段：install.sh 把程序解开并核对好以后，用新版本自己的 Python 调它。

第一次装：选端口、设开机自启动、启动、打开浏览器。已经装过：交给 boot.py 走「备份 → 试运行 → 不行就退回」。
每一步都可以重来，中途断了再跑一遍就行。
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from typing import Any
import urllib.request

from ibkr_engine.atomic_json import atomic_write_json
from ibkr_engine.packaged import DEFAULT_PORT, Layout, PackagedError, boot, package_info, package_root, version_key
from ibkr_engine.packaged.release import SOURCE_RE
from ibkr_engine.packaged.service import service_for

RUN_SH = """#!/bin/sh
# 开机自启动调用这个文件。程序在哪个版本，看旁边的 current。
here=$(cd "$(dirname "$0")" && pwd) || exit 1
HETIAN_BASE=$(dirname "$here")
export HETIAN_BASE
exec "$here/versions/$(cat "$here/current")/python/bin/python3" -I -m ibkr_engine.packaged.boot
"""
STEADY_FOR = 4.0
PORTS = range(DEFAULT_PORT, DEFAULT_PORT + 20)


def say(text: str) -> None:
    print(text, flush=True)


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(1)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def choose_port(preferred: int) -> int:
    """优先用原来的；被别的程序占着就往后找一个空的，并告诉使用者。"""
    for port in [preferred, *PORTS]:
        if port_free(port):
            if port != preferred:
                say(f"  端口 {preferred} 被别的程序占着，这次改用 {port}，不影响使用。")
            return port
    raise PackagedError(f"{PORTS.start} 到 {PORTS.stop - 1} 的端口都被占着。请重启电脑后再装一次。")


def _health(port: int) -> dict[str, Any]:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/healthz", timeout=2) as res:
            raw = json.load(res)
            return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def _wait(layout: Layout, release: str, upgrading: bool) -> None:
    """等它真的能用。升级要等试运行结束，失败时会退回旧版本，也算有结果。"""
    deadline = time.monotonic() + (boot.HEALTHY_WITHIN * 2 + 60 if upgrading else 90)
    boot_id, since = "", 0.0
    while time.monotonic() < deadline:
        seen = _health(layout.port())
        if layout.pending() is not None or not seen.get("version"):
            boot_id = ""
        elif seen.get("boot_id") != boot_id:
            boot_id, since = str(seen.get("boot_id")), time.monotonic()
        elif time.monotonic() - since >= STEADY_FOR:
            # 刚启动时认出账户种类会自己重启一次，稳住几秒再请使用者打开。
            if f"{seen['version']}-{seen.get('git_sha')}" == release:
                return
            if upgrading:
                raise PackagedError(f"新版本没能正常启动，已经自动退回原来的版本，数据没有变。\n{_receipt_reason(layout)}")
        time.sleep(0.5)
    raise PackagedError(f"合天装好了，但一直没有启动起来。请再双击一次安装；还是不行，把这个文件发给给你安装包的人：\n{layout.logs / 'service.log'}")


def _receipt_reason(layout: Layout) -> str:
    try:
        return "原因：" + str(json.loads(layout.receipt_path.read_text("utf-8"))["reason"])
    except (OSError, ValueError, KeyError):
        return ""


def activate(layout: Layout, source: str = "", *, open_browser: bool = True) -> None:
    release = package_info()["id"]
    service = service_for(layout)
    old = layout.current()
    if old and not layout.python(old).exists():
        old = ""  # 程序文件夹被删过一部分，当作重新装；数据还在 data/
    if old and version_key(old) > version_key(release):
        raise PackagedError(f"这台电脑上已经是更新的版本 {old.split('-')[0]}，不用再装这个。")
    if old:
        say("· 已经装过，数据和设置都会保留")
    service.stop()
    with layout.run_lock():
        boot.settle_interrupted(layout)
    old = old and layout.current()
    upgrading = bool(old) and old != release
    layout.logs.mkdir(parents=True, exist_ok=True)
    os.chmod(layout.base, 0o700)
    saved = layout.settings()
    port = choose_port(int(saved.get("port") or DEFAULT_PORT))
    atomic_write_json(layout.install_path, {"port": port, "source": source or str(saved.get("source") or "")})
    (layout.program / "run.sh").write_text(RUN_SH, encoding="utf-8")
    shutil.copyfile(package_root() / "uninstall.sh", layout.base / "uninstall.sh")
    if upgrading:
        boot.request_upgrade(layout, release)
    else:
        layout.set_current(release)
    say("· 正在升级：先备份，再换上新版本，约一分钟" if upgrading else "· 正在启动")
    service.start()
    _wait(layout, release, upgrading)
    url = f"http://127.0.0.1:{port}/"
    say(f"\n{'升级' if upgrading else '安装'}好了。合天的地址是 {url}\n以后开机登录后它会自动运行，用浏览器打开这个地址就行，建议加到书签。")
    if open_browser:
        subprocess.run(["open", url], check=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="合天安装（由 install.sh 调用）")
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--source", default="")
    args = parser.parse_args(argv)
    if args.source and not SOURCE_RE.fullmatch(args.source):
        parser.error("更新地址要以 https:// 开头、以 / 结尾")
    try:
        activate(Layout(args.base), args.source)
    except PackagedError as exc:
        say(f"\n没有装成：{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
