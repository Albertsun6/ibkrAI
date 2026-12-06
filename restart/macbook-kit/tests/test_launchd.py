"""改动 5：launchd plist 用 Python plistlib 校验（box 上没有 plutil），全部绝对路径、在 ~/ai-stock 下，时间点正确。"""

from __future__ import annotations

import plistlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAUNCHD = ROOT / "launchd"
MAC_ROOT = "/Users/operator/ai-stock"
CLAUDE = "/Users/operator/.local/bin/claude"

sys.path.insert(0, str(ROOT / "scripts"))
import gen_launchd  # noqa: E402


def load_all() -> dict[str, dict]:
    out = {}
    for p in sorted(LAUNCHD.glob("*.plist")):
        with p.open("rb") as fh:
            out[p.name] = plistlib.load(fh)  # 格式不对会直接抛错
    return out


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)


def test_all_plists_parse_and_are_labelled():
    plists = load_all()
    assert len(plists) == 10
    for name, d in plists.items():
        assert d["Label"].startswith("com.fengge.")
        assert name == d["Label"] + ".plist"


def test_committed_plists_match_generator():
    built = gen_launchd.build()
    plists = load_all()
    assert {d["Label"] for d in built.values()} == {d["Label"] for d in plists.values()}
    for d in built.values():
        assert plists[d["Label"] + ".plist"] == d, d["Label"]


def test_all_paths_absolute_under_ai_stock():
    for name, d in load_all().items():
        args = d["ProgramArguments"]
        assert args[0] == f"{MAC_ROOT}/.venv/bin/python", name
        assert args[1].startswith(f"{MAC_ROOT}/scripts/"), name
        assert d["WorkingDirectory"] == MAC_ROOT
        for key in ("StandardOutPath", "StandardErrorPath"):
            assert d[key].startswith(f"{MAC_ROOT}/data/logs/")
        for s in strings(d):
            assert "~" not in s and "$HOME" not in s, (name, s)
            if "/" in s and not s.startswith("en_US"):
                for part in s.split(":"):
                    assert part.startswith("/"), (name, s)
        path_dirs = d["EnvironmentVariables"]["PATH"].split(":")
        assert path_dirs[0] == str(Path(CLAUDE).parent)
        assert "/opt/homebrew/bin" not in path_dirs  # 不依赖 Homebrew


def test_claude_default_is_absolute():
    import yaml

    raw = yaml.safe_load((ROOT / "config" / "default.yaml").read_text(encoding="utf-8"))
    assert raw["claude"]["bin"] == CLAUDE
    from fengge.config import DEFAULT_CLAUDE_BIN

    assert DEFAULT_CLAUDE_BIN == CLAUDE


def test_push_times_hkt():
    plists = {d["Label"]: d for d in load_all().values()}

    def times(label):
        return [(x["Hour"], x["Minute"]) for x in plists[label]["StartCalendarInterval"]]

    # 夏令时的香港时间点在前，冬令时晚一小时的在后
    assert times("com.fengge.overnight") == [(7, 30), (8, 30)]
    assert times("com.fengge.preopen") == [(16, 0), (17, 0)]
    assert times("com.fengge.premarket") == [(20, 0), (21, 0)]
    assert times("com.fengge.macro") == [(20, 40), (21, 40)]
    assert times("com.fengge.postopen") == [(22, 0), (23, 0)]
    assert plists["com.fengge.increment"]["StartInterval"] == 1800
    assert plists["com.fengge.selfcheck"]["StartInterval"] == 900
    assert plists["com.fengge.web"]["KeepAlive"] is True
    assert plists["com.fengge.telegram"]["KeepAlive"] is True


def test_hkt_times_match_scheduler_in_both_dst_modes():
    """plist 里的香港时间点，对应到美东时间正好是 scheduler 的排班时间（夏令时取第一个，冬令时取第二个）。"""
    from datetime import datetime

    from fengge.config import AppConfig
    from fengge.timeutil import ET, HKT, job_et_time

    cfg = AppConfig()
    plists = {d["Label"]: d for d in load_all().values()}
    for job in ("overnight", "preopen", "premarket", "macro", "postopen"):
        et_t = job_et_time(job, cfg.jobs)
        for idx, sample_day in ((0, datetime(2026, 7, 7)), (1, datetime(2026, 12, 8))):
            fire_et = sample_day.replace(hour=et_t.hour, minute=et_t.minute, tzinfo=ET)
            hk = fire_et.astimezone(HKT)
            slot = plists[f"com.fengge.{job}"]["StartCalendarInterval"][idx]
            assert (hk.hour, hk.minute) == (slot["Hour"], slot["Minute"]), (job, idx)
