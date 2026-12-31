"""Mac 安装包（ADR-0040）：包里没有个人内容；备份、升级、退回的关键规则；老安装不受影响。数据全部虚构。

真的安装、升级、断电、卸载在 tests/mac_install/run_e2e.py 里跑，要先打好包，只能在 Mac 上跑。
"""

from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import zipfile

from fastapi.testclient import TestClient
import pytest

from ibkr_engine import backup, secrets
from ibkr_engine.auto_updater import AutoUpdater
from ibkr_engine.packaged import BASE_ENV, Layout, PackagedError, archive, boot, installer, release
from ibkr_engine.packaged.service import LABEL, LaunchdService, service_for
from ibkr_engine.packaged.updater import make_updater
from ibkr_engine.web.app import create_app

ENGINE = Path(__file__).resolve().parents[1]
REPO = ENGINE.parents[1]
OLD, NEW = "1.0.0-aaaaaaa", "1.1.0-bbbbbbb"


def _builder():
    spec = importlib.util.spec_from_file_location("build_mac_package", REPO / "scripts" / "build_mac_package.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def builder():
    return _builder()


@pytest.fixture
def tree(tmp_path: Path, builder) -> Path:
    """和真包一样的仓库文件部分，不含 Python。"""
    root = tmp_path / "tree"
    for rel in builder.repo_files():
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, dest)
    return root


# ---------- 包里没有个人内容 ----------

def test_package_content_is_clean(builder, tree: Path) -> None:
    assert builder.audit(tree) == []
    inside = {p.relative_to(tree / "restart/engine").as_posix() for p in tree.rglob("*") if p.is_file()}
    assert "src/ibkr_engine/__main__.py" in inside and "defaults/engine.yaml" in inside
    assert {p for p in inside if p.startswith("config/")} == {f"config/{n}" for n in builder.PUBLIC_CONFIG}
    assert not [p for p in inside if p.startswith(("data/", "tests/", "deploy/", "reports/")) or p.endswith((".db", ".env"))]


@pytest.mark.parametrize("name", ["engine.yaml", "order_rules.yaml", "stock_picks.json", "watchlist_panel.json"])
def test_personal_file_is_caught_even_when_renamed(builder, tree: Path, name: str) -> None:
    source = ENGINE / "config" / name
    if not source.is_file():
        pytest.skip("仓库里已经没有这份旧文件")
    shutil.copyfile(source, tree / "restart/engine/config" / name)
    assert any("白名单" in p for p in builder.audit(tree))
    (tree / "restart/engine/config" / name).unlink()
    shutil.copyfile(source, tree / "restart/engine/defaults/stock_picks.json")
    assert any("个人" in p for p in builder.audit(tree))


@pytest.mark.parametrize(
    "text",
    ["/Users/" + "somebody/data", "someone" + "@demo-mail.com", "account U" + "7654321", "AIza" + "x" * 35, "mini.demo-net" + ".ts.net"],
)
def test_private_looking_text_is_caught(builder, tree: Path, text: str) -> None:
    with (tree / "restart/engine/src/ibkr_engine/clock.py").open("a", encoding="utf-8") as fh:
        fh.write(f"\n# {text}\n")
    assert builder.audit(tree)


def test_manual_is_clean(builder) -> None:
    assert builder.suspicious((REPO / "docs" / "hetian-install.html").read_text("utf-8")) == []


@pytest.mark.parametrize(("text", "ok"), [("MIT", True), ("MPL-2.0", True), ("Proprietary", False), ("", False)])
def test_dependency_license_must_fit_gpl(builder, tmp_path: Path, text: str, ok: bool) -> None:
    info = tmp_path / "demo-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: demo\nVersion: 1.0\nLicense: {text}\n")
    if ok:
        assert f"demo 1.0：{text}" in builder.third_party(tmp_path)
    else:
        with pytest.raises(builder.BuildError, match="demo"):
            builder.third_party(tmp_path)


def test_hashed_requirements_match_lock() -> None:
    """两份依赖清单要一致，否则别人装到的版本和测试过的不一样。"""
    pins = lambda path: dict(re.findall(r"(?m)^([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?==([^\s\\;]+)", path.read_text("utf-8")))  # noqa: E731
    locked, hashed = pins(ENGINE / "requirements.lock"), pins(ENGINE / "deploy/mac/requirements-hashed.txt")
    canon = lambda d: {k.lower().replace("_", "-"): v for k, v in d.items() if k.lower() != "ibapi"}  # noqa: E731
    assert canon(hashed) == canon(locked)
    assert "--hash=sha256:" in (ENGINE / "deploy/mac/requirements-hashed.txt").read_text("utf-8")


