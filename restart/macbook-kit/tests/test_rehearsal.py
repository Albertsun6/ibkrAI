"""端到端演练脚本（离线模式）：假 IB + 模板桩 Claude + 假 Telegram，整条链路跑通。"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import rehearse_briefing  # noqa: E402


def test_offline_rehearsal(tmp_path, monkeypatch):
    # 演练持仓中的 TSLA 期权于这天到期，按美东盘前时刻生成提醒。
    monkeypatch.setattr("fengge.timeutil.now_utc", lambda: datetime(2026, 10, 2, 12, tzinfo=timezone.utc))
    out = tmp_path / "sample.md"
    assert rehearse_briefing.main(["--offline", "--out", str(out), "--workdir", str(tmp_path / "work")]) == 0
    text = out.read_text(encoding="utf-8")
    assert "不是 Claude" in text
    assert "订单 [(1, 'AAPL', 'filled')]" in text
    assert "简报 #1 打分 = 4" in text
    assert "已忽略订单建议" in text           # 期权提醒里的订单没有进入下单流程
    assert "🔴 已价内" in text                 # 期权到期提醒读的是持仓快照
    assert "来源：手动录入" in text
    assert "一键停止仍为 关闭" in text          # 陌生 chat 的 /stop 被忽略
    assert "U00000000" not in text
