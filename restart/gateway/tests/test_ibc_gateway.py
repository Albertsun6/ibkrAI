"""IBC 安装脚本、配置渲染和 2FA 钩子。不登录，不启动 Gateway。"""

from __future__ import annotations

import os
import plistlib
import shutil
import socket
import stat
import subprocess
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
SCRIPTS = ROOT / "scripts"
TEMPLATE = ROOT / "config" / "config.ini.template"
CANARY = "CanarySecret\\Value 99"
CANARY_USER = "canary-user"


def _run(args: list[str], env: dict[str, str] | None = None, **kwargs) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(args, check=False, capture_output=True, text=True, env=merged, **kwargs)


def _render(tmp_path: Path, password: str = CANARY, **kwargs: str) -> tuple[Path, subprocess.CompletedProcess[str]]:
    out = tmp_path / "config.ini"
    cmd = [
        "python3",
        str(SCRIPTS / "render_config.py"),
        "--template",
        str(TEMPLATE),
        "--output",
        str(out),
        "--api-port",
        kwargs.get("api_port", "4001"),
        "--trading-mode",
        kwargs.get("trading_mode", "live"),
        "--read-only-api",
        kwargs.get("read_only_api", ""),
        "--auto-restart-time",
        kwargs.get("auto_restart", "12:15 PM"),
        "--cold-restart-time",
        kwargs.get("cold_restart", "15:00"),
        "--relogin-after-2fa",
        kwargs.get("relogin", "yes"),
        "--two-fa-timeout",
        kwargs.get("timeout", "180"),
        "--two-fa-exit-interval",
        kwargs.get("exit_interval", "60"),
    ]
    env = {"IBC_RENDER_LOGIN_ID": CANARY_USER, "IBC_RENDER_PASSWORD": password}
    proc = _run(cmd, env=env)
    return out, proc


