"""找新版本、下载、核对、解开。更新地址可配置，不依赖 git，也不写死任何仓库。

更新地址是一个网址，下面放着 latest.json 和它点名的安装包（build_mac_package.py 打出来的那几样）。
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tarfile
from typing import Any

import httpx

from ibkr_engine.packaged import Layout, PackagedError, package_info, valid_id

SOURCE_RE = re.compile(r"https://[^\s?#@]+/|http://127\.0\.0\.1:\d+/")
_FILE_RE = re.compile(r"hetian-[\w.\-]+\.tar\.gz")
MAX_SIZE = 500 * 1024 * 1024
_NETWORK = "连不上更新地址，请检查网络后再试。"


def arch() -> str:
    return "arm64" if platform.machine() == "arm64" else "x86_64"


def source_of(layout: Layout) -> str:
    """安装时指定的优先，其次是包里自带的。没有就是空。"""
    url = str(layout.settings().get("source") or package_info().get("source") or "")
    return url if SOURCE_RE.fullmatch(url) else ""


def _client(url: str, timeout: float) -> httpx.Client:
    # 外网照用系统代理；本机地址不能交给代理，否则代理会回 502。
    return httpx.Client(timeout=timeout, follow_redirects=True, trust_env=not url.startswith("http://127.0.0.1:"))


def _get(client: httpx.Client, url: str) -> httpx.Response:
    res = client.get(url)
    if res.url.scheme != "https" and res.url.host != "127.0.0.1":
        raise PackagedError("更新地址转到了不安全的网址，已停止。")
    res.raise_for_status()
    return res


def fetch_manifest(source: str) -> dict[str, Any]:
    """返回这台电脑能用的那一份：id / version / notes / file。"""
    try:
        with _client(source, 15) as client:
            raw = _get(client, source + "latest.json").json()
    except httpx.HTTPStatusError as exc:
        raise PackagedError("更新地址上还没有发布安装包。" if exc.response.status_code == 404 else _NETWORK) from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise PackagedError(_NETWORK) from exc
    item = (raw.get("files") or {}).get(arch()) if isinstance(raw, dict) else None
    good = (
        isinstance(item, dict) and valid_id(raw.get("id")) and raw["id"] == f"{raw.get('version')}-{raw.get('git_sha')}"
        and _FILE_RE.fullmatch(str(item.get("name"))) and re.fullmatch(r"[0-9a-f]{64}", str(item.get("sha256")))
        and isinstance(item.get("size"), int) and 0 < item["size"] <= MAX_SIZE
    )
    if not good:
        raise PackagedError("更新地址里没有这台电脑能用的版本。")
    notes = [str(n)[:300] for n in raw.get("notes") or []][:12]
    return {"id": raw["id"], "version": raw["version"], "git_sha": raw["git_sha"], "notes": notes, "file": item}


def download(source: str, item: dict[str, Any], folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(folder).free < item["size"] * 6:
        raise PackagedError("磁盘空间不够，请清理后再升级。")
    part = folder / (item["name"] + ".part")
    digest, size = hashlib.sha256(), 0
    try:
        with _client(source, 30) as client, client.stream("GET", source + item["name"]) as res, part.open("wb") as out:
            if res.url.scheme != "https" and res.url.host != "127.0.0.1":
                raise PackagedError("更新地址转到了不安全的网址，已停止。")
            res.raise_for_status()
            for chunk in res.iter_bytes(1 << 20):
                size += len(chunk)
                if size > item["size"]:
                    break
                digest.update(chunk)
                out.write(chunk)
    except httpx.HTTPError as exc:
        part.unlink(missing_ok=True)
        raise PackagedError(_NETWORK) from exc
    if size != item["size"] or digest.hexdigest() != item["sha256"]:
        part.unlink(missing_ok=True)
        raise PackagedError("下载的文件和发布的不一致，已删掉，没有升级。请再试一次。")
    dest = folder / item["name"]
    os.replace(part, dest)
    return dest


def unpack(layout: Layout, archive: Path, release: str) -> None:
    """解到临时文件夹，用它自己的 Python 自检通过，才放到 versions/<编号>。"""
    dest = layout.versions / release
    if dest.is_dir():
        shutil.rmtree(dest)
    staging = layout.versions / f".unpack-{release}"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    try:
        with tarfile.open(archive) as tar:
            tar.extractall(staging, filter="data")
        tree = staging / release
        proc = subprocess.run(
            [str(tree / "python" / "bin" / "python3"), "-I", "-m", "ibkr_engine.packaged.boot", "--check", release],
            capture_output=True, text=True, timeout=120, check=False,
        )
        if proc.returncode != 0:
            raise PackagedError("新版本在这台电脑上打不开，没有升级。")
        os.replace(tree, dest)
    except (tarfile.TarError, OSError, subprocess.TimeoutExpired) as exc:
        raise PackagedError("新版本解不开，没有升级。") from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)
