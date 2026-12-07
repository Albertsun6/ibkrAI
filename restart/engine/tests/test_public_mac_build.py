"""确保公开发行资源只来自专用示例；实际构建另由 Mac 脚本验收。"""

import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("mac_resources", ROOT / "deploy/macos/build_resources.py")
resources = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(resources)


@pytest.fixture
def public_source(tmp_path):
    engine = tmp_path / "engine"
    config = engine / "config"
    config.mkdir(parents=True)
    for name in ("desktop-paper.yaml", "desktop-live.yaml", "desktop-rules.yaml", "stock_picks.example.json",
                 "stock_dossiers.json", "company_profiles.json"):
        shutil.copyfile(ROOT / "config" / name, config / name)
    return engine


def test_seed_is_independent_of_private_settings(public_source, tmp_path, monkeypatch):
    clean = tmp_path / "clean"
    resources._stage_config(public_source, clean, "")
    for name in ("engine.yaml", "stock_picks.json", "company_names_zh.yaml", "watchlist_panel.json"):
        (public_source / "config" / name).write_text("这里是本机数据")
    (public_source / ".env").write_text("这里是开发机设置")
    tenant = public_source / ".local" / "desktop-cloud.json"
    tenant.parent.mkdir()
    tenant.write_text("这里是本地运营配置")
    monkeypatch.setenv("DESKTOP_CLOUD_CONFIG", str(tenant))
    other = tmp_path / "other"
    resources._stage_config(public_source, other, "")
    assert {p.name: p.read_bytes() for p in clean.iterdir()} == {p.name: p.read_bytes() for p in other.iterdir()}
    assert not (other / "desktop-cloud.json").exists()
    source = (public_source / "config/stock_picks.example.json").read_bytes()
    assert (other / "stock_picks.json").read_bytes() == source
    catalog = json.loads(source)
    names = yaml.safe_load((other / "company_names_zh.yaml").read_text())["names"]
    assert catalog["watchlist"] == [] and catalog["stocks"]
    assert names == {r["symbol"]: {"zh": r["name_zh"], "en": r["name"]} for r in catalog["stocks"]}


def test_explicit_cloud_accepts_only_public_project_and_key(public_source, tmp_path):
    file = tmp_path / "operating.json"
    public = {"url": "https://example.supabase.co", "publishable_key": "sb_publishable_example"}
    file.write_text(json.dumps(public))
    resources._stage_config(public_source, tmp_path / "allowed", str(file))
    assert json.loads((tmp_path / "allowed/desktop-cloud.json").read_text()) == public
    invalid = [
        dict(public, private="禁止携带的配置"),
        dict(public, publishable_key="服务端密钥示例"),
        dict(public, url="https://example.supabase.co/private"),
        dict(public, url="https://example.invalid"),
    ]
    for i, data in enumerate(invalid):
        file.write_text(json.dumps(data))
        with pytest.raises(ValueError):
            resources._stage_config(public_source, tmp_path / str(i), str(file))


def test_example_with_user_preferences_cannot_ship(public_source, tmp_path):
    path = public_source / "config/stock_picks.example.json"
    catalog = json.loads(path.read_text())
    catalog["stocks"][0]["reason"] = "个人备注"
    path.write_text(json.dumps(catalog))
    with pytest.raises(ValueError):
        resources._stage_config(public_source, tmp_path / "invalid", "")


def test_cloud_example_cannot_accidentally_publish_a_tenant(public_source, tmp_path):
    source = public_source / "config/desktop-cloud.example.json"
    source.write_text(json.dumps({"url": "https://example.supabase.co", "publishable_key": "sb_publishable_example"}))
    with pytest.raises(ValueError, match="示例必须留空"):
        resources._stage_cloud_example(public_source, tmp_path / "reject")
    source.write_text(json.dumps({"url": "", "publishable_key": ""}))
    resources._stage_cloud_example(public_source, tmp_path / "safe")
    assert (tmp_path / "safe/desktop-cloud.example.json").read_bytes() == source.read_bytes()