# ---------- 备份 ----------

@pytest.fixture
def layout(tmp_path: Path) -> Layout:
    lay = Layout(tmp_path / "Hetian")
    for rel in (OLD, NEW):
        python = lay.python(rel)
        python.parent.mkdir(parents=True)
        python.write_text("")
    lay.set_current(OLD)
    (lay.data / "user").mkdir(parents=True)
    (lay.data / "user/engine.yaml").write_text("demo: 1\n", encoding="utf-8")
    db = sqlite3.connect(lay.data / "engine.db")
    db.execute("CREATE TABLE t (x)")
    db.execute("INSERT INTO t VALUES ('原来的')")
    db.commit()
    db.close()
    return lay


def _ledger(lay: Layout) -> list:
    db = sqlite3.connect(lay.data / "engine.db")
    try:
        return db.execute("SELECT x FROM t").fetchall()
    finally:
        db.close()


def _damage(lay: Layout) -> None:
    db = sqlite3.connect(lay.data / "engine.db")
    db.execute("DELETE FROM t")
    db.execute("CREATE TABLE added_by_new (y)")
    db.commit()
    db.close()


def test_backup_has_no_secrets(layout: Layout, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "demo-" + "secret-value-123"
    monkeypatch.setenv("IBKR_ENGINE_GEMINI_API_KEY", secret)
    (layout.data / "note.txt").write_text(f"贴过 {secret}", encoding="utf-8")
    (layout.data / "flex_token.txt").write_text("x", encoding="utf-8")
    made = archive.create(layout.data, layout.backups, "manual")
    with zipfile.ZipFile(made) as zf:
        assert all(secret.encode() not in zf.read(n) for n in zf.namelist())
        assert set(zf.namelist()) == {"manifest.json", "data/engine.db", "data/user/engine.yaml"}
        assert json.loads(zf.read("manifest.json"))["left_out"] == ["note.txt"]
    db = sqlite3.connect(layout.data / "engine.db")
    db.execute("INSERT INTO t VALUES (?)", (secret,))
    db.commit()
    db.close()
    with pytest.raises(PackagedError, match="密钥"):
        archive.create(layout.data, layout.backups, "manual")


def test_old_automatic_backups_are_pruned_but_manual_kept(layout: Layout) -> None:
    layout.backups.mkdir()
    for kind in ("auto", "manual", "before-upgrade"):
        for day in range(1, 21):
            (layout.backups / f"hetian-backup-202601{day:02d}-000000-{kind}.zip").write_text("")
    (layout.backups / "我自己放的.zip").write_text("")
    archive.prune(layout.backups)
    kinds = [i["kind"] for i in archive.listing(layout.backups)]
    assert {k: kinds.count(k) for k in set(kinds)} == {"auto": 14, "manual": 20, "before-upgrade": 3}
    assert archive.listing(layout.backups)[0]["name"].startswith("hetian-backup-20260120")
    assert (layout.backups / "我自己放的.zip").exists()



def test_any_damaged_byte_is_said_plainly(layout, tmp_path):
    """坏在哪个字节都给得出人话，不会冒出没接住的报错，也不留下坏文件。"""
    raw = archive.create(layout.data, layout.backups, "manual").read_bytes()
    kept, refused = {p.name for p in layout.backups.iterdir()}, 0
    for at in range(0, len(raw), max(1, len(raw) // 400)):
        bad = bytearray(raw)
        bad[at] ^= 255
        path = tmp_path / "bad.zip"
        path.write_bytes(bad)
        try:
            archive.verify(path)
        except PackagedError:
            refused += 1
    assert refused > 300
    bad = bytearray(raw)
    bad[len(raw) // 2] ^= 255
    with pytest.raises(PackagedError):
        archive.import_file(io.BytesIO(bad), layout.backups)
    assert {p.name for p in layout.backups.iterdir()} == kept


def test_restore_rejects_tampered_and_escaping_archives(layout: Layout, tmp_path: Path) -> None:
    good = archive.create(layout.data, layout.backups, "manual")
    with zipfile.ZipFile(good) as zf:
        manifest = json.loads(zf.read("manifest.json"))
        items = {n: zf.read(n) for n in zf.namelist()}

    def make(files: dict[str, bytes], man: dict) -> Path:
        path = tmp_path / "bad.zip"
        with zipfile.ZipFile(path, "w") as zf:
            for name, raw in {**files, "manifest.json": json.dumps(man).encode()}.items():
                zf.writestr(name, raw)
        return path

    escape = {**manifest, "files": {**manifest["files"], "../../evil": manifest["files"]["engine.db"]}}
    cases = [
        make({**items, "data/user/engine.yaml": b"changed"}, manifest),
        make({k: v for k, v in items.items() if k != "data/engine.db"}, manifest),
        make({**items, "data/../../evil": items["data/engine.db"]}, escape),
        make(items, {**manifest, "app_version": "999.0.0"}),
        make(items, {**manifest, "tool": "别的程序"}),
    ]
    for bad in cases:
        with pytest.raises(PackagedError):
            archive.restore(bad, layout.data)
        assert _ledger(layout) == [("原来的",)]
    assert not (tmp_path / "evil").exists()


# ---------- 升级与退回 ----------

class _FakeTrial:
    def __init__(self, layout: Layout, _release: str) -> None:
        _damage(layout)  # 新版本一启动就改了数据库
        self.proc = type("P", (), {"wait": staticmethod(lambda *a: 0), "poll": staticmethod(lambda: 0)})()


def test_failed_upgrade_goes_back(layout: Layout, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(boot, "_Trial", _FakeTrial)
    monkeypatch.setattr(boot, "_wait_steady", lambda *a: "启动后自己退出了")
    boot.request_upgrade(layout, NEW)
    assert boot._try_out(layout, layout.pending()) is None
    assert layout.current() == OLD and layout.pending() is None and _ledger(layout) == [("原来的",)]
    receipt = json.loads(layout.receipt_path.read_text("utf-8"))
    assert receipt["ok"] is False and receipt["reason"] == "启动后自己退出了"


def test_good_upgrade_keeps_new_data(layout: Layout, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(boot, "_Trial", _FakeTrial)
    monkeypatch.setattr(boot, "_wait_steady", lambda *a: "")
    boot.request_upgrade(layout, NEW)
    assert boot._try_out(layout, layout.pending()) == 0
    assert layout.current() == NEW and layout.pending() is None and _ledger(layout) == []
    assert [b["kind"] for b in archive.listing(layout.backups)] == ["before-upgrade"]


def test_no_backup_means_no_upgrade(layout: Layout, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_space(*_a):
        raise OSError("磁盘满了")

    monkeypatch.setattr(archive, "create", no_space)
    monkeypatch.setattr(boot, "_Trial", _FakeTrial)
    boot.request_upgrade(layout, NEW)
    assert boot._try_out(layout, layout.pending()) is None
    assert layout.current() == OLD and _ledger(layout) == [("原来的",)]


def test_power_cut_during_trial_goes_back(layout: Layout) -> None:
    boot.request_upgrade(layout, NEW)
    snap = archive.create(layout.data, layout.backups, "before-upgrade").name
    layout.set_pending({**layout.pending(), "state": "trying", "snapshot": snap})
    _damage(layout)
    boot.settle_interrupted(layout)
    assert layout.current() == OLD and layout.pending() is None and _ledger(layout) == [("原来的",)]


def test_power_cut_after_switch_is_kept(layout: Layout) -> None:
    boot.request_upgrade(layout, NEW)
    layout.set_pending({**layout.pending(), "state": "trying", "snapshot": "x"})
    layout.set_current(NEW)
    boot.settle_interrupted(layout)
    assert layout.current() == NEW and layout.pending() is None


def test_download_must_match_checksum(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    transport = httpx.MockTransport(lambda _req: httpx.Response(200, content=b"changed!"))
    monkeypatch.setattr(release, "_client", lambda *a: httpx.Client(transport=transport))
    item = {"name": "hetian-1.1.0-bbbbbbb-arm64.tar.gz", "size": 8, "sha256": "0" * 64}
    with pytest.raises(PackagedError, match="不一致"):
        release.download("https://example.com/", item, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_default_source_is_usable_and_empty_release_page_is_explained(builder, monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    assert release.SOURCE_RE.fullmatch(builder.DEFAULT_SOURCE)
    monkeypatch.setattr(release, "_client", lambda *a: httpx.Client(transport=httpx.MockTransport(lambda _req: httpx.Response(404))))
    with pytest.raises(PackagedError, match="还没有发布"):
        release.fetch_manifest(builder.DEFAULT_SOURCE)


@pytest.mark.parametrize("url", ["http://example.com/", "https://example.com", "ftp://example.com/", "https://a b/", "file:///tmp/"])
def test_update_source_must_be_https(url: str) -> None:
    assert not release.SOURCE_RE.fullmatch(url)


# ---------- 安装 ----------

def test_busy_port_moves_on(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(installer, "port_free", lambda port: port == 8789)
    assert installer.choose_port(8787) == 8789
    assert "8787" in capsys.readouterr().out
    monkeypatch.setattr(installer, "port_free", lambda port: False)
    with pytest.raises(PackagedError, match="占着"):
        installer.choose_port(8787)


def test_other_systems_get_a_clear_message(layout: Layout, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(PackagedError, match="Mac"):
        service_for(layout)


def test_launch_agent_does_not_touch_the_old_install(layout: Layout) -> None:
    definition = LaunchdService(layout).definition()
    assert definition["Label"] == LABEL == "com.hetian.engine" != "com.fengge.ibkr-engine"
    assert definition["RunAtLoad"] and definition["KeepAlive"]
    assert str(layout.program) in definition["ProgramArguments"][1]


# ---------- 从 git 运行的老安装不变 ----------

def test_old_install_is_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, engine, store) -> None:
    monkeypatch.delenv(BASE_ENV, raising=False)
    assert type(make_updater(tmp_path)) is AutoUpdater
    assert secrets._service("gemini") == "ibkr-engine.gemini"
    calls = []
    monkeypatch.setattr(backup, "create_backup", lambda *a, **k: calls.append(1) or {"ok": True})
    data = Path(store.db_path).parent if hasattr(store, "db_path") else engine.cfg.data_dir
    backup.maybe_daily_backup(store, data, None, "2026-10-02", sync=True)
    assert calls, "老安装的每日备份不见了"
    with TestClient(create_app(engine)) as client:
        html = client.get("/").text
        assert 'id="backup-box"' not in html and 'id="auto-open-toggle"' in html
        assert client.get("/api/backups").status_code == 404


def test_packaged_install_uses_its_own_keychain_names(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(secrets.KEYCHAIN_PREFIX_ENV, "hetian")
    assert secrets._service("gemini") == "hetian.gemini"


def test_upgrade_needs_a_click_and_no_order_in_flight(layout: Layout, monkeypatch: pytest.MonkeyPatch, engine) -> None:
    from ibkr_engine import auto_updater
    from ibkr_engine.packaged import updater as mod

    monkeypatch.setattr(mod.Layout, "from_env", classmethod(lambda cls: layout))
    monkeypatch.setattr(mod, "package_info", lambda: {"id": "old"})
    up = mod.PackagedUpdater(data_dir=layout.data)
    up.bind_restart_callback(lambda: None)
    monkeypatch.setattr(up, "_schedule_restart", lambda **_: None)
    monkeypatch.setattr(up, "check_for_updates", lambda force=False: {"ok": True, "update_available": True, "state": "available"})
    monkeypatch.setattr(up, "_run_git", lambda *a, **k: pytest.fail("安装包里调了 git"))
    up.report_busy(engine)
    monkeypatch.setattr(mod.release, "download", lambda *a: pytest.fail("没点升级就开始下载了"))
    for trigger in ("auto", "startup"):
        assert up.apply_upgrade(engine, trigger=trigger)["code"] == "auto_disabled"

    wrote: list[int] = []
    try:
        monkeypatch.setattr(up, "check_trading_busy", lambda _: (True, "有单在途"))
        with pytest.raises(PackagedError, match="有单在途"):
            up.switch(engine, lambda: wrote.append(1))
        assert not wrote and not auto_updater.is_upgrade_draining()
        monkeypatch.setattr(up, "check_trading_busy", lambda _: (False, ""))
        up.switch(engine, lambda: wrote.append(1))
        assert wrote == [1]
    finally:
        auto_updater.set_upgrade_draining(False)
