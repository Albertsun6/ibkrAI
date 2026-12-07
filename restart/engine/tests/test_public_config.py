"""用临时 Git 索引检查提交边界。测试数据全部为占位内容。"""

import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[3]
CHECK = ROOT / "scripts/check_public_config.py"


@pytest.mark.skipif(not CHECK.is_file(), reason="独立引擎目录不附仓库级提交检查")
def test_public_index_keeps_rules_and_excludes_local_credentials(tmp_path):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    def check():
        return subprocess.run([sys.executable, str(CHECK)], cwd=tmp_path, capture_output=True, text=True)

    git("init", "--quiet")
    (tmp_path / ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
    (tmp_path / "order_rules.yaml").write_text("rules: []\n")
    (tmp_path / "macbook.env").write_text("IBC_API_PORT=4002\n")
    (tmp_path / ".env.example").write_text("IBKR_ENGINE_GEMINI_API_KEY=\n")
    (tmp_path / ".env.local").write_text("IBKR_ENGINE_GEMINI_API_KEY=test-private-value\n")
    (tmp_path / ".local").mkdir()
    (tmp_path / ".local/desktop-cloud.json").write_text('{"url":"","publishable_key":""}')
    git("add", ".")
    assert set(git("ls-files").stdout.decode().splitlines()) == {
        ".gitignore", "order_rules.yaml", "macbook.env", ".env.example",
    }
    assert check().returncode == 0
    git("add", "-f", ".local/desktop-cloud.json")
    assert check().returncode == 1
    git("rm", "--cached", ".local/desktop-cloud.json")
    assert (tmp_path / ".local/desktop-cloud.json").exists()
    # 暂存区含凭据，工作树文件事后清空，仍须拦住将要提交的版本。
    canary = "private-for-this-test"
    (tmp_path / "config.json").write_text(json.dumps({"smtp": {"password": canary}}))
    git("add", "config.json")
    (tmp_path / "config.json").write_text("{}")
    failure = check()
    assert failure.returncode == 1 and "config.json" in failure.stderr
    assert canary not in failure.stdout + failure.stderr
