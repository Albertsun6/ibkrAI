from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_gitleaks_or_equivalent_clean():
    exe = shutil.which("gitleaks")
    if exe is None:
        pytest.skip("本机未装 gitleaks；等价扫描见 test_no_secrets.py")
    proc = subprocess.run(
        [
            exe,
            "detect",
            "--no-git",
            "--redact",
            "--source",
            str(ROOT),
            "--config",
            str(ROOT / "tests" / "gitleaks.toml"),
            "--exit-code",
            "1",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
