from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[1]
SKIP_PARTS = {".venv", ".git", "__pycache__", ".pytest_cache", "data", ".local", "dist"}
SKIP_NAMES = {".env"}
# 允许的占位账户。真实 U######## / DU######## 不得入库。
PLACEHOLDERS = {"U00000000", "DU0000000", "DU00000000"}
# macbook-kit 里故意写进假 IB / 纸面用例的账户号。扫描必须读到这些文件，
# 否则默认假账户会静默落在 restart/engine 范围外（架构评审 #151）。
# 放行只限下列路径里的这些号；同一个号出现在别的文件仍然失败。
# 号在这里拆开拼，是为了本测试文件自己不被账户号正则命中。
# - tests/fakes.py：FakeIB 默认假账户（DU + 1234567）
# - tests/test_paper_only.py：
#     同一个默认假账户；第二个模拟账户（DU + 7654321，多账户拒绝）
#     两条「应拒绝」的非 DU 样例（U + 1234567、U + 9999999），不是全零占位符
_DU = "DU"
_U = "U"
MACBOOK_KIT_FIXTURE_ACCOUNTS = {
    "tests/fakes.py": frozenset({_DU + "1234567"}),
    "tests/test_paper_only.py": frozenset(
        {_DU + "1234567", _DU + "7654321", _U + "1234567", _U + "9999999"}
    ),
}
ACCOUNT_RE = re.compile(r"\b(?:U|DU)\d{7,9}\b")
KEY_RE = re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----")
AWS_RE = re.compile(r"AKIA[0-9A-Z]{16}")
USER_HOME_RE = re.compile(r"/Users/([A-Za-z0-9_${}.-]+)")
ALLOWED_USER_HOME_SEGMENTS = frozenset({"${SUDO_USER}", "REPLACE_ME", "fengge", "operator"})
CLOUD_ID_RE = re.compile(r"\b(?:trig|env|cse|session)_01[A-Za-z0-9]{15,}\b")
GMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@gmail\.com\b", re.IGNORECASE)


def _macbook_kit_root() -> Path | None:
    """engine 的兄弟目录。独立部署只拷了 restart/engine/ 时这里不存在。"""
    try:
        candidate = Path(__file__).resolve().parents[2] / "macbook-kit"
    except IndexError:
        return None
    return candidate if candidate.is_dir() else None


def _full_checkout() -> bool:
    try:
        root_gi = Path(__file__).resolve().parents[3] / ".gitignore"
    except IndexError:
        return False
    return root_gi.is_file()


def _iter_files(root: Path):
    if (ENGINE.parents[1] / ".git").exists():
        names = subprocess.check_output(
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "."]
        )
        candidates = (root / os.fsdecode(name) for name in names.split(b"\0") if name)
    else:
        candidates = root.rglob("*")
    for path in candidates:
        if not path.is_file():
            continue
        if any(part in SKIP_PARTS for part in path.relative_to(root).parts):
            continue
        if path.name in SKIP_NAMES:
            continue
        if path.suffix in {".db", ".png", ".jpg", ".pyc", ".woff"}:
            continue
        yield path


def _scan_roots() -> list[Path]:
    roots = [ENGINE]
    kit = _macbook_kit_root()
    if kit is None:
        if _full_checkout():
            pytest.fail("完整仓库必须扫描 restart/macbook-kit，否则默认假账户落在范围外")
        return roots
    roots.append(kit)
    return roots


def test_fixture_allowlist_does_not_apply_to_engine():
    """假账户放行只用于 macbook-kit 的已知夹具文件，不能把引擎目录一并放行。"""
    fake_default = "DU" + "1234567"
    assert fake_default not in PLACEHOLDERS
    assert fake_default in MACBOOK_KIT_FIXTURE_ACCOUNTS["tests/fakes.py"]
    assert fake_default in MACBOOK_KIT_FIXTURE_ACCOUNTS["tests/test_paper_only.py"]
    for names in MACBOOK_KIT_FIXTURE_ACCOUNTS.values():
        assert names.isdisjoint(PLACEHOLDERS)


