from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[1]
SKIP_PARTS = {".venv", ".git", "__pycache__", ".pytest_cache", "data"}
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
    repo_root = ENGINE.parents[1]
    candidates = None
    if (repo_root / ".git").exists() and root.resolve().is_relative_to(repo_root.resolve()):
        try:
            res = subprocess.run(
                ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "."],
                capture_output=True,
                check=False,
            )
            if res.returncode == 0:
                candidates = (root / os.fsdecode(name) for name in res.stdout.split(b"\0") if name)
        except OSError:
            candidates = None
    if candidates is None:
        candidates = root.rglob("*")
    for path in candidates:
        if not path.is_file():
            continue
        if any(part in SKIP_PARTS for part in path.relative_to(root).parts):
            continue
        if path.name in SKIP_NAMES or path.name == ".git":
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


_PATH_ACCOUNT_RE = re.compile(r"(?<![A-Za-z0-9])(?:U|DU)\d{7,9}(?![A-Za-z0-9])")


def _redact_rel_path(rel: str) -> str:
    """脱敏诊断路径中可能夹带的账户号、云端 ID、邮箱或私人家目录段，避免断言回显泄露。"""
    redacted = _PATH_ACCOUNT_RE.sub(lambda m: m.group(0) if m.group(0) in PLACEHOLDERS else "<acct>", rel)
    redacted = AWS_RE.sub("<aws-key>", redacted)
    redacted = CLOUD_ID_RE.sub("<cloud-id>", redacted)
    redacted = GMAIL_RE.sub("<email>", redacted)
    redacted = USER_HOME_RE.sub(
        lambda m: m.group(0) if m.group(1) in ALLOWED_USER_HOME_SEGMENTS else "/Users/<user>",
        redacted,
    )
    return redacted


def _scan_account_and_key_hits(
    roots: list[Path], kit: Path | None
) -> tuple[list[str], dict[str, set[str]]]:
    bad: list[str] = []
    seen_fixtures: dict[str, set[str]] = {}
    for root in roots:
        scanning_kit = kit is not None and root.resolve() == kit.resolve()
        for path in _iter_files(root):
            rel = path.relative_to(root).as_posix()
            safe_rel = _redact_rel_path(rel)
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
                    bad.append(f"{root.name}/{safe_rel}:疑似账户号")
                elif scanning_kit and token in MACBOOK_KIT_FIXTURE_ACCOUNTS.get(rel, frozenset()):
                    seen_fixtures.setdefault(rel, set()).add(token)
            if KEY_RE.search(text) or AWS_RE.search(text):
                bad.append(f"{root.name}/{safe_rel}")
    return bad, seen_fixtures


def test_no_real_account_numbers_or_keys():
    kit = _macbook_kit_root()
    bad, seen_fixtures = _scan_account_and_key_hits(_scan_roots(), kit)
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


def test_no_real_account_numbers_anywhere_else():
    """引擎和 macbook-kit 以外的目录也查。前六位全是 0 的是占位号。"""
    if not _full_checkout():
        pytest.skip("独立部署：没有完整仓库")
    repo = ENGINE.parents[1]
    bad = []
    for path in _iter_files(repo):
        rel = path.relative_to(repo).as_posix()
        if rel.startswith(("restart/engine/", "restart/macbook-kit/")):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if any(not re.match(r"D?U0{6}", m) for m in ACCOUNT_RE.findall(text)) or KEY_RE.search(text) or AWS_RE.search(text):
            bad.append(_redact_rel_path(rel))
    assert bad == [], f"疑似密钥或真实账户号：{bad}"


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


def _scan_personal_path_hits(scan_root: Path) -> list[str]:
    bad: list[str] = []
    for path in _iter_files(scan_root):
        if "vendor" in path.relative_to(scan_root).parts:
            continue
        rel = path.relative_to(scan_root).as_posix()
        safe_rel = _redact_rel_path(rel)
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for match in USER_HOME_RE.finditer(text):
            seg = match.group(1)
            if seg not in ALLOWED_USER_HOME_SEGMENTS:
                bad.append(f"{safe_rel}:user-home")
        if CLOUD_ID_RE.search(text):
            bad.append(f"{safe_rel}:cloud-id")
        if GMAIL_RE.search(text):
            bad.append(f"{safe_rel}:gmail")
    return bad


