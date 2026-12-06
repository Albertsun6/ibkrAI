from __future__ import annotations

import plistlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "deploy" / "launchd" / "com.fengge.ibkr-engine.plist.template"


def test_plist_template_parses_and_keeps_alive():
    raw = TEMPLATE.read_text(encoding="utf-8").replace("__ENGINE_HOME__", "/Users/fengge/ibkr-engine")
    data = plistlib.loads(raw.encode("utf-8"))
    assert data["Label"] == "com.fengge.ibkr-engine"
    assert data["RunAtLoad"] is True
    assert data["KeepAlive"] is True
    assert data["ThrottleInterval"] == 10
    args = data["ProgramArguments"]
    assert args[0].endswith("/.venv/bin/python")
    assert args[1:] == ["-m", "ibkr_engine"]
    assert data["WorkingDirectory"] == "/Users/fengge/ibkr-engine"
    for s in (data["StandardOutPath"], data["StandardErrorPath"], data["WorkingDirectory"], args[0]):
        assert s.startswith("/")
        assert "~" not in s


def test_install_scripts_exist_and_are_executable_intent():
    for name in ("install.sh", "uninstall.sh", "install-launchd.sh", "keychain.sh", "run.sh"):
        path = ROOT / "scripts" / name
        assert path.is_file(), name
        text = path.read_text(encoding="utf-8")
        assert text.startswith("#!/usr/bin/env bash")


def test_systemd_unit_restarts():
    text = (ROOT / "deploy" / "systemd" / "ibkr-engine.service").read_text(encoding="utf-8")
    assert "Restart=always" in text
    assert "ibkr_engine" in text
