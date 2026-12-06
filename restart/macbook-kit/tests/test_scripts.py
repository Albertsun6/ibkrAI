"""改动 7、8：电源脚本 / 恢复脚本 / 安装卸载脚本（shellcheck + dry-run + 桩 pmset/defaults）。

box 是 Linux，没有真的 pmset、defaults、launchctl：这里用桩程序记录调用，只验证脚本逻辑。
真实效果要在峰哥 Mac 上（批准后）验证。
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
SH = sorted(SCRIPTS.glob("*.sh"))

CUSTOM = """Battery Power:
 lidwake              1
 displaysleep         2
 sleep                1
 disksleep            10
AC Power:
 lidwake              1
 displaysleep         10
 autorestart          0
 sleep                1 (sleep prevented by powerd)
 disksleep            10
"""


def shellcheck_bin():
    venv = ROOT / ".venv" / "bin" / "shellcheck"
    return str(venv) if venv.exists() else shutil.which("shellcheck")


@pytest.mark.skipif(shellcheck_bin() is None, reason="没有 shellcheck")
@pytest.mark.parametrize("script", SH, ids=[p.name for p in SH])
def test_shellcheck_clean(script):
    r = subprocess.run([shellcheck_bin(), "-x", str(script)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def make_stubs(tmp: Path, with_autorestart: bool) -> dict[str, str]:
    bin_dir = tmp / "bin"
    bin_dir.mkdir()
    log = tmp / "calls.log"
    cap = " displaysleep\n disksleep\n sleep\n" + (" autorestart\n" if with_autorestart else "")
    (tmp / "custom.txt").write_text(CUSTOM)
    (tmp / "cap.txt").write_text("Capabilities for AC Power:\n" + cap)
    (bin_dir / "pmset").write_text(
        f"""#!/usr/bin/env bash
echo "pmset $*" >> {log}
if [[ "$1 $2" == "-g custom" ]]; then cat {tmp}/custom.txt; fi
if [[ "$1 $2" == "-g cap" ]]; then cat {tmp}/cap.txt; fi
exit 0
"""
    )
    (bin_dir / "defaults").write_text(
        f"""#!/usr/bin/env bash
