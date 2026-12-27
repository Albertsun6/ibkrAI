"""安装包装出来的合天（ADR-0040）：目录布局和「现在是不是安装版」。

从 git 仓库运行的老安装不走这里：只有启动脚本 run.sh 设了 HETIAN_BASE 才算安装版。

    <base>/                     Mac 上是 ~/Library/Application Support/Hetian
      program/                  程序。卸载时整个删掉
        current                 正在用的版本编号（一行字）
        versions/<编号>/        每个版本一个文件夹，自带 Python 和依赖
        install.json            端口、更新地址
        pending.json            有升级或恢复要做时才有，见 boot.py
        receipt.json            上一次升级或恢复的结果
        run.sh                  开机自启动调用它
      data/                     账本和个人设置。升级、重装、卸载都不删
      backups/                  备份
      logs/
"""

from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
from typing import Any, Iterator

from ibkr_engine.atomic_json import atomic_write_json, read_json_safe

BASE_ENV = "HETIAN_BASE"
TRIAL_ENV = "HETIAN_TRIAL"
KEYCHAIN_PREFIX = "hetian"
DEFAULT_PORT = 8787
RESTART_CODE = 75  # 引擎用这个退出码说「请把我重新启动」
_RELEASE_ID = re.compile(r"\d+\.\d+\.\d+-[0-9a-f]{7}")


class PackagedError(RuntimeError):
    """给使用者看的大白话错误。"""


def active() -> bool:
    return bool(os.environ.get(BASE_ENV))


def package_root() -> Path:
    """这份代码所在的版本文件夹。"""
    return Path(__file__).resolve().parents[5]


def package_info(root: Path | None = None) -> dict[str, Any]:
    info = read_json_safe((root or package_root()) / "package.json", {})
    if not isinstance(info, dict) or not valid_id(info.get("id")):
        raise PackagedError("安装包不完整，请重新下载安装包。")
    return info


def valid_id(value: Any) -> bool:
    return isinstance(value, str) and _RELEASE_ID.fullmatch(value) is not None


def version_key(value: str) -> tuple[int, ...]:
    return tuple(int(p) for p in value.split("-")[0].split("."))


class Layout:
    def __init__(self, base: Path | str) -> None:
        self.base = Path(base)
        self.program = self.base / "program"
        self.versions = self.program / "versions"
        self.data = self.base / "data"
        self.backups = self.base / "backups"
        self.logs = self.base / "logs"
        self.pending_path = self.program / "pending.json"
        self.receipt_path = self.program / "receipt.json"
        self.install_path = self.program / "install.json"
        self.trial_ok = self.program / "trial_ok"

    @classmethod
    def from_env(cls) -> Layout:
        base = os.environ.get(BASE_ENV)
        if not base:
            raise PackagedError("请用 run.sh 启动。")
        return cls(base)

    def current(self) -> str:
        try:
            value = (self.program / "current").read_text("utf-8").strip()
        except OSError:
            return ""
        return value if valid_id(value) else ""

    def set_current(self, release: str) -> None:
        tmp = self.program / ".current.tmp"
        with tmp.open("w", encoding="utf-8") as fh:
            fh.write(release + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.program / "current")

    def python(self, release: str) -> Path:
        return self.versions / release / "python" / "bin" / "python3"

    def settings(self) -> dict[str, Any]:
        raw = read_json_safe(self.install_path, {})
        return raw if isinstance(raw, dict) else {}

    def port(self) -> int:
        return int(self.settings().get("port") or DEFAULT_PORT)

    def pending(self) -> dict[str, Any] | None:
        try:
            raw = json.loads(self.pending_path.read_text("utf-8"))
        except FileNotFoundError:
            return None
        except ValueError:
            raw = None
        if not isinstance(raw, dict):
            self.pending_path.unlink(missing_ok=True)
            return None
        return raw

    def set_pending(self, value: dict[str, Any] | None) -> None:
        if value is None:
            self.pending_path.unlink(missing_ok=True)
        else:
            atomic_write_json(self.pending_path, value)

    def environment(self) -> dict[str, str]:
        """引擎启动要用的环境变量。数据、日志、密钥都和程序、和从仓库运行的老安装分开。"""
        return {
            BASE_ENV: str(self.base),
            "IBKR_ENGINE_DATA_DIR": str(self.data),
            "IBKR_ENGINE_LOG_DIR": str(self.logs),
            "IBKR_ENGINE_PANEL_PORT": str(self.port()),
            "IBKR_ENGINE_KEYCHAIN_PREFIX": KEYCHAIN_PREFIX,
            "IBKR_ENGINE_GIT_SHA": str(package_info()["git_sha"]),
        }

    @contextmanager
    def run_lock(self) -> Iterator[None]:
        """同一套安装只跑一个。升级和恢复期间也不会有第二个进程来碰数据。"""
        self.program.mkdir(parents=True, exist_ok=True)
        with (self.program / "run.lock").open("a") as fh:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise PackagedError("合天已经在运行了。") from None
            yield
