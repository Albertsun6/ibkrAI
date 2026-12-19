"""全链路版本管理、发版脚本、接口透出与前后端展示专项测试。"""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from fastapi.testclient import TestClient

from ibkr_engine import __version__
from ibkr_engine.version_info import get_build_info, parse_changelog
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]
STATIC_DIR = ROOT / "src" / "ibkr_engine" / "web" / "static"
RELEASE_SCRIPT = REPO_ROOT / "scripts" / "release.py"


def _init_tmp_release_repo(base: Path, *, ver: str = "1.0.0") -> Path:
    (base / "restart" / "engine" / "src" / "ibkr_engine").mkdir(parents=True, exist_ok=True)
    (base / ".gitignore").write_text("*.log\nuntracked_ignored.txt\n", encoding="utf-8")
    (base / "VERSION").write_text(f"{ver}\n", encoding="utf-8")
    (base / "restart" / "engine" / "pyproject.toml").write_text(
        f'[project]\nname = "ibkr-engine"\nversion = "{ver}"\ndependencies = ["fastapi>=0.115.0"]\n',
        encoding="utf-8",
    )
    (base / "restart" / "engine" / "src" / "ibkr_engine" / "__init__.py").write_text(
        f'"""pkg"""\n__version__ = "{ver}"\n',
        encoding="utf-8",
    )
    (base / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n- 预备新增能力\n\n"
        f"## [{ver}] - 2026-12-08\n\n### Added\n- 初始正式版\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(base), "init"], check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", str(base), "config", "user.email", "ci@example.com"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(base), "config", "user.name", "CI"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(base), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(base), "commit", "-m", "init"], check=True, capture_output=True)
    return base


