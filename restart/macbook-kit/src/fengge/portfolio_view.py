"""简报侧读取真实持仓快照（data/holdings/snapshot.json）。

- 只读 JSON 文件，不 import fengge_holdings（写快照的独立进程）。
- 只给简报用：持仓体检、期权到期提醒、新闻相关度打分。
- 下单模块（orders / guard / ibkr_client / paper_only）不 import 本模块，也不读这份快照；
  tests/test_isolation.py 静态检查保证。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

STALE_HOURS = 36
HKT = ZoneInfo("Asia/Hong_Kong")


def _hkt_text(iso: str | None) -> str:
    try:
        return datetime.fromisoformat(str(iso)).astimezone(HKT).strftime("%Y-%m-%d %H:%M") + " 香港时间"
    except (TypeError, ValueError):
        return str(iso)[:16]


def snapshot_path(data_dir: Path) -> Path:
    return Path(data_dir) / "holdings" / "snapshot.json"


@dataclass
class PortfolioView:
    source: str = "none"  # flex | manual | none
    as_of: str | None = None
    generated_at: str | None = None
    positions: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    stale: bool = False

    @property
    def source_label(self) -> str:
        base = {
            "flex": "IBKR Flex 报表（只读）",
            "manual": "手动录入",
            "none": "缺数据（Flex 未配置、手动录入为空）",
        }.get(self.source, self.source)
        if self.as_of:
            base += f"，截至 {self.as_of}"
        elif self.generated_at:
            base += f"，生成于 {_hkt_text(self.generated_at)}"
        if self.stale:
            base += "；⚠ 超过 36 小时没更新"
        return base

    def stock_symbols(self) -> list[str]:
        return sorted({(p.get("underlying") or p.get("symbol") or "").upper() for p in self.positions if p.get("symbol")})

    def options(self) -> list[dict[str, Any]]:
        return [p for p in self.positions if p.get("asset_type") == "option"]


def load_view(data_dir: Path, now: datetime | None = None) -> PortfolioView:
    path = snapshot_path(data_dir)
    if not path.exists():
        return PortfolioView(notes=["还没有持仓快照（scripts/run_holdings.py 还没跑过）"])
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return PortfolioView(notes=[f"持仓快照读取失败：{exc}"])
    view = PortfolioView(
        source=str(raw.get("source") or "none"),
        as_of=raw.get("as_of"),
        generated_at=raw.get("generated_at"),
        positions=list(raw.get("positions") or []),
        notes=list(raw.get("notes") or []),
    )
    now = now or datetime.now(timezone.utc)
    try:
        gen = datetime.fromisoformat(str(view.generated_at))
        view.stale = (now - gen).total_seconds() > STALE_HOURS * 3600
    except (TypeError, ValueError):
        view.stale = True
    return view


def option_alerts(view: PortfolioView, prices: dict[str, float | None], today: date) -> list[str]:
    """期权到期提醒（精简版，按计划书 6.3）：
    - 7 天内到期的都列出；
    - 卖出 put：已价内，或离到期 ≤5 天且股价在行权价上方 3% 以内 → 标红，并算被行权需要的资金。
    """
    lines: list[str] = []
    for p in view.options():
        exp = p.get("expiry")
        try:
            exp_d = date.fromisoformat(str(exp)[:10])
        except (TypeError, ValueError):
            lines.append(f"- {p.get('underlying')} 期权到期日不明，请核对")
            continue
        days = (exp_d - today).days
        if days < 0:
            continue
        und = (p.get("underlying") or p.get("symbol") or "").upper()
        qty = float(p.get("qty") or 0)
        strike = p.get("strike")
        right = (p.get("right") or "").upper()
        mult = float(p.get("multiplier") or 100)
        px = prices.get(und)
        flag = ""
        if right == "P" and qty < 0 and strike:
            need = abs(qty) * float(strike) * mult
            if px is not None and px < float(strike):
                flag = f"🔴 已价内（股价 {px} < 行权价 {strike}），被行权需约 US${need:,.0f} 接股"
            elif px is not None and days <= 5 and px <= float(strike) * 1.03:
                flag = f"🔴 离到期 {days} 天且股价 {px} 距行权价 {strike} 不到 3%，被行权需约 US${need:,.0f}"
            elif px is None:
                flag = "（没有取到标的价格，无法判断被行权风险）"
        if days <= 7 or flag.startswith("🔴"):
            side = "卖出" if qty < 0 else "买入"
            lines.append(
                f"- {und} {exp_d.isoformat()} {strike}{right} {side} {abs(qty):g} 张，还有 {days} 天到期 {flag}".rstrip()
            )
    return lines
