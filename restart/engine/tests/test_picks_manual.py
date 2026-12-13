"""选股页搜索点选加进当前分组。手动名单不进 stock_picks.json，脚本重写名单也不带走它。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.picks_manual import add_member, load_members, manual_path
from ibkr_engine.stock_picks import load_stock_picks
from ibkr_engine.web.app import create_app
from ibkr_engine.web.desk_boot import desk_boot

NAMES = Path(__file__).resolve().parents[1] / "config" / "company_names_zh.yaml"
RUN_PICKS = Path(__file__).resolve().parents[2] / "screening" / "picks" / "run_picks.py"

PICKS = {
    "ok": True,
    "rows": [
        {"symbol": "NVDA", "display_name": "英伟达", "group": "AI 产业链"},
        {"symbol": "AAPL", "display_name": "苹果", "group": "科技"},
    ],
    "groups": [{"bucket": "AI 产业链"}, {"bucket": "科技"}],
    "watchlist": [{"symbol": "NOK"}],
}


def _stock(symbol: str, bucket: str, name_zh: str) -> dict:
    return {
        "symbol": symbol,
        "name": symbol,
        "name_zh": name_zh,
        "bucket": bucket,
        "rank": 1,
    }


def test_add_rejects_option_and_blank_group_without_writing(tmp_path):
    path = tmp_path / "picks_manual.json"
    option = add_member(path, symbol="NOK Sep18'26 10.5 PUT", group="科技")
    assert option["ok"] is False and "期权" in option["error"]
    blank = add_member(path, symbol="ORCL", group="  ")
    assert blank["ok"] is False and "分组" in blank["error"]
    junk = add_member(path, symbol="随便添加", group="科技")
    assert junk["ok"] is False
    assert not path.exists()


def test_same_symbol_and_group_is_one_row(tmp_path):
    path = tmp_path / "picks_manual.json"
    first = add_member(path, symbol="orcl", name="", group="科技", names_path=NAMES)
    assert first["ok"] is True and first["already"] is False
    assert first["symbol"] == "ORCL" and first["name"] == "甲骨文" and first["group"] == "科技"
    again = add_member(path, symbol="ORCL", name="甲骨文", group="科技", names_path=NAMES)
    assert again["ok"] is True and again["already"] is True
    other = add_member(path, symbol="ORCL", name="甲骨文", group="AI 产业链", names_path=NAMES)
    assert other["already"] is False
    rows = load_members(path)
    assert [(row["symbol"], row["group"]) for row in rows] == [("ORCL", "科技"), ("ORCL", "AI 产业链")]


def test_boot_merges_manual_without_dropping_script_rows():
    manual = [
        {"symbol": "ORCL", "name": "甲骨文", "group": "科技"},
        {"symbol": "NVDA", "name": "英伟达", "group": "科技"},
        {"symbol": "SNOW", "name": "SNOW", "group": "全部"},
        {"symbol": "IBM", "name": "IBM", "group": "关注"},
    ]
    boot = desk_boot(PICKS, manual)
    by = {row["symbol"]: row for row in boot["rows"]}
    assert by["AAPL"] == {"symbol": "AAPL", "name": "苹果", "group": "科技"}
    assert by["NVDA"]["group"] == "AI 产业链"
    assert by["NVDA"]["extra"] == ["科技"]
    assert by["ORCL"]["group"] == "科技"
    assert by["SNOW"]["group"] == ""
    assert by["IBM"]["group"] == ""
    assert boot["groups"] == ["AI 产业链", "科技"]
    assert boot["watch"] == ["NOK", "IBM"]
    assert boot["manual_watch"] == ["IBM"]
    assert "全部" not in boot["groups"]


def test_script_rewrite_keeps_manual_members(tmp_path):
    picks_path = tmp_path / "stock_picks.json"
    manual = tmp_path / "data" / "picks_manual.json"
    picks_path.write_text(
        json.dumps(
            {
                "title": "选股",
                "stocks": [
                    _stock("NVDA", "AI 产业链", "英伟达"),
                    _stock("AAPL", "科技", "苹果"),
                ],
                "watchlist": [{"symbol": "NOK"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert add_member(manual, symbol="ORCL", group="科技", names_path=NAMES)["name"] == "甲骨文"
    assert add_member(manual, symbol="NVDA", name="英伟达", group="科技")["already"] is False
    assert add_member(manual, symbol="AAPL", name="苹果", group="科技")["already"] is False
    before = desk_boot(load_stock_picks(picks_path), load_members(manual))
    before_nvda = next(row for row in before["rows"] if row["symbol"] == "NVDA")
    assert before_nvda["group"] == "AI 产业链" and before_nvda["extra"] == ["科技"]

    # 选股脚本整份重写名单：NVDA 掉出，AAPL 还在。手动文件不动。
    picks_path.write_text(
        json.dumps(
            {"title": "选股", "stocks": [_stock("AAPL", "科技", "苹果")], "watchlist": []},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    saved = json.loads(manual.read_text(encoding="utf-8"))
    assert [row["symbol"] for row in saved["members"]] == ["ORCL", "NVDA", "AAPL"]
    assert "picks_manual" not in picks_path.read_text(encoding="utf-8")
    after = desk_boot(load_stock_picks(picks_path), load_members(manual))
    by = {row["symbol"]: row for row in after["rows"]}
    assert set(by) == {"AAPL", "ORCL", "NVDA"}
    assert by["AAPL"]["group"] == "科技" and "extra" not in by["AAPL"]
    assert by["ORCL"]["group"] == "科技" and by["ORCL"]["name"] == "甲骨文"
    assert by["NVDA"]["group"] == "科技"


def test_pick_script_warns_and_does_not_write_manual_store():
    src = RUN_PICKS.read_text(encoding="utf-8")
    assert "picks_manual.json" in src
    assert "不读、不写" in src
    assert "manual_path" not in src
    assert "add_member" not in src


def test_api_add_shows_on_picks_page_and_leaves_script_file(engine):
    script = engine.cfg.stock_picks_path.read_bytes()
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    added = client.post("/api/picks/groups", json={"symbol": "orcl", "group": "科技"})
    assert added.status_code == 200, added.text
    body = added.json()
    assert body["ok"] is True and body["already"] is False
    assert body["symbol"] == "ORCL" and body["name"] == "甲骨文" and body["group"] == "科技"
    again = client.post("/api/picks/groups", json={"symbol": "ORCL", "group": "科技"})
    assert again.json()["already"] is True
    option = client.post("/api/picks/groups", json={"symbol": "AAPL Sep18'26 180 CALL", "group": "科技"})
    assert option.status_code == 400 and "期权" in option.json()["error"]

    page = client.get("/picks")
    assert page.status_code == 200
    raw = page.text.split('id="desk-boot">', 1)[1].split("</script>", 1)[0]
    boot = json.loads(raw)
    row = next(item for item in boot["rows"] if item["symbol"] == "ORCL")
    assert row["group"] == "科技" and row["name"] == "甲骨文"
    stored = json.loads((engine.cfg.data_dir / "picks_manual.json").read_text(encoding="utf-8"))
    assert stored["members"][0]["symbol"] == "ORCL"
    assert engine.cfg.stock_picks_path.read_bytes() == script
    assert manual_path(engine.cfg.data_dir) != engine.cfg.stock_picks_path
