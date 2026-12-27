#!/usr/bin/env python3
"""打 Mac 安装包（ADR-0040）。只在开发机上用；只写 restart/engine/dist/，不发布任何东西。

    python3 scripts/build_mac_package.py                         # 两种芯片都打
    python3 scripts/build_mac_package.py --arch arm64            # 只打一种
    python3 scripts/build_mac_package.py --source https://…/     # 更新地址换成别处（默认是本仓库的 Releases）

产物：
    hetian-<编号>-<芯片>.tar.gz   程序本体，自带 Python 和全部依赖
    latest.json                  版本号、校验值、更新说明（装的时候和升级时都看它）
    install.sh                   安装脚本
    hetian-<版本>-mac.zip         发给别人的一个文件：以上几样加说明书

需要联网和 uv。装进包里的每个仓库文件都要过白名单和 audit()，查到个人内容就不出包。
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
from importlib.metadata import distributions
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ENGINE = "restart/engine"
MAC_DIR = ROOT / ENGINE / "deploy" / "mac"
ARCHES = {"arm64": "aarch64-apple-darwin", "x86_64": "x86_64-apple-darwin"}

# config/ 里只有这三份是公开资料。其余是使用者本人的旧设置和名单，绝不能进包。
PUBLIC_CONFIG = ("company_names_zh.yaml", "company_profiles.json", "universe_largecap_hv.json")
PERSONAL_CONFIG = ("engine.yaml", "order_rules.yaml", "stock_picks.json", "stock_dossiers.json", "watchlist_panel.json")
_ALLOWED = (
    re.compile(rf"{ENGINE}/src/ibkr_engine/.+\.(py|js|css|html|json|svg|png)"),
    re.compile(rf"{ENGINE}/defaults/(engine\.yaml|order_rules\.yaml|stock_picks\.json)"),
    re.compile(rf"{ENGINE}/config/({'|'.join(map(re.escape, PUBLIC_CONFIG))})"),
    re.compile(r"VERSION|LICENSE|CHANGELOG\.md|package\.json|uninstall\.sh"),
    re.compile(r"licenses/[A-Za-z.\-]+"),
)
_SUSPICIOUS = {
    "本机用户目录": re.compile(r"/Users/[A-Za-z][\w.-]+"),
    "邮箱": re.compile(r"[\w.+-]+@(?!example\.)[\w-]+\.(?:com|net|org|cn|io|me|hk)\b"),
    "IBKR 账号": re.compile(r"\b(?:DU|DF|U)(?!0+\b)\d{6,9}\b"),
    "密钥": re.compile(r"AIza[\w-]{30,}|\bsk-[\w-]{20,}|\bgh[pousr]_\w{30,}|-----BEGIN [A-Z ]*PRIVATE KEY"),
    "内网域名": re.compile(r"\b[\w-]+\.[\w-]+\.ts\.net\b"),
}
CHANGELOG_SECTIONS = 3
# 仓库最新一次 Release 的附件。只是默认值，--source 可以换成别处或留空。
DEFAULT_SOURCE = "https://github.com/Albertsun6/ibkrAI/releases/latest/download/"
# 整个包按 GPL-3.0 发出去，依赖的许可证必须和它兼容。出现别的就停下来由人看。
_GPL_OK = re.compile(r"\b(MIT|BSD|Apache|MPL|PSF)\b")


class BuildError(RuntimeError):
    pass


def repo_files(root: Path = ROOT) -> list[str]:
    """进包的仓库文件。只从 git 已跟踪的文件里挑，本机上的数据和临时文件碰不到。"""
    out = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", f"{ENGINE}/src/ibkr_engine", f"{ENGINE}/defaults", f"{ENGINE}/config"],
        capture_output=True, text=True, check=True,
    ).stdout
    return sorted(p for p in out.split("\0") if p and any(rule.fullmatch(p) for rule in _ALLOWED))


def _long_strings(value: object) -> set[str]:
    if isinstance(value, dict):
        return set().union(*map(_long_strings, value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*map(_long_strings, value)) if value else set()
    return {value} if isinstance(value, str) and len(value) >= 24 else set()


def personal_marks(root: Path = ROOT) -> tuple[set[str], set[str]]:
    """个人文件的指纹：整份文件的校验值，以及里面较长的句子（防止内容换个文件名混进来）。"""
    hashes, sentences = set(), set()
    public = "".join((root / ENGINE / "config" / name).read_text("utf-8") for name in PUBLIC_CONFIG)
    for name in PERSONAL_CONFIG:
        path = root / ENGINE / "config" / name
        if not path.is_file():
            continue
        raw = path.read_bytes()
        hashes.add(hashlib.sha256(raw).hexdigest())
        if name.endswith(".json"):
            sentences |= {s for s in _long_strings(json.loads(raw)) if s not in public}
    return hashes, sentences


def suspicious(text: str) -> list[str]:
    return [f"出现{what} {m.group(0)[:12]}…" for what, rule in _SUSPICIOUS.items() if (m := rule.search(text))]


def audit(tree: Path, root: Path = ROOT) -> list[str]:
    """检查解开后的包，返回问题清单。python/ 不查：里面只有按校验值下载的第三方文件和仓库的 vendor。"""
    problems = []
    hashes, sentences = personal_marks(root)
    for path in sorted(p for p in tree.rglob("*") if p.is_file()):
        rel = path.relative_to(tree).as_posix()
        if rel.startswith("python/"):
            continue
        if not any(rule.fullmatch(rel) for rule in _ALLOWED):
            problems.append(f"{rel}：不在白名单里")
            continue
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() in hashes:
            problems.append(f"{rel}：和个人文件内容相同")
        if rel.startswith("licenses/"):
            continue
        text = raw.decode("utf-8", "ignore")
        problems += [f"{rel}：{found}" for found in suspicious(text)]
        if any(s in text for s in sentences):
            problems.append(f"{rel}：含有个人名单里的句子")
    return problems


def _changelog_sections(text: str) -> list[str]:
    parts = re.split(r"(?m)^(?=## \[)", text)
    return [parts[0], *(p for p in parts[1:] if len(p.strip().splitlines()) > 1)]


def release_notes(root: Path = ROOT) -> list[str]:
    first = _changelog_sections((root / "CHANGELOG.md").read_text("utf-8"))[1]
    return [line[2:].strip() for line in first.splitlines() if line.startswith("- ")][:12]


def _download(url: str, sha256: str, cache: Path) -> Path:
    dest = cache / url.rsplit("/", 1)[1].replace("%2B", "+")
    if not dest.is_file():
        cache.mkdir(parents=True, exist_ok=True)
        print(f"下载 {dest.name}")
        with urllib.request.urlopen(url, timeout=120) as src, dest.with_suffix(".part").open("wb") as out:
            shutil.copyfileobj(src, out)
        dest.with_suffix(".part").replace(dest)
    if hashlib.sha256(dest.read_bytes()).hexdigest() != sha256:
        dest.unlink()
        raise BuildError(f"{dest.name} 校验值不对，已删掉，请重试")
    return dest


def third_party(site: Path) -> str:
    """第三方许可清单，直接从装进去的包里读，不会和实际内容对不上。"""
    rows = []
    for dist in distributions(path=[str(site)]):
        meta = dist.metadata
        kinds = [c.rsplit(" :: ", 1)[1] for c in meta.get_all("Classifier", []) if c.startswith("License ::")]
        text = meta.get("License-Expression") or (meta.get("License") or "").strip().split("\n")[0] or " / ".join(kinds)
        if not _GPL_OK.search(text):
            raise BuildError(f"{meta['Name']} 的许可证是「{text or '没写'}」，要先确认能不能和 GPL-3.0 一起分发")
        rows.append(f"{meta['Name']} {meta['Version']}：{text}")
    return "\n".join([
        "合天按 GPL-3.0 提供，全文见 LICENSE。包里还有下面这些别人写的软件，各按自己的许可证提供。", "",
        "ibapi 10.54.01（Interactive Brokers LLC）：GPL-3.0-or-later，全文见 licenses/ibapi-GPL.txt",
        "Python 3.12 和它自带的库：全文见 licenses/python-runtime.rst", "",
        *sorted(rows, key=str.lower), "",
        "以上各包的许可全文在程序文件里的 python/lib/python3.12/site-packages/<包名>.dist-info/。", "",
    ])


def build_tree(tree: Path, arch: str, meta: dict, cache: Path) -> None:
    pin = json.loads((MAC_DIR / "python.json").read_text("utf-8"))
    archive = _download(pin[arch]["url"], pin[arch]["sha256"], cache)
    with tarfile.open(archive) as tar:
        tar.extractall(tree, filter="data")  # 顶层就是 python/
    lib = tree / "python" / "lib" / "python3.12"
    for junk in ("test", "idlelib", "turtledemo", "ensurepip", "site-packages/pip"):
        shutil.rmtree(lib / junk, ignore_errors=True)
    site = lib / "site-packages"
    # 只要现成的安装件并逐个核对校验值，绝不在本机编译；目标芯片和打包的机器可以不同。
    subprocess.run(
        ["uv", "pip", "install", "--quiet", "--target", str(site), "--python-platform", ARCHES[arch], "--python-version", "3.12",
         "--only-binary", ":all:", "--require-hashes", "--no-deps", "-r", str(MAC_DIR / "requirements-hashed.txt")],
        check=True,
    )
    shutil.rmtree(site / "bin", ignore_errors=True)
    vendor = ROOT / ENGINE / "vendor"
    shutil.copytree(vendor / "ibapi-10.54.01" / "ibapi", site / "ibapi", ignore=shutil.ignore_patterns("__pycache__", "*.pyproj"))
    (site / "hetian.pth").write_text("../../../../restart/engine/src\n", encoding="utf-8")
    for rel in repo_files():
        dest = tree / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dest)
    for name in ("VERSION", "LICENSE"):
        shutil.copyfile(ROOT / name, tree / name)
    shutil.copyfile(MAC_DIR / "uninstall.sh", tree / "uninstall.sh")
    sections = _changelog_sections((ROOT / "CHANGELOG.md").read_text("utf-8"))
    (tree / "CHANGELOG.md").write_text("".join(sections[: CHANGELOG_SECTIONS + 1]), encoding="utf-8")
    (tree / "licenses").mkdir()
    for src, name in ((vendor / "ibapi-10.54.01" / "LICENSE", "ibapi-GPL.txt"), (vendor / "ibapi-10.54.01" / "NOTICE", "ibapi-NOTICE.txt"), (vendor / "PROVENANCE.md", "ibapi-PROVENANCE.md")):
        shutil.copyfile(src, tree / "licenses" / name)
    shutil.copyfile(_download(pin["licenses"]["url"], pin["licenses"]["sha256"], cache), tree / "licenses" / "python-runtime.rst")
    (tree / "licenses" / "THIRD-PARTY.txt").write_text(third_party(site), encoding="utf-8")
    (tree / "package.json").write_text(json.dumps({**meta, "arch": arch}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def pack(tree: Path, dest: Path, mtime: int) -> None:
    """同样的内容打出同样的包：固定顺序、时间和属主。"""

    def _clean(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
        if "__pycache__" in info.name:
            return None
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        info.mtime = mtime
        return info

    with dest.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=mtime, filename="") as gz, tarfile.open(fileobj=gz, mode="w") as tar:
        for path in sorted(tree.rglob("*")):
            tar.add(path, arcname=f"{tree.name}/{path.relative_to(tree).as_posix()}", recursive=False, filter=_clean)


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout.strip()


def build(out: Path, arches: list[str], source: str, *, allow_dirty: bool, cache: Path) -> Path:
    if not allow_dirty and _git("status", "--porcelain", "--untracked-files=no"):
        raise BuildError("有没提交的改动。先提交，或加 --allow-dirty 只用于测试")
    version, sha = (ROOT / "VERSION").read_text("utf-8").strip(), _git("rev-parse", "HEAD")[:7]
    meta = {"id": f"{version}-{sha}", "version": version, "git_sha": sha, "source": source}
    mtime = int(_git("show", "-s", "--format=%ct", "HEAD"))
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for arch in arches:
        with tempfile.TemporaryDirectory(prefix="hetian-build-") as tmp:
            tree = Path(tmp) / meta["id"]
            tree.mkdir()
            build_tree(tree, arch, meta, cache)
            if problems := audit(tree):
                raise BuildError("包里有不该带的内容，没有出包：\n  " + "\n  ".join(problems))
            notices = (tree / "licenses" / "THIRD-PARTY.txt").read_text("utf-8")
            dest = out / f"hetian-{meta['id']}-{arch}.tar.gz"
            pack(tree, dest, mtime)
        files[arch] = {"name": dest.name, "sha256": hashlib.sha256(dest.read_bytes()).hexdigest(), "size": dest.stat().st_size}
        print(f"{dest.name}  {dest.stat().st_size / 1e6:.1f} MB")
    manifest = {"id": meta["id"], "version": version, "git_sha": sha, "notes": release_notes(), "files": files}
    (out / "latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    script = (MAC_DIR / "install.sh").read_text("utf-8").replace('SOURCE_DEFAULT=""', f'SOURCE_DEFAULT="{source}"')
    (out / "install.sh").write_text(script, encoding="utf-8")
    return pack_zip(out, version, files, notices)


def pack_zip(out: Path, version: str, files: dict, notices: str) -> Path:
    bundle = out / f"hetian-{version}-mac.zip"
    top = f"合天-{version}"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_STORED) as zf:
        def put(name: str, data: bytes, mode: int = 0o644) -> None:
            info = zipfile.ZipInfo(f"{top}/{name}", date_time=(2026, 1, 1, 0, 0, 0))
            info.external_attr = (0o100000 | mode) << 16
            zf.writestr(info, data)

        put("安装合天.command", (out / "install.sh").read_bytes(), 0o755)
        put("卸载合天.command", (MAC_DIR / "uninstall.sh").read_bytes(), 0o755)
        manual = (ROOT / "docs" / "hetian-install.html").read_text("utf-8")
        if found := suspicious(manual):
            raise BuildError("说明书里有不该带的内容，没有出包：" + "、".join(found))
        put("使用说明.html", manual.encode())
        put("LICENSE.txt", (ROOT / "LICENSE").read_bytes())
        put("第三方许可清单.txt", notices.encode())
        put("程序文件/latest.json", (out / "latest.json").read_bytes())
        for item in files.values():
            put(f"程序文件/{item['name']}", (out / item["name"]).read_bytes())
    print(f"{bundle.name}  {bundle.stat().st_size / 1e6:.1f} MB")
    return bundle


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="打 Mac 安装包，只写到本地目录，不发布")
    parser.add_argument("--out", type=Path, default=ROOT / ENGINE / "dist")
    parser.add_argument("--arch", choices=sorted(ARCHES), action="append")
    parser.add_argument("--source", default=DEFAULT_SOURCE, help="更新地址（放 latest.json 的网址）；写 \"\" 就是不联网升级")
    parser.add_argument("--allow-dirty", action="store_true", help="有没提交的改动也打，只用于测试")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "hetian-build")
    args = parser.parse_args(argv)
    if args.source and not re.fullmatch(r"https://[\w./~%-]+/|http://127\.0\.0\.1:\d+/", args.source):
        parser.error("--source 要以 https:// 开头、以 / 结尾")
    try:
        build(args.out, args.arch or sorted(ARCHES), args.source, allow_dirty=args.allow_dirty, cache=args.cache)
    except BuildError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
