"""准备发行所需的公开种子、可选运营配置、SDK 源码和许可证。"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import sysconfig
from importlib.metadata import distribution
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml


PUBLIC_FIELDS = {"symbol", "name", "name_zh", "exchange", "country", "sector", "industry", "bucket",
                 "headquarters", "headquarters_zh", "ceo", "ceo_zh"}


# 固定审核过的公开输入。个人改动留在工作区；真正更新资料时一并审查新内容及摘要。
PUBLISHED_DATA = {
    "../screening/picks/output/pool_scores.csv": "f6a9c1afa97c1f386234e1c37bbcaa668fe5d2c02347757d0daa59de7ba6b55d",
    "config/company_profiles.json": "1d40f5cb26a17db723bb3b4a7b7235d7de260fdc85d5ab5c50f098c9130966a9",
    "config/stock_dossiers.json": "d2115deef99f64cfb9fda7e3787e3f0f88b03b08e525fa36e3926ccc0a5da426",
    "src/ibkr_engine/news/fixtures/headlines.json": "7fdec492c0badc1129e4cafb4ac96c64b789ac3ef9ad8a4b5a40a4b8b6111a63",
}


def _published_bytes(engine: Path, name: str) -> bytes:
    digest = PUBLISHED_DATA[name]
    source = engine / name
    if not source.is_symlink() and source.is_file():
        data = source.read_bytes()
        if hashlib.sha256(data).hexdigest() == digest:
            return data
    # 本地发行者可编辑自己的公司资料。回退只读取当前提交内已审查的版本。
    try:
        saved = subprocess.run(["git", "-C", str(engine), "cat-file", "blob", f"HEAD:./{name}"],
                               capture_output=True, check=False)
        if saved.returncode == 0 and hashlib.sha256(saved.stdout).hexdigest() == digest:
            return saved.stdout
    except FileNotFoundError:
        pass
    raise ValueError(f"公开资料 {name} 缺少已审核版本。请使用原发行输入，或核对来源后更新摘要。")


def _stage_market_ruler(engine: Path, destination: Path) -> None:
    data = _published_bytes(engine, "../screening/picks/output/pool_scores.csv")
    rows = [r for r in csv.DictReader(io.StringIO(data.decode("utf-8"))) if r["in_pool"].lower() == "true"]
    fields = ("adv_usd", "spread_pct", "avg_volume")
    # 计算只使用各指标的横截面分布。逐列排序以省略证券身份、原始排序和行与行的关联。
    columns = [sorted((r[k] for r in rows), key=float) for k in fields]
    with destination.open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(("in_pool", *fields))
        writer.writerows(("true", *values) for values in zip(*columns))


def _stage_web(engine: Path, target: Path) -> None:
    web = (engine / "src/ibkr_engine/web").resolve()
    manifest = engine / "deploy/macos/web-assets.txt"
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        rel = Path(line)
        source = web / rel
        if (rel.is_absolute() or ".." in rel.parts or rel.parts[0] not in {"static", "templates"}
                or source.is_symlink() or not source.resolve().is_relative_to(web)):
            raise ValueError("网页资源清单包含无效路径")
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)


def verify_manual_links(release: Path) -> None:
    manuals = [release / "restart/engine/deploy/macos", release / "restart/engine/deploy/supabase", release / "docs/adr"]
    for folder in manuals:
        for doc in folder.glob("*.md"):
            for raw in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
                link = urlsplit(raw.strip().strip("<>"))
                if link.scheme or link.netloc or not link.path:
                    continue
                dest = (doc.parent / unquote(link.path)).resolve()
                if not dest.is_relative_to(release.resolve()) or not dest.exists():
                    raise ValueError(f"安装包说明缺少相对链接目标：{doc.name} → {link.path}")


def _stage_config(engine: Path, config: Path, cloud: str) -> None:
    config.mkdir(parents=True)
    for name in ("desktop-paper.yaml", "desktop-live.yaml", "desktop-rules.yaml"):
        src = engine / "config" / name
        if src.is_symlink():
            raise ValueError(f"公开桌面模板不能是符号链接：{name}")
        shutil.copyfile(src, config / name)

    for name in ("company_profiles.json", "stock_dossiers.json"):
        (config / name).write_bytes(_published_bytes(engine, "config/" + name))

    source = engine / "config/stock_picks.example.json"
    if source.is_symlink():
        raise ValueError("公开公司示例不能是符号链接")
    public = json.loads(source.read_text(encoding="utf-8"))
    if (set(public) != {"title", "data_as_of", "stocks", "watchlist"} or public["watchlist"] != []
            or public["title"] != "公开公司名单" or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", public["data_as_of"])):
        raise ValueError("公开种子的元数据或自选字段不符合发行格式")
    names = {}
    for row in public["stocks"]:
        if (set(row) != PUBLIC_FIELDS or not all(isinstance(v, str) for v in row.values())
                or not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", row["symbol"]) or row["symbol"] in names
                or row["bucket"] != (row["sector"] or "其他")):
            raise ValueError("公开种子含未知字段、重复代码或非行业分组")
        names[row["symbol"]] = {"zh": row["name_zh"], "en": row["name"]}
    if not names:
        raise ValueError("公开公司名单为空")
    shutil.copyfile(source, config / "stock_picks.json")
    (config / "company_names_zh.yaml").write_text(
        yaml.safe_dump({"names": names}, allow_unicode=True), encoding="utf-8")

    if cloud:
        from ibkr_engine.desktop_cloud import CloudClient

        public = json.loads(Path(cloud).read_text(encoding="utf-8"))
        if (not isinstance(public, dict) or set(public) != {"url", "publishable_key"}
                or not all(isinstance(v, str) for v in public.values())):
            raise ValueError("运营配置只允许项目 url 与 publishable_key。")
        client = CloudClient(public["url"], public["publishable_key"])
        (config / "desktop-cloud.json").write_text(json.dumps(
            {"url": client.url, "publishable_key": public["publishable_key"]}) + "\n", encoding="utf-8")


def _stage_cloud_example(engine: Path, target: Path) -> None:
    example = engine / "config/desktop-cloud.example.json"
    if example.is_symlink() or json.loads(example.read_text(encoding="utf-8")) != {"url": "", "publishable_key": ""}:
        raise ValueError("公开云配置示例必须留空。运营配置请放在 .local/desktop-cloud.json。")
    target.mkdir(parents=True)
    shutil.copyfile(example, target / example.name)


def _stage_sdk(engine: Path, target: Path) -> None:
    sdk = engine / "vendor" / "ibapi-10.50.02"
    dest = target / sdk.name
    files = [sdk / name for name in (
        "LICENSE", "NOTICE", "README.md", "MANIFEST.in", "setup.py", "tox.ini", "pylintrc", ".gitignore",
        "ibapi/ibapi.pyproj",
    )]
    for name in ("ibapi", "ibapi/protobuf", "tests"):
        files.extend(sorted((sdk / name).glob("*.py")))
    for source in files:
        if source.is_symlink() or not source.resolve().is_relative_to(sdk.resolve()):
            raise ValueError("SDK 必须来自仓库中固定版本的普通文件")
        rel = source.relative_to(sdk)
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest / rel)
    shutil.copyfile(engine / "vendor/PROVENANCE.md", target / "PROVENANCE.md")


def _stage_licenses(engine: Path, licenses: Path) -> None:
    api = licenses / "ibapi"
    api.mkdir(parents=True)
    for name in ("LICENSE", "NOTICE"):
        shutil.copyfile(engine / "vendor" / "ibapi-10.50.02" / name, api / name)
    shutil.copyfile(engine / "vendor" / "PROVENANCE.md", api / "PROVENANCE.md")
    shutil.copyfile(Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", licenses / "Python.txt")

    # 使用调用者已有的构建环境时，只导出锁内软件的元数据。
    lock = (engine / "deploy/macos/requirements-build.lock").read_text(encoding="utf-8")
    pins = re.findall(r"^([\w.-]+)==([^\s\\]+)", lock, flags=re.M)
    if not pins:
        raise ValueError("构建锁没有固定依赖")
    for name, version in pins:
        dist = distribution(name)
        if dist.version != version:
            raise ValueError(f"{name} 需要 {version}，当前为 {dist.version}。请使用干净的锁定构建环境。")
        dest = licenses / name
        dest.mkdir(exist_ok=True)
        (dest / "VERSION").write_text(dist.version + "\n", encoding="utf-8")
        for path in dist.files or ():
            label = path.name.lower()
            if (label.startswith(("license", "licence", "notice", "copying"))
                    and path.parts[0].endswith(".dist-info")):
                source = Path(dist.locate_file(path))
                if source.is_file():
                    archive_path = dest.joinpath(*path.parts[1:])
                    archive_path.parent.mkdir(exist_ok=True, parents=True)
                    shutil.copyfile(source, archive_path)
        declared = dist.metadata.get("License")
        if declared:
            (dest / "LICENSE-metadata.txt").write_text(declared + "\n", encoding="utf-8")


def stage(engine: Path, target: Path, cloud: str = "") -> None:
    _stage_config(engine, target / "config", cloud)
    _stage_cloud_example(engine, target / "examples")
    _stage_market_ruler(engine, target / "config/market-ruler.csv")
    _stage_web(engine, target / "web")
    fixture = target / "news-fixtures" / "headlines.json"
    fixture.parent.mkdir()
    fixture.write_bytes(_published_bytes(engine, "src/ibkr_engine/news/fixtures/headlines.json"))
    _stage_sdk(engine, target / "vendor")
    _stage_licenses(engine, target / "licenses")


if __name__ == "__main__":
    if sys.argv[1] == "--verify-manuals":
        verify_manual_links(Path(sys.argv[2]))
    else:
        stage(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "")