def test_version_single_source_consistency():
    ver_file = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
    py_text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^version\s*=\s*"([^"]+)"', py_text, flags=re.MULTILINE)
    assert m is not None
    cl_text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert ver_file == m.group(1) == __version__
    assert f"## [{ver_file}]" in cl_text

    proc = subprocess.run(
        [sys.executable, str(RELEASE_SCRIPT), "--root", str(REPO_ROOT), "check"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert f"version={ver_file}" in proc.stdout


def test_version_info_and_changelog_parser(tmp_path: Path):
    live_info = get_build_info(force_refresh=True)
    assert live_info["version"] == __version__
    assert live_info["tag"] == f"v{__version__}"
    assert isinstance(live_info["git_dirty"], bool)
    assert f"v{__version__}" in live_info["display"]

    parsed_real = parse_changelog(limit=5)
    assert any(item["version"] == __version__ for item in parsed_real)

    # 独立 git 仓库验证 git_dirty 精确性（忽略 .gitignore 与未跟踪文件）
    repo = _init_tmp_release_repo(tmp_path, ver="1.2.3")
    (repo / "untracked_ignored.txt").write_text("ignored", encoding="utf-8")
    (repo / "scratch_untracked.txt").write_text("untracked", encoding="utf-8")
    clean_info = get_build_info(repo_root=repo)
    assert clean_info["version"] == "1.2.3"
    assert len(clean_info["git_sha"]) == 7
    assert clean_info["git_dirty"] is False
    assert clean_info["display"] == f"v1.2.3 · {clean_info['git_sha']}"

    (repo / "VERSION").write_text("1.2.4\n", encoding="utf-8")
    dirty_info = get_build_info(repo_root=repo)
    assert dirty_info["git_dirty"] is True
    assert dirty_info["display"].endswith("*")

    custom_cl = repo / "CUSTOM_CHANGELOG.md"
    custom_cl.write_text(
        "# CL\n\n## [Unreleased]\n\n## [2.0.0] - 2026-12-09\n\n### Added\n- A1\n\n### Fixed\n- F1\n\n## [1.0.0] - 2026-12-01\n\n- Bare\n",
        encoding="utf-8",
    )
    entries = parse_changelog(custom_cl, limit=1)
    assert len(entries) == 1
    assert entries[0]["version"] == "2.0.0"
    assert entries[0]["date"] == "2026-12-09"
    assert [s["heading"] for s in entries[0]["sections"]] == ["Added", "Fixed"]

    all_entries = parse_changelog(custom_cl, limit=5)
    assert len(all_entries) == 2
    assert all_entries[1]["sections"][0]["items"] == ["Bare"]


def test_healthz_snapshot_and_api_version_route(engine):
    engine.start()
    client = TestClient(create_app(engine))

    r_hz = client.get("/healthz")
    assert r_hz.status_code == 200
    hz = r_hz.json()
    assert hz["version"] == __version__
    assert "git_sha" in hz and "version_display" in hz
    assert f"v{__version__}" in hz["version_display"]

    r_snap = client.get("/api/snapshot")
    assert r_snap.status_code == 200
    st = r_snap.json()["status"]
    assert st["version"] == __version__
    assert "git_sha" in st and "version_display" in st

    r_ver = client.get("/api/version?limit=999")
    assert r_ver.status_code == 200
    v_data = r_ver.json()
    assert v_data["ok"] is True
    assert v_data["version"] == __version__
    assert 1 <= len(v_data["changelog"]) <= 20
    assert any(item["version"] == __version__ for item in v_data["changelog"])

    r_html = client.get("/")
    assert r_html.status_code == 200
    html = r_html.text
    assert 'id="status-version-pill"' in html
    assert 'id="version-info-box"' in html
    assert f'data-version="{__version__}"' in html


def test_release_script_bump_and_tag_in_tmp_repo(tmp_path: Path):
    repo = _init_tmp_release_repo(tmp_path, ver="1.0.0")

    def _run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(RELEASE_SCRIPT), "--root", str(repo), *args],
            capture_output=True,
            text=True,
        )

    assert _run("check").returncode == 0

    # dry-run 不改盘
    r_dry = _run("bump", "patch", "--dry-run")
    assert r_dry.returncode == 0
    assert (repo / "VERSION").read_text(encoding="utf-8").strip() == "1.0.0"

    # bump patch (把 Unreleased 内容提升至 1.0.1)
    assert _run("bump", "patch", "--date", "2026-12-09", "--note", "修复测试边界").returncode == 0
    assert (repo / "VERSION").read_text(encoding="utf-8").strip() == "1.0.1"
    assert _run("check").returncode == 0
    cl_101 = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## [1.0.1] - 2026-12-09" in cl_101
    assert "预备新增能力" in cl_101 and "修复测试边界" in cl_101

    # bump minor & major
    assert _run("bump", "minor", "--date", "2026-12-10").returncode == 0
    assert (repo / "VERSION").read_text(encoding="utf-8").strip() == "1.1.0"
    assert _run("bump", "major", "--date", "2026-12-11").returncode == 0
    assert (repo / "VERSION").read_text(encoding="utf-8").strip() == "2.0.0"
    assert _run("check").returncode == 0

    # 非法或重复版本报错
    assert _run("bump", "bad-ver").returncode == 1
    assert _run("bump", "2.0.0").returncode == 1

    # 未提交改动下默认拒绝 tag，提交后创建 annotated tag 且拦截重复 tag
    assert _run("tag").returncode == 1
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "release 2.0.0"], check=True, capture_output=True)

    r_tag = _run("tag")
    assert r_tag.returncode == 0, r_tag.stderr or r_tag.stdout
    tags_out = subprocess.run(["git", "-C", str(repo), "tag", "-l"], capture_output=True, text=True, check=True)
    assert "v2.0.0" in tags_out.stdout.splitlines()
    assert _run("tag").returncode == 1


