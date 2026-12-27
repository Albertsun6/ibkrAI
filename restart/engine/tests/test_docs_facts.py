"""说明文档和代码一致（scripts/sync_facts.py）：现状要通过，故意改错要抓得到、能改回来。"""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "sync_facts.py"
pytestmark = pytest.mark.skipif(not SCRIPT.is_file() or not (REPO / "docs").is_dir(), reason="独立部署目录没有仓库文档")


def _mod():
    spec = importlib.util.spec_from_file_location("sync_facts", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def copy(tmp_path):
    """只拷要读的文件，改错不碰仓库。"""
    eng = Path("restart/engine")
    for rel in ("README.md", "VERSION", eng / "README.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp_path / rel)
    for rel in ("docs", eng / "src/ibkr_engine/web"):
        shutil.copytree(REPO / rel, tmp_path / rel, ignore=shutil.ignore_patterns("node_modules", "out", "images", "__pycache__"))
    for name in ("order_ticket.py", "constants.py", "features.py"):
        shutil.copy(REPO / eng / "src/ibkr_engine" / name, tmp_path / eng / "src/ibkr_engine" / name)
    for p in (REPO / eng / "vendor").glob("ibapi-*"):
        (tmp_path / eng / "vendor" / p.name).mkdir(parents=True)
    return tmp_path


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_docs_match_code_now():
    assert _mod().run(REPO, write=False) == []


def test_code_change_is_caught_then_synced(copy, monkeypatch):
    mod = _mod()
    monkeypatch.setattr(mod.subprocess, "run", lambda *a, **k: None)
    web = copy / "restart/engine/src/ibkr_engine/web/static"
    (copy / "VERSION").write_text("9.9.9\n", encoding="utf-8")
    _edit(web / "ledger.js", 'label: "时段"', 'label: "最佳时段"')
    _edit(web / "desk-stock-view.js", '"估值", ', "")
    problems = "\n".join(mod.run(copy, write=False))
    assert "9.9.9" in problems and "最佳时段" in problems and "代码里是「六」" in problems
    mod.run(copy, write=True)
    assert mod.run(copy, write=False) == []
    assert "`v9.9.9`" in (copy / mod.MANUAL).read_text(encoding="utf-8")


def test_new_feature_must_be_documented(copy):
    mod = _mod()
    _edit(copy / "restart/engine/src/ibkr_engine/features.py", "FEATURES = (\n", 'FEATURES = (\n    ("moon", "占星选股", "x", "", True),\n')
    assert any("占星选股" in p for p in mod.run(copy, write=False))


def test_rewritten_sentence_does_not_silently_pass(copy):
    mod = _mod()
    _edit(copy / mod.MANUAL, "正股开放全部", "正股可用")
    assert any("找不到规则" in p for p in mod.run(copy, write=False))


def test_tutorial_video_buttons_still_exist():
    """教程视频点到的按钮改名或删掉了，就要改 docs/tutorial 并重录。"""
    import re

    web = REPO / "restart/engine/src/ibkr_engine/web"
    ui = "\n".join(p.read_text(encoding="utf-8") for p in [*web.glob("templates/*.html"), *web.glob("static/*.js")])
    demo = (REPO / "docs/tutorial/tutorial.demo.ts").read_text(encoding="utf-8")
    labels = set(re.findall(r"(?:hasText: |name: |getByText\(|wiz\(|>> text=)'?([^',)]*[\u4e00-\u9fff][^',)]*)'", demo)) - {"长期国债"}
    assert len(labels) >= 15, labels
    missing = {t for t in labels if t not in ui}
    assert not missing, f"界面上找不到这些字：{missing}"
