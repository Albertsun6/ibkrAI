"""提交前检查 Git 暂存区。仅输出文件名和问题类别，不输出匹配到的凭据。"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path


SECRET_FIELD = re.compile(
    r"(?:[A-Z0-9_]*_)?(?:API_KEY|PASSWORD|SMTP_PASS|SERVICE_ROLE_KEY|CLIENT_SECRET|ACCESS_TOKEN|"
    r"REFRESH_TOKEN|ASSISTANT_TOKEN|ASSISTANT_HMAC_SECRET|WEBHOOK_SECRET|WEBHOOK_KEY|FLEX_TOKEN|"
    r"IBLOGINID|IBPASSWORD)", re.I
)


def private_value(name, value):
    if not SECRET_FIELD.fullmatch(name) or value is None or value == "":
        return False
    return not isinstance(value, str) or not value.startswith(("${", "{{"))


def has_json_credential(node):
    if isinstance(node, dict):
        return any(private_value(k, v) or has_json_credential(v) for k, v in node.items())
    if isinstance(node, list):
        return any(has_json_credential(v) for v in node)
    return False


def git(*args):
    return subprocess.check_output(["git", *args])


def paths(raw):
    return [os.fsdecode(p) for p in raw.split(b"\0") if p]


def main():
    root = os.fsdecode(git("rev-parse", "--show-toplevel")).strip()
    os.chdir(root)
    problems = []
    for path in paths(git("ls-files", "-ci", "-z", "--exclude-per-directory=.gitignore")):
        problems.append((path, "本应保留在本机的文件已进入 Git 索引"))

    # 覆盖源码、示例、脚本和文档。使用 git grep --cached，检查即将提交的版本。
    tokens = (r"sb_(publishable|secret)_[A-Za-z0-9_-]{22,}|https://[a-z0-9]{20}\.supabase\.co"
              r"|AIza[0-9A-Za-z_-]{35}|sk-(proj-)?[0-9A-Za-z_-]{32,}"
              r"|gh[pousr]_[0-9A-Za-z]{36,}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")
    match = subprocess.run(["git", "grep", "--cached", "-IlzE", "-e", tokens, "--"], stdout=subprocess.PIPE)
    if match.returncode not in (0, 1):
        raise RuntimeError("无法扫描 Git 索引")
    for path in paths(match.stdout):
        problems.append((path, "包含实例专用连接信息或疑似服务密钥"))

    for path in paths(git("ls-files", "-z", "--", "*.env", "*.env.example", ".env.example",
                          "*.yaml", "*.yml", "*.json", "*.toml", "*.ini", "*.ini.template")):
        if "/vendor/" in path:
            continue
        source = git("show", ":" + path).decode("utf-8", errors="replace")
        # 任意服务商的真实收发件邮箱不应出现在应用配置中。授权示例可用 example.org 等保留域。
        for address in re.findall(r"[\w.+%\-]+@([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", source):
            if address.lower() not in {"example.com", "example.org", "example.net", "example.invalid"}:
                problems.append((path, "配置含有非示例邮箱"))
                break
        if path.endswith(".json") and has_json_credential(json.loads(source)):
            problems.append((path, "配置含有已填写的凭据字段"))
        for line in source.splitlines():
            field = re.match(r"""^\s*["']?([\w]+)["']?\s*[:=]\s*(.*)$""", line)
            if field:
                val = field[2].split("#", 1)[0].strip().rstrip(",").strip().strip("\"'")
                if val.lower() not in {"null", "~"} and private_value(field[1], val):
                    problems.append((path, "配置含有已填写的凭据字段"))
                    break

    for path, reason in sorted(set(problems)):
        print(f"{path} — {reason}", file=sys.stderr)
    if problems:
        return 1
    print("公开配置检查通过（Git 暂存区）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