def test_frontend_status_version_and_changelog_in_node():
    node = shutil.which("node")
    assert node

    script = r"""
const fs = require("fs");
const vm = require("vm");

function mkEl(id) {
  return {
    id,
    textContent: "",
    innerHTML: "",
    hidden: id === "version-changelog-list",
    attrs: {},
    listeners: {},
    classList: {
      _set: new Set(),
      contains(c) { return this._set.has(c); },
      toggle(c, on) { if (on) this._set.add(c); else this._set.delete(c); },
      add(c) { this._set.add(c); },
      remove(c) { this._set.delete(c); },
    },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    addEventListener(n, fn) { (this.listeners[n] = this.listeners[n] || []).push(fn); },
    querySelectorAll() { return []; },
  };
}

const ids = [
  "desk-status", "status-version-pill", "version-info-box",
  "version-tag-badge", "version-meta", "version-toggle-btn", "version-changelog-list"
];
const els = {};
ids.forEach((id) => { els[id] = mkEl(id); });

const window = {
  location: { hash: "#picks" },
  document: {
    readyState: "complete",
    getElementById(id) { return els[id] || null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    addEventListener() {},
  },
  fetch() {
    return Promise.resolve({
      ok: true,
      json() {
        return Promise.resolve({
          ok: true,
          version: "1.0.0",
          tag: "v1.0.0",
          git_sha: "86c6eab",
          git_commit_date: "2026-12-08",
          git_dirty: false,
          display: "v1.0.0 · 86c6eab",
          changelog: [
            {
              version: "1.0.0",
              date: "2026-12-08",
              sections: [{ heading: "Added", items: ["<script>alert('xss')</script>"] }]
            }
          ]
        });
      }
    });
  }
};
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), window);

// 1) 无版本属性时不输出 ver-badge（兼容老测）
els["desk-status"].setAttribute("data-connected", "1");
window.DeskPicksData.renderStatus();
if (els["desk-status"].innerHTML.includes("ver-badge")) {
  throw new Error("unexpected ver-badge when version attrs empty");
}

// 2) 有版本属性时在底栏左侧输出转义后的 ver-badge
els["desk-status"].setAttribute("data-version-display", "v1.0.0 · '86c6eab'");
window.DeskPicksData.renderStatus();
if (!els["desk-status"].innerHTML.includes('class="ver-badge mono"') || !els["desk-status"].innerHTML.includes("&#39;86c6eab&#39;")) {
  throw new Error("missing escaped ver-badge: " + els["desk-status"].innerHTML);
}

// 3) 展开/收起更新日志 & XSS 转义
window.StatusAudit.onPage("status");
const clickFns = els["version-toggle-btn"].listeners.click || [];
if (!clickFns.length) throw new Error("toggle button listener missing");
clickFns[0]();
if (els["version-changelog-list"].hidden !== false || els["version-toggle-btn"].textContent !== "收起更新日志") {
  throw new Error("changelog did not expand");
}
clickFns[0]();
if (els["version-changelog-list"].hidden !== true || els["version-toggle-btn"].textContent !== "展开更新日志") {
  throw new Error("changelog did not collapse");
}

Promise.resolve().then(() => Promise.resolve()).then(() => {
  if (!els["version-meta"].textContent.includes("86c6eab")) {
    throw new Error("version-meta not updated: " + els["version-meta"].textContent);
  }
  const html = els["version-changelog-list"].innerHTML;
  if (html.includes("<script>") || !html.includes("&lt;script&gt;alert(&#39;xss&#39;)&lt;/script&gt;")) {
    throw new Error("XSS escape failed in changelog: " + html);
  }
  console.log("ok");
});
"""
    proc = subprocess.run(
        [
            node,
            "-e",
            script,
            str(STATIC_DIR / "desk-core.js"),
            str(STATIC_DIR / "desk-picks-data.js"),
            str(STATIC_DIR / "status-audit.js"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_release_checks_and_bumps_root_readme_version(tmp_path: Path):
    repo = _init_tmp_release_repo(tmp_path, ver="1.0.0")
    readme = repo / "README.md"
    readme.write_text("# Demo\n\n架构说明（`ADR-0001`–`ADR-0031`，当前版本 `v1.0.0`）。\n", encoding="utf-8")

    def _run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(RELEASE_SCRIPT), "--root", str(repo), *args],
            capture_output=True,
            text=True,
        )

    assert _run("check").returncode == 0

    # README 版本漂移 -> check 必须报错
    readme.write_text("# Demo\n\n架构说明（`ADR-0001`–`ADR-0031`，当前版本 `v0.9.0`）。\n", encoding="utf-8")
    bad = _run("check")
    assert bad.returncode == 1
    assert "README.md" in (bad.stderr + bad.stdout)

    # 恢复一致后 dry-run 不修改磁盘，正式 bump 自动同步 README.md
    readme.write_text("# Demo\n\n架构说明（`ADR-0001`–`ADR-0031`，当前版本 `v1.0.0`）。\n", encoding="utf-8")
    dry = _run("bump", "patch", "--dry-run")
    assert dry.returncode == 0
    assert "`v1.0.0`" in readme.read_text(encoding="utf-8")

    bumped = _run("bump", "patch", "--date", "2026-12-19", "--note", "同步 README")
    assert bumped.returncode == 0, bumped.stderr
    assert "`v1.0.1`" in readme.read_text(encoding="utf-8")
    assert _run("check").returncode == 0