def test_no_personal_paths_or_cloud_ids_in_repo():
    """公开仓库防回流门禁：禁止提交个人 macOS 家目录路径、云端 Trigger/Session ID 与私人 Gmail。"""
    scan_root = Path(__file__).resolve().parents[3] if _full_checkout() else ENGINE
    bad = _scan_personal_path_hits(scan_root)
    assert bad == [], f"疑似私人路径、云端 ID 或邮箱：{bad}"


def test_hit_diagnostics_redact_sensitive_tokens(tmp_path):
    """命中疑似账户号或私人家目录时，诊断信息（含文件名与目录）不得回显敏感明文，且不跳过 dist/ 文件。"""
    fake_acct = _U + "8888888"
    fake_user = "alice_private"
    fake_home = "/" + "Users/" + fake_user + "/demo"
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    sample = dist_dir / f"{fake_acct}_statement.txt"
    sample.write_text(f"acct={fake_acct}\npath={fake_home}\n", encoding="utf-8")

    acct_hits, _ = _scan_account_and_key_hits([tmp_path], None)
    assert any(item.endswith("/dist/<acct>_statement.txt:疑似账户号") for item in acct_hits)
    assert all(fake_acct not in item and "8888888" not in item for item in acct_hits)

    path_hits = _scan_personal_path_hits(tmp_path)
    assert path_hits == ["dist/<acct>_statement.txt:user-home"]
    assert all(fake_user not in item and fake_acct not in item for item in path_hits)


def test_no_personal_trading_reports_in_repo():
    """公开仓库防回流门禁：禁止提交真实巡检报告、持仓快照与硬编码净值/持仓样例。"""
    if not _full_checkout():
        pytest.skip("独立部署：没有完整仓库根目录")
    repo_root = Path(__file__).resolve().parents[3]

    allowed_report_files = {".gitkeep"}
    allowed_state_files = {".gitkeep", "README.md"}
    reports_dir = repo_root / "reports"
    state_dir = repo_root / "state"
    if reports_dir.is_dir():
        extra_reports = [
            p.relative_to(reports_dir).as_posix()
            for p in reports_dir.rglob("*")
            if p.is_file() and p.name not in allowed_report_files
        ]
        assert extra_reports == [], f"禁止向公开仓库 reports/ 提交报告文件：{extra_reports}"
    if state_dir.is_dir():
        extra_state = [
            p.relative_to(state_dir).as_posix()
            for p in state_dir.rglob("*")
            if p.is_file() and p.name not in allowed_state_files
        ]
        assert extra_state == [], f"禁止向公开仓库 state/ 提交持仓或运行状态：{extra_state}"

    removed_files = (
        "tests/samples/f2-single-name-TSLA-2026-09-11.md",
        "tests/samples/f5-option-combo-TSLA-2026-09-11.md",
        "docs/reviews/f5-TSLA-2026-09-11-codex.md",
        "docs/reviews/f5-TSLA-2026-09-11-grok.md",
    )
    for rel in removed_files:
        assert not (repo_root / rel).exists(), f"已清理的历史真实持仓样例不得回流：{rel}"

    forbidden_tokens = (
        "10.3 " + "万美元",
        "99839" + ".58",
        "35.4" + "%",
        "positions" + "_raw",
    )
    bad_hits: list[str] = []
    for sub in ("tests", "docs/reviews", ".claude/workflows"):
        sub_dir = repo_root / sub
        if not sub_dir.is_dir():
            continue
        for path in _iter_files(sub_dir):
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for tok in forbidden_tokens:
                if tok in text:
                    bad_hits.append(f"{path.relative_to(repo_root).as_posix()}:敏感交易样例特征")
                    break
    assert bad_hits == [], f"检测到未脱敏的真实净值/持仓样例残留：{bad_hits}"

    # 校验公开 order_rules.yaml 正文不含真实合约模板且全部禁用
    rules_path = repo_root / "restart" / "engine" / "config" / "order_rules.yaml"
    if rules_path.is_file():
        import yaml

        parsed_rules = yaml.safe_load(rules_path.read_text(encoding="utf-8")) or {}
        for item in parsed_rules.get("rules") or []:
            assert item.get("enabled") is False, f"公开 order_rules.yaml 不得存在启用规则：{item.get('rule_id')}"
            assert str(item.get("con_id") or "") != ("9439" + "90769"), "公开 order_rules.yaml 不得保留真实合约 con_id"
            assert str(item.get("rule_id") or "") != ("HOLDING-" + "ANT-TRIM-TEMPLATE"), "公开 order_rules.yaml 不得保留真实持仓模板 ID"
            assert str(item.get("symbol") or "").upper() != ("A" + "NT"), "公开 order_rules.yaml 不得保留真实持仓代码"
