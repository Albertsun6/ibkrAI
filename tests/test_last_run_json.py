"""约定 B：last_run.json 以 tasks 为准，顶层 status 不表示别的任务。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.update_last_run import apply_update, migrate  # noqa: E402

# 形状来自 claude/reports 上 2026-10-05 的 state/last_run.json（去掉长列表）。
STALE = {
    "premarket": "2026-09-11T15:48:00Z",
    "intraday": "2026-09-15T20:16:00Z",
    "close": "2026-09-14T20:32:38Z",
    "status": "failed",
    "missing": [
        "close 2026-09-15: VIX/VIX9D/VIX3M/VIX6M get_price_snapshot 全部 REJECT"
    ],
    "intraday_runs": 7,
    "intraday_expected": 7,
    "last_attempt_premarket": "2026-09-15T12:40:24Z",
    "last_attempt_premarket_status": "failed",
    "last_attempt_close": "2026-09-15T20:36:24Z",
    "last_attempt_close_status": "failed",
    "intraday_range": "2026-10-05T08:54:44Z",
    "intraday_range_status": "ok",
    "last_attempt_intraday_range": "2026-10-05T08:54:44Z",
    "last_attempt_intraday_range_status": "ok",
    "intraday_news": "2026-10-05T09:00:00Z",
    "intraday_news_status": "ok",
    "last_attempt_intraday_news": "2026-10-05T09:00:00Z",
    "last_attempt_intraday_news_status": "ok",
    "intraday_news_sources": ["Finnhub_news_general", "SEC_EDGAR_Atom"],
    "premarket_news": "2026-10-05T13:51:00Z",
    "premarket_news_status": "ok_partial_edgar",
    "last_attempt_premarket_news": "2026-10-05T13:51:00Z",
    "premarket_news_failed": ["EDGAR INTC IncompleteRead"],
}


class MigrateTests(unittest.TestCase):
    def test_stale_top_level_status_does_not_apply_to_later_tasks(self):
        data = migrate(STALE)
        self.assertNotIn("status", data)
        self.assertNotIn("missing", data)
        self.assertEqual(data["tasks"]["close"]["status"], "failed")
        self.assertEqual(data["tasks"]["close"]["last_success"], "2026-09-14T20:32:38Z")
        self.assertEqual(data["tasks"]["close"]["last_attempt"], "2026-09-15T20:36:24Z")
        self.assertIn("VIX", data["tasks"]["close"]["missing"][0])
        self.assertEqual(data["tasks"]["intraday_news"]["status"], "ok")
        self.assertEqual(data["tasks"]["intraday_range"]["status"], "ok")
        self.assertEqual(data["tasks"]["premarket_news"]["status"], "ok_partial_edgar")
        self.assertEqual(data["tasks"]["premarket_news"]["missing"], ["EDGAR INTC IncompleteRead"])
        self.assertEqual(data["tasks"]["premarket"]["status"], "failed")
        self.assertEqual(data["tasks"]["premarket"]["last_success"], "2026-09-11T15:48:00Z")
        self.assertNotIn("status", data["tasks"]["intraday"])
        self.assertEqual(data["tasks"]["intraday"]["last_success"], "2026-09-15T20:16:00Z")
        self.assertEqual(data["intraday_news_sources"], ["Finnhub_news_general", "SEC_EDGAR_Atom"])
        self.assertEqual(data["intraday_runs"], 7)

    def test_migrate_is_stable(self):
        once = migrate(STALE)
        twice = migrate(once)
        self.assertEqual(once, twice)

    def test_unmatched_legacy_missing_is_kept_out_of_other_tasks(self):
        raw = {
            "status": "failed",
            "missing": ["没有任务名前缀的旧句子"],
            "intraday_news": "2026-10-05T09:00:00Z",
            "intraday_news_status": "ok",
        }
        data = migrate(raw)
        self.assertEqual(data["tasks"]["intraday_news"]["status"], "ok")
        self.assertNotIn("missing", data["tasks"]["intraday_news"])
        self.assertEqual(data["retired_top_level_missing"], ["没有任务名前缀的旧句子"])
        self.assertNotIn("status", data)


class UpdateTests(unittest.TestCase):
    def test_new_ok_task_strips_stale_status_and_keeps_close_failed(self):
        data = apply_update(STALE, "intraday_news", "ok", "2026-10-05T14:36:00Z", [])
        self.assertNotIn("status", data)
        self.assertNotIn("missing", data)
        self.assertEqual(data["tasks"]["intraday_news"]["status"], "ok")
        self.assertEqual(data["tasks"]["intraday_news"]["last_success"], "2026-10-05T14:36:00Z")
        self.assertEqual(data["intraday_news"], "2026-10-05T14:36:00Z")
        self.assertEqual(data["intraday_news_status"], "ok")
        self.assertEqual(data["tasks"]["close"]["status"], "failed")
        self.assertEqual(data["close"], "2026-09-14T20:32:38Z")
        self.assertEqual(data["intraday_news_sources"][0], "Finnhub_news_general")

    def test_failed_does_not_move_last_success(self):
        data = apply_update(
            STALE,
            "close",
            "failed",
            "2026-10-06T20:30:00Z",
            ["close 2026-10-06: VIX 不可用"],
        )
        self.assertEqual(data["tasks"]["close"]["status"], "failed")
        self.assertEqual(data["tasks"]["close"]["last_success"], "2026-09-14T20:32:38Z")
        self.assertEqual(data["close"], "2026-09-14T20:32:38Z")
        self.assertEqual(data["last_attempt_close"], "2026-10-06T20:30:00Z")
        self.assertEqual(data["tasks"]["close"]["missing"], ["close 2026-10-06: VIX 不可用"])
        self.assertEqual(data["tasks"]["intraday_news"]["status"], "ok")

    def test_partial_advances_last_success(self):
        data = apply_update(
            {},
            "premarket_news",
            "ok_partial_edgar",
            "2026-10-05T13:51:00+00:00",
            ["EDGAR INTC IncompleteRead"],
        )
        self.assertEqual(data["tasks"]["premarket_news"]["last_success"], "2026-10-05T13:51:00Z")
        self.assertEqual(data["premarket_news_status"], "ok_partial_edgar")
        self.assertNotIn("status", data)

    def test_push_failure_rolls_back_same_attempt(self):
        first = apply_update({}, "premarket", "ok", "2026-10-06T12:30:00Z", [])
        self.assertEqual(first["tasks"]["premarket"]["last_success"], "2026-10-06T12:30:00Z")
        second = apply_update(first, "premarket", "failed", "2026-10-06T12:30:00Z", ["git push 被拒"])
        self.assertEqual(second["tasks"]["premarket"]["status"], "failed")
        self.assertNotIn("last_success", second["tasks"]["premarket"])
        self.assertNotIn("premarket", second)

        prior = apply_update({}, "premarket", "ok", "2026-10-05T12:30:00Z", [])
        published = apply_update(prior, "premarket", "ok", "2026-10-06T12:30:00Z", [])
        rolled = apply_update(published, "premarket", "failed", "2026-10-06T12:30:00Z", ["git push 被拒"])
        self.assertEqual(rolled["tasks"]["premarket"]["last_success"], "2026-10-05T12:30:00Z")
        self.assertEqual(rolled["premarket"], "2026-10-05T12:30:00Z")
        self.assertEqual(rolled["premarket_status"], "failed")

    def test_extra_cannot_restore_top_level_status(self):
        with self.assertRaises(ValueError):
            apply_update({}, "intraday", "ok", "2026-10-05T14:00:00Z", [], {"status": "failed"})
        data = apply_update(
            {},
            "close",
            "ok",
            "2026-10-06T20:30:00Z",
            [],
            {"intraday_runs": 7, "intraday_expected": 7},
        )
        self.assertEqual(data["intraday_runs"], 7)
        self.assertNotIn("status", data)

    def test_rejects_naive_time_and_bad_task(self):
        with self.assertRaises(ValueError):
            apply_update({}, "intraday", "ok", "2026-10-05T14:00:00", [])
        with self.assertRaises(ValueError):
            apply_update({}, "Intraday", "ok", "2026-10-05T14:00:00Z", [])


class CliTests(unittest.TestCase):
    def test_cli_writes_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "last_run.json"
            path.write_text(json.dumps(STALE), encoding="utf-8")
            script = ROOT / "scripts" / "update_last_run.py"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--file",
                    str(path),
                    "--task",
                    "intraday_range",
                    "--status",
                    "ok",
                    "--at",
                    "2026-10-05T18:00:00Z",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn("status", saved)
            self.assertEqual(saved["tasks"]["intraday_range"]["status"], "ok")
            self.assertEqual(saved["tasks"]["close"]["status"], "failed")
            self.assertEqual(saved["tasks"]["intraday_range"]["last_success"], "2026-10-05T18:00:00Z")


if __name__ == "__main__":
    unittest.main()