echo "defaults $*" >> {log}
if [[ "$1" == read && "$3" == AutomaticDownload ]]; then echo 1; exit 0; fi
if [[ "$1" == read ]]; then exit 1; fi
exit 0
"""
    )
    for f in bin_dir.iterdir():
        f.chmod(0o755)
    root = tmp / "ai-stock"
    root.mkdir()
    env = dict(os.environ)
    env.update(FENGGE_PMSET=str(bin_dir / "pmset"), FENGGE_DEFAULTS=str(bin_dir / "defaults"), FENGGE_ROOT=str(root))
    env.pop("SUDO_USER", None)
    return env


def calls(tmp: Path) -> list[str]:
    p = tmp / "calls.log"
    return p.read_text().splitlines() if p.exists() else []


def power(tmp, env, *args, script="macbook-power.sh"):
    return subprocess.run(["bash", str(SCRIPTS / script), *args], env=env, capture_output=True, text=True)


def test_power_refuses_without_root(tmp_path):
    env = make_stubs(tmp_path, True)
    env["FENGGE_TEST_EUID"] = "501"
    r = power(tmp_path, env)
    assert r.returncode == 1 and "sudo" in r.stderr
    assert calls(tmp_path) == []


def test_power_dry_run_changes_nothing(tmp_path):
    env = make_stubs(tmp_path, True)
    env["FENGGE_TEST_EUID"] = "501"  # dry-run 不需要 root
    r = power(tmp_path, env, "--dry-run")
    assert r.returncode == 0, r.stderr
    writes = [c for c in calls(tmp_path) if " -g " not in f" {c} " and not c.startswith("defaults read")]
    assert writes == []
    assert not (tmp_path / "ai-stock" / "backup").exists()
    assert "+ " in r.stdout and "sleep 0 disksleep 0" in r.stdout


def test_power_applies_and_backs_up_with_autorestart(tmp_path):
    env = make_stubs(tmp_path, True)
    env["FENGGE_TEST_EUID"] = "0"
    r = power(tmp_path, env)
    assert r.returncode == 0, r.stderr
    c = calls(tmp_path)
    assert c.index("pmset -g custom") < c.index("pmset -a sleep 0 disksleep 0")  # 先备份再改
    assert "pmset -a autorestart 1" in c
    assert "defaults write /Library/Preferences/com.apple.SoftwareUpdate AutomaticallyInstallMacOSUpdates -bool false" in c
    assert "defaults write /Library/Preferences/com.apple.commerce AutoUpdate -bool false" in c
    assert not any("displaysleep" in x and "-a" in x for x in c)  # 显示器照常睡
    assert not any(k in " ".join(c) for k in ("hibernatemode", "standby", "powernap"))
    backup = tmp_path / "ai-stock" / "backup"
    raw = list(backup.glob("pmset-custom-*.txt"))
    assert raw and raw[0].read_text().strip() == CUSTOM.strip()
    env_text = (backup / "power-latest.env").read_text()
    assert "AC_sleep=1" in env_text and "BATT_disksleep=10" in env_text and "AC_autorestart=0" in env_text
    assert "SU_AutomaticDownload=1" in env_text and "SU_CriticalUpdateInstall=unset" in env_text
    assert "系统设置 → 通用 → 软件更新" in r.stdout


def test_power_skips_autorestart_when_unsupported(tmp_path):
    env = make_stubs(tmp_path, False)
    env["FENGGE_TEST_EUID"] = "0"
    r = power(tmp_path, env)
    assert r.returncode == 0, r.stderr
    assert not any("autorestart" in x for x in calls(tmp_path) if not x.startswith("pmset -g"))
    assert "跳过" in r.stdout and "autorestart" in r.stdout


def test_power_requires_ai_stock_dir(tmp_path):
    env = make_stubs(tmp_path, True)
    env["FENGGE_TEST_EUID"] = "0"
    env["FENGGE_ROOT"] = str(tmp_path / "missing")
    r = power(tmp_path, env)
    assert r.returncode == 1


def test_restore_round_trip(tmp_path):
    env = make_stubs(tmp_path, True)
    env["FENGGE_TEST_EUID"] = "0"
    assert power(tmp_path, env).returncode == 0
    (tmp_path / "calls.log").unlink()
    dry = power(tmp_path, env, "--dry-run", script="macbook-power-restore.sh")
    assert dry.returncode == 0 and calls(tmp_path) == []
    r = power(tmp_path, env, script="macbook-power-restore.sh")
    assert r.returncode == 0, r.stderr
    c = calls(tmp_path)
    assert "pmset -b sleep 1" in c and "pmset -b disksleep 10" in c
    assert "pmset -c sleep 1" in c and "pmset -c disksleep 10" in c
    assert "pmset -a autorestart 0" in c
    assert "defaults write /Library/Preferences/com.apple.SoftwareUpdate AutomaticDownload -bool true" in c
    assert "defaults delete /Library/Preferences/com.apple.SoftwareUpdate AutomaticallyInstallMacOSUpdates" in c


def test_restore_does_not_execute_backup_content(tmp_path):
    env = make_stubs(tmp_path, True)
    env["FENGGE_TEST_EUID"] = "0"
    backup = tmp_path / "ai-stock" / "backup"
    backup.mkdir()
    marker = tmp_path / "pwned"
    (backup / "power-latest.env").write_text(f"AC_sleep=$(touch {marker})\nBATT_sleep=1;touch {marker}\n")
    r = power(tmp_path, env, script="macbook-power-restore.sh")
    assert r.returncode == 0
    assert not marker.exists()
    assert not any("sleep" in x for x in calls(tmp_path))


# ---------- 安装 / 卸载 ----------
@pytest.fixture
def fake_home(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "ai-stock").symlink_to(ROOT)
    env = dict(os.environ, HOME=str(home))
    return home, env


ALLOWED_PREFIXES = ("ai-stock", ".local/bin/claude", "Library/LaunchAgents/com.fengge.", "Library/LaunchAgents")


def _check_paths(out: str, home: Path):
    for line in out.splitlines():
        if not line.startswith("+ "):
            continue
        for tok in line[2:].replace("'", " ").split():
            if tok.startswith(str(home)):
                rel = tok[len(str(home)) + 1:]
                assert rel.startswith(ALLOWED_PREFIXES), line
                if rel.startswith("Library/LaunchAgents/"):
                    assert rel.startswith("Library/LaunchAgents/com.fengge."), line
            elif tok.startswith("/") and not tok.startswith(str(ROOT)):
                pytest.fail(f"动到了允许范围以外的路径：{line}")


def test_install_dry_run_all(fake_home):
    home, env = fake_home
    tools_existed = (ROOT / "tools").exists()  # 在真正装过的目录里跑测试时 tools/ 已存在
    r = subprocess.run(["bash", str(home / "ai-stock/scripts/install.sh"), "--dry-run", "all"], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "演练模式" in out
    assert "brew" not in out.lower()
    for bad in ("kill ", "pkill", "killall", ">> ", "chsh", "sudo "):
        assert bad not in out, bad
    assert "UV_UNMANAGED_INSTALL" in out or "uv 已在" in out
    assert "https://claude.ai/install.sh" in out
    assert "launchctl bootstrap" in out
    _check_paths(out, home)
    # dry-run 不应产生任何文件
    assert (ROOT / "tools").exists() == tools_existed
    assert not (home / "Library").exists()
    assert not (home / ".local").exists()


def test_install_skips_claude_if_present(fake_home):
    home, env = fake_home
    claude = home / ".local/bin/claude"
    claude.parent.mkdir(parents=True)
    claude.write_text("#!/bin/sh\necho 9.9.9\n")
    claude.chmod(0o755)
    r = subprocess.run(["bash", str(home / "ai-stock/scripts/install.sh"), "--dry-run", "claude"], env=env, capture_output=True, text=True)
    assert r.returncode == 0
    assert "跳过安装" in r.stdout and "claude.ai/install.sh" not in r.stdout


def test_install_refuses_wrong_location(tmp_path):
    env = dict(os.environ, HOME=str(tmp_path))
    env.pop("FENGGE_ALLOW_ANY_ROOT", None)
    r = subprocess.run(["bash", str(SCRIPTS / "install.sh"), "--dry-run", "base"], env=env, capture_output=True, text=True)
    assert r.returncode == 1 and "~/ai-stock" in r.stderr


def test_uninstall_dry_run_only_touches_fengge(fake_home):
    home, env = fake_home
    agents = home / "Library/LaunchAgents"
    agents.mkdir(parents=True)
    (agents / "com.fengge.web.plist").write_text("x")
    (agents / "com.other.app.plist").write_text("x")
    r = subprocess.run(["bash", str(home / "ai-stock/scripts/uninstall.sh"), "--dry-run", "--remove-claude", "--purge"],
                       env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "com.fengge.web" in r.stdout and "com.other.app" not in r.stdout
    assert "不是本包装的" in r.stdout  # 没有安装标记就不删 claude
    assert f"rm -rf {home}/ai-stock" in r.stdout
    assert (agents / "com.fengge.web.plist").exists()  # dry-run 没删
    _check_paths(r.stdout, home)


def test_uninstall_purge_needs_yes(fake_home):
    home, env = fake_home
    r = subprocess.run(["bash", str(home / "ai-stock/scripts/uninstall.sh"), "--purge"], env=dict(env, PATH="/usr/bin:/bin"),
                       capture_output=True, text=True)
    # launchctl 在 Linux 上不存在，bootout 用 || true 容忍；没有 --yes 必须拒绝删除
    assert r.returncode == 1 and "--yes" in r.stderr
    assert ROOT.exists()


def test_install_launchd_refuses_outside_mac_root():
    r = subprocess.run(["bash", str(SCRIPTS / "install_launchd.sh")], capture_output=True, text=True)
    assert r.returncode == 1 and "拒绝安装" in r.stderr