def test_detail_profiles_and_structured_analysis_work_from_release_config(public_source, tmp_path):
    from datetime import date

    from ibkr_engine.stock_detail import load_company_profiles, profiles_path
    from ibkr_engine.stock_dossier import build_stock_analysis, dossiers_path, load_stock_dossiers

    cfg = tmp_path / "bundle/config"
    resources._stage_config(public_source, cfg, "")
    picks = cfg / "stock_picks.json"
    companies = load_company_profiles(profiles_path(picks))
    assert len(companies) == 35 and companies["AAPL"]["description"]
    assert companies["AAPL"]["description_source"]["url"].startswith("https://www.sec.gov/")
    dossiers = load_stock_dossiers(dossiers_path(picks))
    assert set(dossiers) == {"IBKR", "ANT", "SPCX", "SNDK"}
    package = build_stock_analysis(
        symbol="IBKR", today_et=date(2026, 12, 2), dossier=dossiers["IBKR"], metric_row=None,
        live_price=None, daily_bars=[], pick=None, picks={},
    )
    assert package["has_dossier"] and len(package["periods"]) == 2
    assert package["last_filing"]["form"] == "10-K"
    assert package["performance"]["ipo_split_factor"] == 4


def test_reviewed_profile_with_private_edits_cannot_ship_from_source_zip(public_source, tmp_path):
    path = public_source / "config/company_profiles.json"
    value = json.loads(path.read_text())
    value["profiles"]["AAPL"]["private_note"] = "个人笔记"
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="缺少已审核版本"):
        resources._stage_config(public_source, tmp_path / "invalid", "")


def test_packaged_reference_distributions_preserve_original_friction_scores(tmp_path, monkeypatch):
    from ibkr_engine.picks_volatility import compute_friction_metrics, load_pool_ruler
    import sys

    config = tmp_path / "config"
    config.mkdir()
    ruler = config / "market-ruler.csv"
    resources._stage_market_ruler(ROOT, ruler)
    upstream = ROOT.parent / "screening/picks/output/pool_scores.csv"
    original = load_pool_ruler(upstream)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    built = load_pool_ruler()
    for col in ("adv_usd", "spread_pct", "avg_volume"):
        assert len(built[col]) == 300 and sorted(built[col]) == sorted(original[col])
    assert ruler.read_text().splitlines()[0] == "in_pool,adv_usd,spread_pct,avg_volume"
    bars = [{"open": 100, "high": 105, "low": 98, "close": 100, "volume": 800_000}] * 40
    expected = compute_friction_metrics({}, bars, ruler_path=upstream)
    assert expected["liq_score"] is not None
    assert compute_friction_metrics({}, bars) == expected


def test_templates_have_their_local_assets_in_the_release(tmp_path):
    resources._stage_web(ROOT, tmp_path)
    for template in (tmp_path / "templates").glob("*.html"):
        for asset in re.findall(r"""(?:src|href|data-worklet-url)=["']/(static/[^"'?\s]+)""", template.read_text()):
            assert (tmp_path / asset).is_file(), f"{template.name} 引用的 {asset} 缺少发行资源"


def test_unlisted_web_asset_is_excluded_and_manual_links_resolve(tmp_path):
    source = tmp_path / "engine"
    manifest = source / "deploy/macos/web-assets.txt"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("static/test.js\n")
    static = source / "src/ibkr_engine/web/static"
    static.mkdir(parents=True)
    (static / "test.js").write_text("1")
    (static / "private.js").write_text("2")
    output = tmp_path / "package-web"
    resources._stage_web(source, output)
    assert (output / "static/test.js").read_text() == "1" and not (output / "static/private.js").exists()
    docs = tmp_path / "release/restart/engine/deploy/macos"
    docs.mkdir(parents=True)
    (docs / "README.md").write_text("[说明](验收.md)")
    with pytest.raises(ValueError, match="缺少相对链接目标"):
        resources.verify_manual_links(tmp_path / "release")
    (docs / "验收.md").write_text("验收")
    resources.verify_manual_links(tmp_path / "release")


def test_edited_company_file_uses_reviewed_git_copy_without_changing_worktree(public_source, tmp_path):
    import subprocess

    path = public_source / "config/company_profiles.json"
    approved = path.read_bytes()
    git = ["git", "-C", str(public_source), "-c", "core.hooksPath=/dev/null",
           "-c", "user.name=Release Test", "-c", "user.email=test@example.invalid"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "config/company_profiles.json"], check=True)
    subprocess.run([*git, "-c", "commit.gpgsign=false", "commit", "-qm", "公开资料样本"], check=True)
    path.write_text('{"profiles":{},"private":"本机备注"}')
    resources._stage_config(public_source, tmp_path / "bundle", "")
    assert (tmp_path / "bundle/company_profiles.json").read_bytes() == approved
    assert "本机备注" in path.read_text()
