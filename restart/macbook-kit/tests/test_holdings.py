"""改动 6：真实持仓只读通道（Flex Web Service + 手动录入兜底），快照 600 权限且不含账户号。"""

from __future__ import annotations

import json
import os
import stat
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from fengge.config import AppConfig
from fengge.feed import render_payload
from fengge.portfolio_view import load_view, option_alerts
from fengge_holdings import cli
from fengge_holdings.flex import GET_URL, SEND_URL, FlexClient, FlexError, parse_open_positions

SAMPLE = (Path(__file__).parent / "data" / "flex_open_positions_sample.xml").read_text()
OK_SEND = "<FlexStatementResponse timestamp='x'><Status>Success</Status><ReferenceCode>987654</ReferenceCode><Url>https://ignored.example</Url></FlexStatementResponse>"
WAIT = "<FlexStatementResponse><Status>Warn</Status><ErrorCode>1019</ErrorCode><ErrorMessage>Statement generation in progress. Please try again shortly.</ErrorMessage></FlexStatementResponse>"
BAD_TOKEN = "<FlexStatementResponse><Status>Fail</Status><ErrorCode>1015</ErrorCode><ErrorMessage>Token is invalid.</ErrorMessage></FlexStatementResponse>"


class FakeFlex:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, params):
        self.calls.append((url, dict(params)))
        return self.responses.pop(0)


def test_urls_follow_ibkr_docs():
    assert SEND_URL == "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/SendRequest"
    assert GET_URL == "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/GetStatement"


def test_parse_open_positions_summary_only():
    pos, as_of = parse_open_positions(SAMPLE)
    assert as_of == "2026-09-28"
    assert [p["underlying"] for p in pos] == ["TSLA", "TSLA", "QQQ"]  # LOT 明细行被跳过
    opt = pos[1]
    assert opt["asset_type"] == "option" and opt["qty"] == -2 and opt["strike"] == 255
    assert opt["expiry"] == "2026-10-02" and opt["right"] == "P" and opt["multiplier"] == 100
    assert all("accountId" not in p for p in pos)


def test_flex_client_retries_1019_then_succeeds():
    fake = FakeFlex([OK_SEND, WAIT, WAIT, SAMPLE])
    sleeps = []
    xml_text = FlexClient("tok", "123", transport=fake, sleep=sleeps.append).fetch_positions_xml()
    assert "<FlexQueryResponse" in xml_text
    assert fake.calls[0] == (SEND_URL, {"t": "tok", "q": "123", "v": "3"})
    assert fake.calls[1] == (GET_URL, {"t": "tok", "q": "987654", "v": "3"})
    assert len(sleeps) == 3  # 发请求后等 2 秒 + 两次重试等待


def test_flex_client_non_retryable_error():
    fake = FakeFlex([BAD_TOKEN])
    with pytest.raises(FlexError) as ei:
        FlexClient("tok", "123", transport=fake, sleep=lambda s: None).fetch_positions_xml()
    assert ei.value.code == "1015"


def test_flex_client_requires_credentials():
    with pytest.raises(ValueError):
        FlexClient("", "")


def _mode(p: Path) -> int:
    return stat.S_IMODE(p.stat().st_mode)


def test_cli_without_credentials_uses_manual(tmp_path):
    snap = cli.run(root=tmp_path, env={})
    assert snap["source"] == "none"  # 手动文件只有模板
    manual = tmp_path / "data/holdings/manual_holdings.csv"
    assert manual.exists()
    manual.write_text(manual.read_text() + "TSLA,stock,100,,,,1,240,长期\nTSLA,option,-2,2026-10-02,255,P,100,4.1,卖出 put\n")
    snap = cli.run(root=tmp_path, env={})
    assert snap["source"] == "manual" and len(snap["positions"]) == 2
    out = tmp_path / "data/holdings/snapshot.json"
    assert _mode(out) == 0o600
    assert any("还没配置" in n for n in snap["notes"])


def test_cli_with_flex(tmp_path):
    fake = FakeFlex([OK_SEND, SAMPLE])
    env = {"FENGGE_FLEX_TOKEN": "tok", "FENGGE_FLEX_QUERY_ID": "123"}
    snap = cli.run(root=tmp_path, env=env, transport=fake, sleep=lambda s: None)
    assert snap["source"] == "flex" and snap["as_of"] == "2026-09-28"
    text = (tmp_path / "data/holdings/snapshot.json").read_text()
    assert "U00000000" not in text
    assert _mode(tmp_path / "data/holdings/snapshot.json") == 0o600


def test_cli_flex_failure_falls_back_to_manual(tmp_path):
    fake = FakeFlex([BAD_TOKEN])
    env = {"FENGGE_FLEX_TOKEN": "tok", "FENGGE_FLEX_QUERY_ID": "123"}
    snap = cli.run(root=tmp_path, env=env, transport=fake, sleep=lambda s: None)
    assert snap["source"] in {"manual", "none"}
    assert any("1015" in n for n in snap["notes"])


def test_flex_secrets_file_must_be_600(tmp_path):
    f = tmp_path / "secrets" / "flex.json"
    f.parent.mkdir()
    f.write_text(json.dumps({"token": "t", "query_id": "q"}))
    os.chmod(f, 0o644)
    snap = cli.run(root=tmp_path, env={})
    assert any("600" in n for n in snap["notes"])


def test_empty_flex_secrets_template(tmp_path):
    f = tmp_path / "secrets" / "flex.json"
    f.parent.mkdir()
    f.write_text(json.dumps({"token": "", "query_id": ""}))
    os.chmod(f, 0o600)
    assert cli.load_flex_credentials(f, env={}) is None


# ---------- 简报侧读取 ----------
def _write_snap(data_dir: Path, source="flex", age_hours=1, positions=None):
    p = data_dir / "holdings" / "snapshot.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    gen = (datetime.now(timezone.utc) - timedelta(hours=age_hours)).isoformat()
    p.write_text(json.dumps({"source": source, "as_of": "2026-09-28", "generated_at": gen, "positions": positions or parse_open_positions(SAMPLE)[0], "notes": []}))


def test_view_labels(tmp_path):
    v = load_view(tmp_path)
    assert v.source == "none" and "缺数据" in v.source_label
    _write_snap(tmp_path, source="manual")
    assert "手动录入" in load_view(tmp_path).source_label
    _write_snap(tmp_path, age_hours=40)
    assert "超过 36 小时" in load_view(tmp_path).source_label


def test_option_alerts_short_put(tmp_path):
    _write_snap(tmp_path)
    v = load_view(tmp_path)
    lines = option_alerts(v, {"TSLA": 250.0}, date(2026, 9, 29))
    assert len(lines) == 1 and "🔴 已价内" in lines[0] and "US$51,000" in lines[0]
    lines = option_alerts(v, {"TSLA": 260.0}, date(2026, 9, 29))
    assert "不到 3%" in lines[0]
    lines = option_alerts(v, {"TSLA": 300.0}, date(2026, 9, 20))
    assert lines == []  # 13 天后到期、远离行权价：不提醒


def test_render_payload_marks_source(tmp_path):
    cfg = AppConfig(data_dir=tmp_path)
    bundle_none = {"news": [], "quotes": [], "holdings": [], "alerts": [], "notes": [], "portfolio": load_view(tmp_path)}
    text = render_payload("health", bundle_none, cfg)
    assert "## 真实持仓（只读快照" in text and "缺数据" in text and "不作为下单依据" in text