def _values(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in text.splitlines():
        left, sep, right = line.partition("=")
        if sep and left and not line.startswith("#"):
            found[left] = right
    return found


def test_template_has_no_password_and_documents_readonly() -> None:
    text = TEMPLATE.read_text(encoding="utf-8")
    assert "demouser" not in text
    assert "edemo" not in text
    assert "IbPassword=" in text
    assert "IbLoginId=" in text
    values = _values(text)
    assert values["IbPassword"] == ""
    assert values["IbLoginId"] == ""
    assert values["ReadOnlyApi"] == ""
    assert values["TrustedTwsApiClientIPs"] == ""
    assert "Read-Only" in text or "ReadOnlyApi" in text
    assert "不改" in text


def test_render_writes_password_only_in_file_and_forces_safe_defaults(tmp_path: Path) -> None:
    out, proc = _render(tmp_path, password=CANARY)
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, combined
    assert CANARY not in combined
    assert "CanarySecret" not in combined
    assert "密码没有打印" in proc.stdout
    mode = stat.S_IMODE(out.stat().st_mode)
    assert mode == 0o600
    text = out.read_text(encoding="latin-1")
    assert CANARY not in combined
    values = _values(text)
    assert values["IbPassword"] == "CanarySecret\\\\Value 99"
    assert values["IbLoginId"] == CANARY_USER
    assert values["OverrideTwsApiPort"] == "4001"
    assert values["ReadOnlyApi"] == ""
    assert values["ReadOnlyLogin"] == "no"
    assert values["TrustedTwsApiClientIPs"] == ""
    assert values["AcceptIncomingConnectionAction"] == "reject"
    assert values["ReloginAfterSecondFactorAuthenticationTimeout"] == "yes"
    assert values["SecondFactorAuthenticationTimeout"] == "180"
    assert values["SecondFactorAuthenticationExitInterval"] == "60"
    assert values["ExitAfterSecondFactorAuthenticationTimeout"] == "no"
    assert values["AutoRestartTime"] == "12:15 PM"
    assert values["ColdRestartTime"] == "15:00"
    assert values["AutoLogoffTime"] == ""
    assert values["TradingMode"] == "live"
    assert values["FIX"] == "no"
    assert values["OverrideTwsMasterClientID"] == ""
    assert "需要手机" not in text
    text.encode("latin-1")


def test_render_readonly_only_when_asked(tmp_path: Path) -> None:
    out_yes, proc_yes = _render(tmp_path, read_only_api="yes")
    assert proc_yes.returncode == 0
    assert _values(out_yes.read_text(encoding="latin-1"))["ReadOnlyApi"] == "yes"
    out_no, proc_no = _render(tmp_path, read_only_api="no")
    assert proc_no.returncode == 0
    assert _values(out_no.read_text(encoding="latin-1"))["ReadOnlyApi"] == "no"
    _out_bad, proc_bad = _render(tmp_path, read_only_api="true")
    assert proc_bad.returncode != 0
    assert CANARY not in proc_bad.stdout + proc_bad.stderr


def test_render_rejects_password_on_argv(tmp_path: Path) -> None:
    proc = _run(
        [
            "python3",
            str(SCRIPTS / "render_config.py"),
            "--template",
            str(TEMPLATE),
            "--output",
            str(tmp_path / "x.ini"),
            "--password",
            CANARY,
        ]
    )
    assert proc.returncode == 2
    assert CANARY not in proc.stdout + proc.stderr


def test_render_leading_space_and_newline(tmp_path: Path) -> None:
    out, proc = _render(tmp_path, password="  ab")
    assert proc.returncode == 0, proc.stderr
    assert _values(out.read_text(encoding="latin-1"))["IbPassword"] == "\\ \\ ab"
    _out, bad = _render(tmp_path, password="a\nb")
    assert bad.returncode != 0
    assert "a\nb" not in bad.stdout + bad.stderr


def test_set_credentials_refuses_argv_password() -> None:
    proc = _run(["bash", str(SCRIPTS / "set-credentials.sh"), CANARY_USER, CANARY])
    assert proc.returncode == 2
    blob = proc.stdout + proc.stderr
    assert CANARY not in blob
    assert "CanarySecret" not in blob
    text = (SCRIPTS / "set-credentials.sh").read_text(encoding="utf-8")
    assert "read -r -s" in text
    assert 'echo "$pass"' not in text
    assert 'echo "$IBC_RENDER_PASSWORD"' not in text


def test_scripts_do_not_echo_secret_variables() -> None:
    for path in SCRIPTS.glob("*.sh"):
        text = path.read_text(encoding="utf-8")
        assert 'echo "$pass"' not in text
        assert 'echo "$IBC_RENDER_PASSWORD"' not in text
        assert 'echo "$value"' not in text
        assert "--password" not in text or "不要把" in text


def test_plist_keepalive_and_no_secrets(tmp_path: Path) -> None:
    support = tmp_path / "support dir"
    env = {"IBKR_IBC_SUPPORT": str(support), "HOME": str(tmp_path)}
    proc = _run(["bash", str(SCRIPTS / "install-launchd.sh"), "--dry-run"], env=env)
    assert proc.returncode == 0, proc.stderr
    assert CANARY not in proc.stdout
    assert "IbPassword" not in proc.stdout
    raw = proc.stdout.split("：", 1)[1]
    raw = raw[raw.find("<?xml") :]
    data = plistlib.loads(raw.encode("utf-8"))
    assert data["Label"] == "com.fengge.ibkr-gateway"
    assert data["RunAtLoad"] is True
    assert data["KeepAlive"] is True
    assert data["ThrottleInterval"] == 30
    assert data["LimitLoadToSessionType"] == ["Aqua"]
    assert data["EnvironmentVariables"]["IBC_LAUNCHED_BY_LAUNCHD"] == "1"
    assert data["EnvironmentVariables"]["IBC_MACHINE_ID"] == "unset"
    assert "__MACHINE_ID__" not in proc.stdout
    assert data["ProgramArguments"][0] == "/bin/bash"
    assert data["ProgramArguments"][1].endswith("/restart/gateway/scripts/start.sh")
    assert data["WorkingDirectory"] == str(support)
    assert "__START_SCRIPT__" not in proc.stdout
    joined = " ".join(data["ProgramArguments"]) + data["WorkingDirectory"]
    assert "ibkr-gateway.ibc" not in joined
    for key in data["EnvironmentVariables"]:
        assert "PASS" not in key.upper()


def test_bash_syntax() -> None:
    scripts = sorted(str(path) for path in SCRIPTS.glob("*.sh"))
    assert scripts
    for script in scripts:
        proc = _run(["bash", "-n", script])
        assert proc.returncode == 0, f"{script}: {proc.stdout}{proc.stderr}"


def test_shellcheck() -> None:
    if shutil.which("shellcheck") is None:
        pytest.skip("本机未安装 shellcheck，由 CI ubuntu-latest 强制执行")
    scripts = sorted(str(path) for path in SCRIPTS.glob("*.sh"))
    proc = _run(["shellcheck", "-x", *scripts])
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_install_is_idempotent(tmp_path: Path) -> None:
    apps = tmp_path / "Applications"
    (apps / "IB Gateway 10.37" / "jars").mkdir(parents=True)
    (apps / "IB Gateway 10.45" / "jars").mkdir(parents=True)
    zip_path = tmp_path / "ibc.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("version", "3.24.2\n")
        archive.writestr("IBC.jar", b"not-a-real-jar")
        archive.writestr("scripts/ibcstart.sh", "#!/bin/bash\necho ibc\n")
    support = tmp_path / "support"
    env = {
        "IBKR_IBC_SUPPORT": str(support),
        "IBC_ZIP": str(zip_path),
        "IBC_TWS_PATH": str(apps),
        "HOME": str(tmp_path),
    }
    first = _run(["bash", str(SCRIPTS / "install.sh")], env=env)
    assert first.returncode == 0, first.stderr
    assert "10.45" in first.stdout
    assert (support / "ibc" / "IBC.jar").is_file()
    assert os.access(support / "ibc" / "scripts" / "ibcstart.sh", os.X_OK)
    marker = support / "ibc" / "KEEP"
    marker.write_text("keep", encoding="utf-8")
    second = _run(["bash", str(SCRIPTS / "install.sh")], env=env)
    assert second.returncode == 0, second.stderr
    assert "跳过下载" in second.stdout
    assert marker.read_text(encoding="utf-8") == "keep"
    (support / "ibc" / "version").write_text("0\n", encoding="utf-8")
    third = _run(["bash", str(SCRIPTS / "install.sh")], env=env)
    assert third.returncode == 0, third.stderr
    assert "跳过下载" not in third.stdout
    assert not marker.exists()
    assert (support / "ibc" / "version").read_text(encoding="utf-8").strip() == "3.24.2"


def test_install_rejects_zip_version_mismatch(tmp_path: Path) -> None:
    zip_path = tmp_path / "bad.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("version", "9.9.9\n")
        archive.writestr("IBC.jar", b"x")
        archive.writestr("scripts/ibcstart.sh", "#!/bin/bash\n")
    support = tmp_path / "support"
    proc = _run(
        ["bash", str(SCRIPTS / "install.sh")],
        env={"IBKR_IBC_SUPPORT": str(support), "IBC_ZIP": str(zip_path), "HOME": str(tmp_path)},
    )
    assert proc.returncode != 0
    assert "9.9.9" in proc.stderr
    assert not (support / "ibc" / "IBC.jar").exists()


def test_start_render_only_hides_password(tmp_path: Path) -> None:
    support = tmp_path / "support"
    proc = _run(
        ["bash", str(SCRIPTS / "start.sh"), "--render-only"],
        env={
            "HOME": str(tmp_path),
            "IBKR_IBC_SUPPORT": str(support),
            "IBC_RENDER_LOGIN_ID": CANARY_USER,
            "IBC_RENDER_PASSWORD": CANARY,
        },
    )
    blob = proc.stdout + proc.stderr
    assert proc.returncode == 0, blob
    assert "CanarySecret" not in blob
    text = (support / "config.ini").read_text(encoding="latin-1")
    assert "CanarySecret\\\\Value 99" in text
    assert stat.S_IMODE((support / "config.ini").stat().st_mode) == 0o600


def test_gitignore_covers_generated_config() -> None:
    proc = _run(["git", "check-ignore", "-q", "restart/gateway/config/config.ini"], cwd=REPO)
    assert proc.returncode == 0
    template = _run(["git", "check-ignore", "-q", "restart/gateway/config/config.ini.template"], cwd=REPO)
    assert template.returncode != 0
    secret = _run(["git", "check-ignore", "-q", "restart/gateway/local.credentials"], cwd=REPO)
    assert secret.returncode == 0


def test_2fa_hook_and_login_hold(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("watch_2fa", SCRIPTS / "watch_2fa.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    status = tmp_path / "status"
    events = tmp_path / "logs" / "gateway-events.log"
    watcher = module.Watcher(status, events, max_failures=3, window_sec=900)
    moment = datetime(2026, 10, 4, 23, 48, tzinfo=datetime.now().astimezone().tzinfo)
    poisoned = "Second Factor Authentication initiated " + CANARY
    assert watcher.apply_line(poisoned, moment) is None
    assert watcher.apply_line("Second Factor Authentication initiated", moment) == "needs-2fa"
    hook = (status / "needs-2fa").read_text(encoding="utf-8")
    assert "需要手机 IBKR App 确认登录（2FA）" in hook
    assert CANARY not in hook
    assert CANARY not in events.read_text(encoding="utf-8")
    later = moment + timedelta(seconds=10)
    assert watcher.apply_line("Re-login after second factor authentication timeout in 5 second", later) == "needs-2fa"
    assert "since=2026-10-04T23:48:00" in (status / "needs-2fa").read_text(encoding="utf-8")
    assert watcher.apply_line("Login has already completed - no need for IBC to exit", later) == "running"
    assert not (status / "needs-2fa").exists()
    assert not (status / "needs-2fa.json").exists()

    watcher2 = module.Watcher(status, events, max_failures=3, window_sec=900)
    base = moment
    assert watcher2.apply_line("Login failed", base) == "login-failed"
    assert watcher2.apply_line("Login failed", base + timedelta(seconds=5)) == "login-failed"
    assert watcher2.apply_line("Login failed extra " + CANARY, base) is None
    assert watcher2.apply_line("Login failed", base + timedelta(seconds=10)) == "hold"
    hold = (status / "hold").read_text(encoding="utf-8")
    assert "暂停自动重试" in hold
    assert CANARY not in events.read_text(encoding="utf-8")
    assert "Too many" not in hold
    watcher3 = module.Watcher(tmp_path / "other", events, max_failures=3, window_sec=900)
    assert watcher3.apply_line("Too many failed login attempts. Please wait 2 minutes", moment) == "hold"


def test_port_check_sees_local_listener() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("watch_2fa_port", SCRIPTS / "watch_2fa.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    try:
        assert module.port_open(port) is True
        proc = _run(["python3", str(SCRIPTS / "watch_2fa.py"), "--check-port", str(port)])
        assert proc.returncode == 0
    finally:
        server.close()
    closed = _run(["python3", str(SCRIPTS / "watch_2fa.py"), "--check-port", "1"])
    assert closed.returncode == 1


def test_restore_renamed_app_and_detect(tmp_path: Path) -> None:
    apps = tmp_path / "Applications"
    renamed = apps / "IB Gateway 10.45" / "IB Gateway 10.45-1.app"
    renamed.mkdir(parents=True)
    proc = _run(
        [
            "bash",
            "-c",
            'source "$1"; detect_gateway_major "$2"; restore_renamed_gateway_app "$2" 10.45',
            "bash",
            str(SCRIPTS / "lib.sh"),
            str(apps),
        ]
    )
    assert proc.returncode == 0, proc.stderr
    assert "10.45" in proc.stdout
    assert (apps / "IB Gateway 10.45" / "IB Gateway 10.45.app").is_dir()
    assert not renamed.exists()


def test_status_does_not_print_config(tmp_path: Path) -> None:
    support = tmp_path / "support"
    (support / "status").mkdir(parents=True)
    secret = support / "config.ini"
    secret.write_text("IbPassword=" + CANARY + "\n", encoding="utf-8")
    os.chmod(secret, 0o600)
    proc = _run(
        ["bash", str(SCRIPTS / "status.sh")],
        env={"HOME": str(tmp_path), "IBKR_IBC_SUPPORT": str(support), "IBC_TWS_SETTINGS_PATH": str(tmp_path / "Jts")},
    )
    blob = proc.stdout + proc.stderr
    assert proc.returncode == 0, blob
    assert "CanarySecret" not in blob
    assert "内容不在这里显示" in proc.stdout
    text = (SCRIPTS / "status.sh").read_text(encoding="utf-8")
    assert 'cat "$CFG"' not in text
    assert "cat \"${SUPPORT}/config.ini\"" not in text


def test_ibc_env_version_matches_download_url() -> None:
    text = (ROOT / "ibc.env").read_text(encoding="utf-8")
    values: dict[str, str] = {}
    for line in text.splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key] = val.strip().strip('"')
    assert values["IBC_VERSION"] in values["IBC_DOWNLOAD_URL"]
    assert values["IBC_DOWNLOAD_URL"].endswith(f"IBCMacos-{values['IBC_VERSION']}.zip")
    assert values["IBC_READ_ONLY_API"] == ""
    assert values["IBC_API_PORT"] == "4001"
    assert values["IBC_RELOGIN_AFTER_2FA_TIMEOUT"] == "yes"


def test_ibc_env_qr_2fa_and_1054_defaults() -> None:
    text = (ROOT / "ibc.env").read_text(encoding="utf-8")
    values: dict[str, str] = {}
    for line in text.splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key] = val.strip().strip('"')
    assert values["IBC_TWS_MAJOR_VERSION"] == "10.54"
    assert values["IBC_2FA_TIMEOUT_SECONDS"] == "180"
    assert values["IBC_2FA_EXIT_INTERVAL_SECONDS"] == "180"
    assert values["IBC_ENFORCE_ENGLISH_LOCALE"] == "yes"
    assert values["IBC_CLEAR_JTS_PROXY"] == "yes"


def test_sanitize_jts_ini(tmp_path: Path) -> None:
    ini = tmp_path / "jts.ini"
    original = (
        "[IBGateway]\r\n"
        "TrustedIPs=127.0.0.1\r\n"
        "\r\n"
        "[Logon]\r\n"
        "Locale=zh_CN\r\n"
        "uki=CanarySecret\r\n"
        "tradingMode=l\r\n"
        "\r\n"
        "[Communication]\r\n"
        "HttpProxyHost=127.0.0.1\r\n"
        "Peer=hdc1.ibllc.com:4001\r\n"
        "HttpProxyPort=7897\r\n"
        "Region=us\r\n"
    )
    ini.write_bytes(original.encode("utf-8"))
    os.chmod(ini, 0o600)

    script = SCRIPTS / "sanitize_jts_ini.py"
    proc = _run(
        [
            "python3",
            str(script),
            "--jts-ini",
            str(ini),
            "--enforce-english",
            "yes",
            "--clear-proxy",
            "yes",
        ]
    )
    blob = proc.stdout + proc.stderr
    assert proc.returncode == 0, blob
    assert "CanarySecret" not in blob
    assert "127.0.0.1:7897" not in blob

    updated_bytes = ini.read_bytes()
    assert b"\r\n" in updated_bytes
    assert b"\r\n" == updated_bytes.splitlines(keepends=True)[0][-2:]
    updated = updated_bytes.decode("utf-8")
    assert "Locale=en\r\n" in updated
    assert "Locale=zh_CN" not in updated
    assert "HttpProxyHost" not in updated
    assert "HttpProxyPort" not in updated
    assert "Peer=hdc1.ibllc.com:4001\r\n" in updated
    assert "Region=us\r\n" in updated
    assert "TrustedIPs=127.0.0.1\r\n" in updated
    assert "uki=CanarySecret\r\n" in updated

    bak = tmp_path / "jts.ini.bak"
    assert bak.is_file()
    assert stat.S_IMODE(bak.stat().st_mode) == 0o600
    assert bak.read_bytes() == original.encode("utf-8")

    # 幂等复跑不破坏备份内容也不报错
    proc2 = _run(
        [
            "python3",
            str(script),
            "--jts-ini",
            str(ini),
            "--enforce-english",
            "yes",
            "--clear-proxy",
            "yes",
        ]
    )
    assert proc2.returncode == 0, proc2.stdout + proc2.stderr
    assert ini.read_bytes() == updated_bytes

    # 文件不存在时安全退出 0
    missing = tmp_path / "missing.ini"
    proc3 = _run(
        [
            "python3",
            str(script),
            "--jts-ini",
            str(missing),
            "--enforce-english",
            "yes",
            "--clear-proxy",
            "yes",
        ]
    )
    assert proc3.returncode == 0, proc3.stdout + proc3.stderr


def test_dynamic_gateway_version_upgrade(tmp_path: Path) -> None:
    apps = tmp_path / "Applications"
    (apps / "IB Gateway 10.53" / "jars").mkdir(parents=True)
    (apps / "IB Gateway 10.54" / "jars").mkdir(parents=True)
    (apps / "IB Gateway 10.55" / "jars").mkdir(parents=True)
    support = tmp_path / "support"
    support.mkdir(parents=True)
    (support / "tws-major-version").write_text("10.53\n", encoding="utf-8")

    env = {
        "HOME": str(tmp_path),
        "IBKR_IBC_SUPPORT": str(support),
        "IBC_TWS_PATH": str(apps),
        "IBC_RENDER_LOGIN_ID": CANARY_USER,
        "IBC_RENDER_PASSWORD": CANARY,
    }
    proc = _run(["bash", str(SCRIPTS / "start.sh"), "--render-only"], env=env)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (support / "tws-major-version").read_text(encoding="utf-8").strip() == "10.55"
    assert stat.S_IMODE((support / "tws-major-version").stat().st_mode) == 0o600


def test_both_machines_are_first_class_and_keychains_stay_local() -> None:
    mini = (ROOT / "machines" / "mac-mini.env").read_text(encoding="utf-8")
    book = (ROOT / "machines" / "macbook.env").read_text(encoding="utf-8")
    for text in (mini, book):
        assert "IBC_API_PORT=4001" in text
        assert "IbPassword" not in text
        assert "IBC_RENDER_PASSWORD" not in text
        assert "IBC_EXPECT_USER=\n" in text or "IBC_EXPECT_USER=\r\n" in text
        assert "IBC_HOME=\n" in text or "IBC_HOME=\r\n" in text
        assert "IBC_ENGINE_HOME=\n" in text or "IBC_ENGINE_HOME=\r\n" in text
        assert "operator" not in text
    assert "IBC_SLEEPS=yes" in book
    assert "IBC_ALWAYS_ON=no" in book
    assert "IBC_SLEEPS=no" in mini
    assert "IBC_ALWAYS_ON=yes" in mini
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in (
        "activate-local.sh",
        "第一步：MacBook 调试",
        "第二步：迁到 Mac mini 常驻",
        "4001",
        "互相挤",
        "不在两台之间同步",
        "合盖",
        "验收清单",
        "Tailscale",
        "set-credentials.sh",
        "autostart.sh on --confirm-other-off",
        "autostart.sh off",
    ):
        assert needle in readme, needle


def test_use_machine_macbook_writes_local_profile_and_matcher_still_enforces(tmp_path: Path) -> None:
    support = tmp_path / "support"
    proc = _run(
        ["bash", str(SCRIPTS / "use-machine.sh"), "macbook"],
        env={"HOME": str(tmp_path), "IBKR_IBC_SUPPORT": str(support)},
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    text = (support / "machine.env").read_text(encoding="utf-8")
    assert "IBC_MACHINE_ID=macbook" in text
    assert "IBC_API_PORT=4001" in text
    assert "IBC_SLEEPS=yes" in text
    assert "IBC_ACTUAL_USER=" in text
    assert "IbPassword" not in text
    assert "operator" not in text

    mismatch = _run(
        [
            "bash",
            "-c",
            'source "$1"; expect_machine_matches "operator" "other" "$2" "$3"',
            "bash",
            str(SCRIPTS / "lib.sh"),
            str(tmp_path / "expected-home"),
            str(tmp_path / "other-home"),
        ]
    )
    assert mismatch.returncode != 0
    assert "operator" in mismatch.stderr


def test_install_launchd_refuses_ephemeral_worktree_path(tmp_path: Path) -> None:
    for marker in (".gemini/antigravity/worktrees", ".claude/worktrees"):
        fake_root = tmp_path / marker / "feat-demo" / "restart" / "gateway"
        fake_scripts = fake_root / "scripts"
        fake_scripts.mkdir(parents=True)
        for name in ("lib.sh", "install-launchd.sh", "activate-local.sh", "start.sh"):
            src = SCRIPTS / name
            if src.exists():
                dst = fake_scripts / name
                shutil.copy2(src, dst)
        (fake_root / "ibc.env").write_text((ROOT / "ibc.env").read_text(encoding="utf-8"), encoding="utf-8")
        (fake_root / "launchd").mkdir(parents=True)
        shutil.copy2(
            ROOT / "launchd" / "com.fengge.ibkr-gateway.plist.template",
            fake_root / "launchd" / "com.fengge.ibkr-gateway.plist.template",
        )
        env = {"HOME": str(tmp_path), "IBKR_IBC_SUPPORT": str(tmp_path / "support")}
        for entry in ("install-launchd.sh", "activate-local.sh"):
            target = fake_scripts / entry
            assert target.is_file(), f"缺少 {entry}"
            proc = _run(["bash", str(target)], env=env)
            assert proc.returncode != 0
            assert "code/ibkrAI/restart/gateway" in proc.stdout + proc.stderr


def test_use_machine_mac_mini_writes_local_profile(tmp_path: Path) -> None:
    support = tmp_path / "support"
    proc = _run(
        ["bash", str(SCRIPTS / "use-machine.sh"), "mac-mini"],
        env={"HOME": str(tmp_path), "IBKR_IBC_SUPPORT": str(support)},
    )
    assert proc.returncode == 0, proc.stderr
    text = (support / "machine.env").read_text(encoding="utf-8")
    assert "IBC_MACHINE_ID=mac-mini" in text
    assert "IBC_API_PORT=4001" in text
    assert "IBC_SLEEPS=no" in text
    assert "IBC_ACTUAL_USER=" in text
    assert "IbPassword" not in text
    assert "operator" not in text


def test_autostart_switch_defaults_off(tmp_path: Path) -> None:
    support = tmp_path / "support"
    env = {"HOME": str(tmp_path), "IBKR_IBC_SUPPORT": str(support)}
    status = _run(["bash", str(SCRIPTS / "autostart.sh"), "status"], env=env)
    assert status.returncode == 0, status.stderr
    assert "关" in status.stdout
    assert "互相挤" in status.stderr
    refused = _run(["bash", str(SCRIPTS / "autostart.sh"), "on", "--dry-run"], env=env)
    assert refused.returncode != 0
    assert "confirm-other-off" in refused.stderr
    assert not (support / "autostart").exists()
    turned_on = _run(
        ["bash", str(SCRIPTS / "autostart.sh"), "on", "--confirm-other-off", "--dry-run"],
        env=env,
    )
    assert turned_on.returncode == 0, turned_on.stderr
    assert (support / "autostart").read_text(encoding="utf-8").strip() == "on"
    turned_off = _run(["bash", str(SCRIPTS / "autostart.sh"), "off", "--dry-run"], env=env)
    assert turned_off.returncode == 0, turned_off.stderr
    assert (support / "autostart").read_text(encoding="utf-8").strip() == "off"


@pytest.mark.parametrize(
    "name",
    [
        "install.sh",
        "uninstall.sh",
        "set-credentials.sh",
        "render-config.sh",
        "start.sh",
        "status.sh",
        "install-launchd.sh",
        "use-machine.sh",
        "autostart.sh",
        "activate-local.sh",
    ],
)
def test_entry_scripts_are_bash(name: str) -> None:
    text = (SCRIPTS / name).read_text(encoding="utf-8")
    assert text.startswith("#!/usr/bin/env bash")