def test_no_real_account_numbers_or_keys():
    bad: list[str] = []
    seen_fixtures: dict[str, set[str]] = {}
    kit = _macbook_kit_root()
    for root in _scan_roots():
        scanning_kit = kit is not None and root.resolve() == kit.resolve()
        for path in _iter_files(root):
            rel = path.relative_to(root).as_posix()
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            allowed = set(PLACEHOLDERS)
            if scanning_kit:
                allowed |= MACBOOK_KIT_FIXTURE_ACCOUNTS.get(rel, frozenset())
            for match in ACCOUNT_RE.finditer(text):
                token = match.group(0)
                if token not in allowed:
                    bad.append(f"{root.name}/{rel}:疑似账户号")
                elif scanning_kit and token in MACBOOK_KIT_FIXTURE_ACCOUNTS.get(rel, frozenset()):
                    seen_fixtures.setdefault(rel, set()).add(token)
            if KEY_RE.search(text) or AWS_RE.search(text):
                bad.append(f"{root.name}/{rel}")
    assert bad == [], f"疑似密钥或真实账户号：{bad}"
    if kit is None:
        return
    missing: list[str] = []
    for rel, expected in MACBOOK_KIT_FIXTURE_ACCOUNTS.items():
        found = seen_fixtures.get(rel, set())
        absent = expected - found
        if absent:
            missing.append(f"{rel}:{sorted(absent)}")
    assert not missing, (
        "已知夹具账户没有出现在 macbook-kit 扫描结果里，"
        f"默认假账户会再次落在范围外：{missing}"
    )


def test_env_example_has_empty_secrets():
    text = (ENGINE / ".env.example").read_text(encoding="utf-8")
    for key in ("IBKR_ENGINE_PANEL_TOKEN=", "IBKR_ENGINE_ASSISTANT_TOKEN=", "IBKR_ENGINE_ASSISTANT_HMAC_SECRET="):
        line = [ln for ln in text.splitlines() if ln.startswith(key)]
        assert line, key
        assert line[0] == key


def test_gitignore_covers_env_and_db():
    engine_gi = ENGINE / ".gitignore"
    assert engine_gi.is_file()
    engine_text = engine_gi.read_text(encoding="utf-8")
    assert ".env" in engine_text
    assert "engine.db" in engine_text or "*.db" in engine_text
    # 独立部署只拷了 restart/engine/，没有仓库根 .gitignore。
    try:
        root_gi = Path(__file__).resolve().parents[3] / ".gitignore"
    except IndexError:
        pytest.skip("独立部署：路径上没有仓库根 .gitignore")
    if not root_gi.is_file():
        pytest.skip("独立部署：没有仓库根 .gitignore")
    assert ".env" in root_gi.read_text(encoding="utf-8")


def test_no_personal_paths_or_cloud_ids_in_repo():
    """公开仓库防回流门禁：禁止提交个人 macOS 家目录路径、云端 Trigger/Session ID 与私人 Gmail。"""
    scan_root = Path(__file__).resolve().parents[3] if _full_checkout() else ENGINE
    bad: list[str] = []
    for path in _iter_files(scan_root):
        if "vendor" in path.relative_to(scan_root).parts or path.name == ".git":
            continue
        rel = path.relative_to(scan_root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for match in USER_HOME_RE.finditer(text):
            seg = match.group(1)
            if seg not in ALLOWED_USER_HOME_SEGMENTS:
                bad.append(f"{rel}:user-home")
        if CLOUD_ID_RE.search(text):
            bad.append(f"{rel}:cloud-id")
        if GMAIL_RE.search(text):
            bad.append(f"{rel}:gmail")
    assert bad == [], f"疑似私人路径、云端 ID 或邮箱：{bad}"
