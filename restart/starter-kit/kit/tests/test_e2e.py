from __future__ import annotations

from pathlib import Path

from fengge.demo import run_demo


def test_mock_end_to_end(tmp_path: Path):
    out = run_demo(tmp_path / "demo", wait=False)
    assert out["result"]["ok"] is True
    assert out["filled"] == [1], "expected a single paper fill after countdown"
    actions = [row["action"] for row in out["logs"]]
    assert actions.count("propose") == 1
    assert "fill" in actions
    statuses = [row["status"] for row in out["logs"]]
    assert "pending_review" in statuses
    assert "filled" in statuses
