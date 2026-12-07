"""SEC EDGAR 半自动投研档案生成模块与 8 只实盘持仓/关注池投研档案回归测试。"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from ibkr_engine.sec_edgar_dossier import (
    atomic_write_dossiers,
    build_edgar_draft,
    extract_last_filing,
    extract_periods_from_companyfacts,
    merge_dossier,
    validate_dossier_integrity,
)
from ibkr_engine.stock_dossier import build_stock_analysis, load_stock_dossiers

ROOT = Path(__file__).resolve().parents[1]
REAL_DOSSIERS = ROOT / "config" / "stock_dossiers.json"


def _sample_submissions() -> dict:
    return {
        "name": "Sample AI Corp",
        "filings": {
            "recent": {
                "form": ["8-K", "10-Q", "10-K"],
                "filingDate": ["2026-11-20", "2026-11-10", "2026-02-25"],
                "reportDate": ["2026-11-20", "2026-09-30", "2025-12-31"],
            }
        },
    }


def _sample_companyfacts() -> dict:
    return {
        "entityName": "Sample AI Corp",
        "facts": {
            "us-gaap": {
                "RevenueFromContractWithCustomerExcludingAssessedTax": {
                    "units": {
                        "USD": [
                            {"start": "2025-07-01", "end": "2025-09-30", "val": 1_000_000_000, "form": "10-Q", "fp": "Q3", "fy": 2025, "filed": "2025-11-08"},
                            {"start": "2026-07-01", "end": "2026-09-30", "val": 1_500_000_000, "form": "10-Q", "fp": "Q3", "fy": 2026, "filed": "2026-11-10"},
                            {"start": "2025-01-01", "end": "2025-12-31", "val": 4_000_000_000, "form": "10-K", "fp": "FY", "fy": 2025, "filed": "2026-02-25"},
                            {"start": "2024-01-01", "end": "2024-12-31", "val": 2_500_000_000, "form": "10-K", "fp": "FY", "fy": 2024, "filed": "2025-02-25"},
                        ]
                    }
                },
                "GrossProfit": {
                    "units": {
                        "USD": [
                            {"start": "2026-07-01", "end": "2026-09-30", "val": 900_000_000, "form": "10-Q", "fp": "Q3", "fy": 2026, "filed": "2026-11-10"},
                        ]
                    }
                },
                "OperatingIncomeLoss": {
                    "units": {
                        "USD": [
                            {"start": "2026-07-01", "end": "2026-09-30", "val": 300_000_000, "form": "10-Q", "fp": "Q3", "fy": 2026, "filed": "2026-11-10"},
                        ]
                    }
                },
                "NetIncomeLoss": {
                    "units": {
                        "USD": [
                            {"start": "2026-07-01", "end": "2026-09-30", "val": 210_000_000, "form": "10-Q", "fp": "Q3", "fy": 2026, "filed": "2026-11-10"},
                        ]
                    }
                },
                "EarningsPerShareDiluted": {
                    "units": {
                        "USD/shares": [
                            {"start": "2026-07-01", "end": "2026-09-30", "val": 0.85, "form": "10-Q", "fp": "Q3", "fy": 2026, "filed": "2026-11-10"},
                        ]
                    }
                },
                "NetCashProvidedByUsedInOperatingActivities": {
                    "units": {
                        "USD": [
                            {"start": "2026-07-01", "end": "2026-09-30", "val": 420_000_000, "form": "10-Q", "fp": "Q3", "fy": 2026, "filed": "2026-11-10"},
                        ]
                    }
                },
                "PaymentsToAcquirePropertyPlantAndEquipment": {
                    "units": {
                        "USD": [
                            {"start": "2026-07-01", "end": "2026-09-30", "val": 120_000_000, "form": "10-Q", "fp": "Q3", "fy": 2026, "filed": "2026-11-10"},
                        ]
                    }
                },
            }
        },
    }


def test_sec_edgar_extract_merge_and_integrity(tmp_path: Path):
    lf = extract_last_filing(_sample_submissions(), "0001234567")
    assert lf["form"] == "10-Q"
    assert lf["period_end"] == "2026-09-30"
    assert lf["filed"] == "2026-11-10"
    assert "CIK=0001234567" in lf["url"]

    periods, ann_rev, ann_basis = extract_periods_from_companyfacts(_sample_companyfacts())
    assert len(periods) == 3
    q3 = periods[0]
    assert q3["period"] == "2026 Q3"
    assert q3["revenue_usd"] == 1_500_000_000
    assert q3["revenue_yoy_pct"] == 50.0
    assert q3["gross_margin_pct"] == 60.0
    assert q3["operating_income_usd"] == 300_000_000
    assert q3["net_income_usd"] == 210_000_000
    assert q3["fcf_usd"] == 300_000_000
    assert q3["eps_diluted"] == 0.85
    # 缺失字段严格保持 None，严禁编造
    fy25 = periods[1]
    assert fy25["revenue_yoy_pct"] == 60.0
    assert fy25["gross_margin_pct"] is None
    assert fy25["fcf_usd"] is None
    assert ann_rev == 4_000_000_000
    assert "10-K" in ann_basis

    draft = build_edgar_draft(
        "SMPL",
        cik="0001234567",
        submissions=_sample_submissions(),
        companyfacts=_sample_companyfacts(),
        today_iso="2026-12-07",
    )
    # 非破坏式合并：保留既有手工核实的 corporate_actions 与 bull_facts
    existing = {
        "symbol": "SMPL",
        "archetype": "frontier_growth",
        "archetype_zh": "手工校准样本",
        "corporate_actions": {"splits": [{"effective_date": "2025-06-01", "ratio": 2.0, "note_zh": "1拆2"}]},
        "bull_facts": ["已核实客观事实"],
    }
    merged = merge_dossier(existing, draft, refresh_periods=True)
    assert merged["archetype_zh"] == "手工校准样本"
    assert merged["corporate_actions"]["splits"][0]["ratio"] == 2.0
    assert merged["bull_facts"] == ["已核实客观事实"]
    assert merged["last_filing"]["form"] == "10-Q"
    assert len(merged["periods"]) == 3

    # 禁词强校验
    with pytest.raises(ValueError, match="禁止词"):
        validate_dossier_integrity({"bull_facts": ["建议买入该股"]})

    # Codex 回归 1：空 SEC 响应 + refresh_periods=True 绝不覆盖既有已核实 periods / annualized_revenue_usd
    empty_draft = build_edgar_draft("SMPL", cik="0001234567", submissions={}, companyfacts={"facts": {}}, today_iso="2026-12-08")
    preserved = merge_dossier(merged, empty_draft, refresh_periods=True)
    assert len(preserved["periods"]) == 3
    assert preserved["annualized_revenue_usd"] == 4_000_000_000
    assert preserved["last_filing"]["form"] == "10-Q"
    assert preserved["updated_at"] == "2026-12-07"

    # Codex 回归 2：10-Q/A 更正申报覆盖原 10-Q，且非自然年财年（如 NVDA FY2027 Q2）正确标注 FY2027 Q2
    amended_facts = {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            {"start": "2026-04-27", "end": "2026-07-26", "val": 96_000_000_000, "form": "10-Q", "fp": "Q2", "fy": 2027, "filed": "2026-08-26"},
                            {"start": "2026-04-27", "end": "2026-07-26", "val": 75_000_000_000, "form": "10-Q/A", "fp": "Q2", "fy": 2027, "filed": "2026-09-10"},
                        ]
                    }
                }
            }
        }
    }
    am_periods, _, _ = extract_periods_from_companyfacts(amended_facts)
    assert am_periods[0]["form"] == "10-Q/A"
    assert am_periods[0]["revenue_usd"] == 75_000_000_000
    assert am_periods[0]["period"] == "FY2027 Q2"

    out = tmp_path / "dossiers.json"
    atomic_write_dossiers(out, {"note": "不写任何目标价", "updated_at": "2026-12-07", "dossiers": {"SMPL": merged}})
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["dossiers"]["SMPL"]["symbol"] == "SMPL"


def test_real_dossiers_cover_all_8_core_symbols():
    dossiers = load_stock_dossiers(REAL_DOSSIERS)
    expected = {"ANT", "SPCX", "SNDK", "IBKR", "CRWV", "NVDA", "GOOGL", "TSLA"}
    assert expected <= set(dossiers)
    validate_dossier_integrity(dossiers)
    for sym in sorted(expected):
        dos = dossiers[sym]
        assert dos.get("last_filing", {}).get("url", "").startswith("https://www.sec.gov/")
        assert len(dos.get("periods") or []) >= 2
        analysis = build_stock_analysis(
            symbol=sym,
            today_et=date(2026, 12, 7),
            dossier=dos,
            metric_row={"shares": 1_000_000_000, "mcap": 100_000_000_000},
            live_price=100.0,
            daily_bars=[{"date": "2026-12-04", "open": 98, "high": 101, "low": 97, "close": 100}],
            pick=None,
            picks={"stocks": [], "watchlist": []},
        )
        assert analysis["has_dossier"] is True
        assert analysis["symbol"] == sym
