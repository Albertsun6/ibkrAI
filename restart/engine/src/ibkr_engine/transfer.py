"""导出导入：把合天整个搬到另一台电脑，密钥也带上，用密码加密。

和备份（packaged/archive.py）的分工：备份不带密钥，天天自动做；这里只在本人要求时做一次，文件整个加密。
里面装的就是一份普通备份，加上钥匙串里的密钥。导入时密钥写回钥匙串，备份走原来的恢复流程。

文件 = MAGIC + 盐 16 字节 + 随机数 12 字节 + AES-256-GCM 密文；钥匙由密码经 scrypt 算出。
明文 = 4 字节长度 + 密钥 JSON + 备份 zip。
"""

from __future__ import annotations

from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from typing import Any

import yaml

from ibkr_engine.account_ledger import KIND_META_KEY
from ibkr_engine.atomic_json import atomic_write_json, read_json_safe
from ibkr_engine.packaged import PackagedError, archive
from ibkr_engine.personal import LAYOUT_FILE, SHARED_USER_MARK, read_user_settings, user_dir
from ibkr_engine.secrets import KEYCHAIN_MAP, read_keychain

MAGIC = b"HETIAN-EXPORT-1\n"
SUFFIX = ".hetian"
MIN_PASSWORD = 8
_ALIASES = {"gemini-api-key": ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
# 面板口令只管原来那台电脑的门，带过去会把新电脑的主人挡在外面。
_STAY = ("panel-token",)
# 不带走：自动交易的账本留在原来的电脑，免得两台一起跑；升级状态只对原来的安装有用。
_SKIP_DIRS = ("auto_trade",)
_SKIP_FILES = ("auto_update.json",)


def _key(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**17, r=8, p=1, maxmem=256 * 1024**2, dklen=32)


def _cipher(password: str, salt: bytes) -> Any:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # 用到才加载：没装好时不影响面板启动

    return AESGCM(_key(password, salt))


def seal(password: str, secrets: dict[str, str], backup: bytes) -> bytes:
    if len(password) < MIN_PASSWORD:
        raise PackagedError(f"密码至少 {MIN_PASSWORD} 位。")
    head = json.dumps(secrets, ensure_ascii=False).encode("utf-8")
    salt, nonce = os.urandom(16), os.urandom(12)
    plain = len(head).to_bytes(4, "big") + head + backup
    return MAGIC + salt + nonce + _cipher(password, salt).encrypt(nonce, plain, MAGIC)


def unseal(password: str, blob: bytes) -> tuple[dict[str, str], bytes]:
    from cryptography.exceptions import InvalidTag

    start = len(MAGIC)
    if not blob.startswith(MAGIC) or len(blob) < start + 28 + 16:
        raise PackagedError("这不是合天导出的文件。")
    salt, nonce = blob[start:start + 16], blob[start + 16:start + 28]
    try:
        plain = _cipher(password, salt).decrypt(nonce, blob[start + 28:], MAGIC)
    except InvalidTag:
        raise PackagedError("密码不对，或者文件坏了。") from None
    size = int.from_bytes(plain[:4], "big")
    found = json.loads(plain[4:4 + size])
    return {k: v for k, v in found.items() if k in KEYCHAIN_MAP and k not in _STAY and isinstance(v, str) and v}, plain[4 + size:]


def collect_secrets() -> dict[str, str]:
    out = {}
    for entry, env in KEYCHAIN_MAP.items():
        value = next((v for name in (env, *_ALIASES.get(entry, ())) if (v := (os.environ.get(name) or "").strip())), "") or read_keychain(entry)
        if value and entry not in _STAY:
            out[entry] = value
    return out


def data_root(cfg: Any) -> Path:
    """第二本账在 <数据目录>/accounts/<种类>/ 里，导出要从最外层拿全。"""
    data = Path(cfg.data_dir)
    return data.parents[1] if (data / SHARED_USER_MARK).is_file() else data


def _ready_to_move(staged: Path, root: Path, cfg: Any) -> None:
    """补上新电脑开机要用、但原来写在环境变量里的东西。到了新电脑先停在连接 Gateway 那一步。"""
    home = user_dir(staged)
    home.mkdir(exist_ok=True)
    mark = read_json_safe(home / LAYOUT_FILE, {})
    old = mark.get("setup") or {}
    atomic_write_json(home / LAYOUT_FILE, {**mark, "setup": {"status": "pending", "step": "gateway", "moved": True, "account": old.get("account") or cfg.account_mode}})

    settings = dict(read_user_settings(root))
    account = {k: v for k, v in (settings.get("account") or {}).items() if k != "mode"}  # 不写死，登录什么账户就是什么
    settings["account"] = {**account, "terminal": cfg.ib_terminal, "port": cfg.ib_port, "client_id": cfg.ib_client_id}
    settings["web"] = {**(settings.get("web") or {}), "display_timezone": cfg.display_timezone}
    if cfg.flex_query_id:
        settings["flex"] = {**(settings.get("flex") or {}), "query_id": cfg.flex_query_id}
    (home / "engine.yaml").write_text(yaml.safe_dump(settings, allow_unicode=True, sort_keys=False), encoding="utf-8")

    db = sqlite3.connect(staged / "engine.db")
    try:
        meta = {} if old else {KIND_META_KEY: cfg.account_mode}
        if confirm := (os.environ.get("IBKR_ENGINE_FLEX_TRADE_CONFIRM_QUERY_ID") or "").strip():
            meta["flex.trade_confirm_query_id"] = confirm
        for key, value in meta.items():
            if not db.execute("SELECT 1 FROM engine_meta WHERE key = ? AND value != ''", (key,)).fetchone():
                db.execute("INSERT OR REPLACE INTO engine_meta (key, value) VALUES (?, ?)", (key, value))
        db.commit()
    finally:
        db.close()


def export_bytes(cfg: Any, password: str) -> bytes:
    if len(password) < MIN_PASSWORD:
        raise PackagedError(f"密码至少 {MIN_PASSWORD} 位。")
    root = data_root(cfg)
    with tempfile.TemporaryDirectory(prefix="hetian-export-") as tmp:
        staged = Path(tmp) / "data"
        staged.mkdir()
        for path in archive._data_files(root):
            rel = path.relative_to(root)
            if set(rel.parts[:-1]) & set(_SKIP_DIRS) or rel.name in _SKIP_FILES or rel.suffix in {".lock", ".log", ".out"}:
                continue
            dest = staged / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                archive._copy_db(path, dest) if path.suffix == ".db" else shutil.copyfile(path, dest)
            except FileNotFoundError:
                continue  # 刚好被面板换掉的临时文件
        _ready_to_move(staged, root, cfg)
        zipped = archive.create(staged, Path(tmp) / "out", "manual")
        return seal(password, collect_secrets(), zipped.read_bytes())


def save(blob: bytes, home: Path | None = None) -> Path:
    """存到桌面。系统不让写桌面时放到个人文件夹。"""
    home = home or Path.home()
    name = f"合天-{datetime.now():%Y%m%d-%H%M%S}{SUFFIX}"
    for folder in (home / "Desktop", home):
        try:
            fd = os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except OSError:
            continue
        with os.fdopen(fd, "wb") as fh:
            fh.write(blob)
        return folder / name
    raise PackagedError("桌面和个人文件夹都写不进去，没有导出。")


def take_in(password: str, blob: bytes, backups: Path) -> tuple[dict[str, str], str]:
    """解开、核对、放进备份目录。返回密钥和那份备份的名字，真正换上由 boot.py 做。"""
    secrets, zipped = unseal(password, blob)
    return secrets, archive.import_file(io.BytesIO(zipped), backups).name
