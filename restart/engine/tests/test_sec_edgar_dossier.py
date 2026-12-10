"""SEC EDGAR 半自动投研档案生成模块与 20 只高权重持仓/关注/高频池投研档案回归测试。"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from ibkr_engine.sec_edgar_dossier import (
    SecNotFoundError,
    atomic_write_dossiers,
    build_edgar_draft,
    detect_non_usd_revenue_currencies,
    extract_last_filing,
    extract_periods_from_companyfacts,
    fetch_sec_json,
    merge_dossier,
    resolve_ticker_meta,
    validate_dossier_integrity,
)
from ibkr_engine.stock_dossier import build_stock_analysis, load_stock_dossiers

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]
REAL_DOSSIERS = ROOT / "config" / "stock_dossiers.json"
REAL_PICKS = ROOT / "config" / "stock_picks.json"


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


def test_comparative_fy_label_and_interim_6m_fallback():
    """回归：年报内附带去年比较期（同标 fy=2025）不撞车，且 6-K 半年报无单季时正常提取并年化。"""
    comp_facts = {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            {
                                "start": "2024-01-01",
                                "end": "2024-12-31",
                                "val": 91_500_000,
                                "form": "20-F",
                                "fp": "FY",
                                "fy": 2025,
                                "filed": "2026-04-30",
                            },
                            {
                                "start": "2025-01-01",
                                "end": "2025-12-31",
                                "val": 529_800_000,
                                "form": "20-F",
                                "fp": "FY",
                                "fy": 2025,
                                "filed": "2026-04-30",
                            },
                        ]
                    }
                }
            }
        }
    }
    periods, ann_rev, ann_basis = extract_periods_from_companyfacts(comp_facts)
    assert [p["period"] for p in periods] == ["FY2025 全年", "FY2024 全年"]
    assert [p["period_end"] for p in periods] == ["2025-12-31", "2024-12-31"]
    assert ann_rev == 529_800_000
    assert "20-F" in ann_basis

    interim_facts = {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            {
                                "start": "2026-01-01",
                                "end": "2026-06-30",
                                "val": 1_200_000_000,
                                "form": "6-K",
                                "fp": "H1",
                                "fy": 2026,
                                "filed": "2026-08-15",
                            }
                        ]
                    }
                }
            }
        }
    }
    i_periods, i_ann, i_basis = extract_periods_from_companyfacts(interim_facts)
    assert len(i_periods) == 1
    assert i_periods[0]["period"] == "2026 上半年"
    assert i_ann == 2_400_000_000
    assert "上半年" in i_basis


def test_ifrs_single_taxonomy_and_non_usd_currency_guard():
    """回归：ifrs-full 独立映射且公司级单一准则锁定；原生 EUR 绝不折算进 *_usd。"""
    ifrs_facts = {
        "entityName": "TSMC Sample",
        "facts": {
            "us-gaap": {
                # 故意放置一个旧年份 us-gaap，验证不会与较新 ifrs-full 混拼指标
                "Revenues": {
                    "units": {
                        "USD": [
                            {"start": "2020-01-01", "end": "2020-12-31", "val": 10_000_000, "form": "20-F", "fp": "FY", "fy": 2020, "filed": "2021-04-01"}
                        ]
                    }
                },
                "GrossProfit": {
                    "units": {
                        "USD": [
                            {"start": "2024-01-01", "end": "2024-12-31", "val": 1_000_000, "form": "20-F", "fp": "FY", "fy": 2024, "filed": "2025-04-17"}
                        ]
                    }
                },
            },
            "ifrs-full": {
                "Revenue": {
                    "units": {
                        "USD": [
                            {"start": "2024-01-01", "end": "2024-12-31", "val": 88_268_000_000, "form": "20-F", "fp": "FY", "fy": 2024, "filed": "2025-04-17"}
                        ]
                    }
                },
                "ProfitLossFromOperatingActivities": {
                    "units": {
                        "USD": [
                            {"start": "2024-01-01", "end": "2024-12-31", "val": 40_000_000_000, "form": "20-F", "fp": "FY", "fy": 2024, "filed": "2025-04-17"}
                        ]
                    }
                },
                "DilutedEarningsLossPerShare": {
                    "units": {
                        "USD / shares": [
                            {"start": "2024-01-01", "end": "2024-12-31", "val": 7.05, "form": "20-F", "fp": "FY", "fy": 2024, "filed": "2025-04-17"}
                        ]
                    }
                },
            },
        },
    }
    periods, ann_rev, ann_basis = extract_periods_from_companyfacts(ifrs_facts)
    assert len(periods) == 1
    assert periods[0]["period"] == "FY2024 全年"
    assert periods[0]["revenue_usd"] == 88_268_000_000
    assert periods[0]["operating_income_usd"] == 40_000_000_000
    assert periods[0]["eps_diluted"] == 7.05
    # GrossProfit 仅存在于 us-gaap 中，单准则锁定后绝不跨准则混入
    assert periods[0]["gross_margin_pct"] is None
    assert "IFRS" in periods[0]["quality_note_zh"]
    assert ann_rev == 88_268_000_000
    assert "IFRS" in ann_basis

    eur_only_facts = {
        "facts": {
            "ifrs-full": {
                "RevenueFromContractsWithCustomers": {
                    "units": {
                        "EUR": [
                            {"start": "2025-01-01", "end": "2025-12-31", "val": 19_889_000_000, "form": "20-F", "fp": "FY", "fy": 2025, "filed": "2026-03-05"}
                        ]
                    }
                }
            }
        }
    }
    assert detect_non_usd_revenue_currencies(eur_only_facts) == ["EUR"]
    nok_sub = {
        "name": "NOKIA CORP",
        "filings": {
            "recent": {
                "form": ["6-K", "20-F"],
                "filingDate": ["2026-12-08", "2026-03-05"],
                "reportDate": ["2026-12-08", "2025-12-31"],
                "accessionNumber": ["0001-26-000002", "0001-26-000001"],
            }
        },
    }
    nok_draft = build_edgar_draft("NOK", cik="0000924613", submissions=nok_sub, companyfacts=eur_only_facts, today_iso="2026-12-10")
    assert nok_draft["last_filing"]["form"] == "20-F"
    assert nok_draft["periods"] == []
    assert nok_draft["annualized_revenue_usd"] is None
    assert "EUR" in nok_draft["last_filing"]["note_zh"]

    ffd_only = {"facts": {"ffd": {}}}
    assert detect_non_usd_revenue_currencies(ffd_only) == []
    skhy_sub = {
        "name": "SK hynix Inc.",
        "filings": {"recent": {"form": ["424B4"], "filingDate": ["2026-07-10"], "reportDate": [""]}},
    }
    skhy_draft = build_edgar_draft("SKHY", cik="0002120882", submissions=skhy_sub, companyfacts=ffd_only, today_iso="2026-12-10")
    assert "尚无 SEC XBRL" in skhy_draft["last_filing"]["note_zh"]
    assert "EUR" not in skhy_draft["last_filing"]["note_zh"]


def test_fetch_sec_json_gzip_404_and_rate_limit(monkeypatch):
    """回归：gzip 解压、404 免重试抛 SecNotFoundError、以及重试期间的内层限速。"""
    import gzip
    import urllib.error
    import ibkr_engine.sec_edgar_dossier as mod

    calls: list[float] = []
    now = [100.0]

    def fake_monotonic() -> float:
        return now[0]

    def fake_sleep(dt: float) -> None:
        now[0] += dt

    monkeypatch.setattr(mod.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(mod.time, "sleep", fake_sleep)
    monkeypatch.setattr(mod, "_LAST_REQ_TS", 0.0)

    class _Resp:
        def __init__(self, raw: bytes, headers: dict[str, str]):
            self._raw = raw
            self.headers = headers

        def read(self) -> bytes:
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    payload = gzip.compress(json.dumps({"ok": True}).encode("utf-8"))

    def fake_urlopen_gzip(req, timeout=20.0):
        assert req.get_header("Accept-encoding") == "gzip"
        calls.append(now[0])
        return _Resp(payload, {"Content-Encoding": "gzip"})

    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen_gzip)
    assert fetch_sec_json("https://data.sec.gov/test1.json", min_interval_sec=0.25) == {"ok": True}
    assert fetch_sec_json("https://data.sec.gov/test2.json", min_interval_sec=0.25) == {"ok": True}
    assert calls[1] - calls[0] >= 0.25 - 1e-9

    # HTTP 404 不重试
    attempts_404 = 0

    def fake_urlopen_404(req, timeout=20.0):
        nonlocal attempts_404
        attempts_404 += 1
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen_404)
    with pytest.raises(SecNotFoundError):
        fetch_sec_json("https://data.sec.gov/missing.json", retries=3, min_interval_sec=0.0)
    assert attempts_404 == 1


def test_merge_dossier_protects_curated_last_filing_and_periods():
    """回归：refresh_periods=True 时不冲刷同日同表单手工 period_end/note_zh 与手工多期列表。"""
    existing = {
        "symbol": "ANT",
        "archetype": "frontier_growth",
        "updated_at": "2026-12-02",
        "last_filing": {
            "form": "424B4",
            "period_end": "2026-09-30",
            "filed": "2026-11-19",
            "url": "https://www.sec.gov/edgar/browse/?CIK=0002130357",
            "note_zh": "IPO 最终招股说明书（人工校准）",
        },
        "periods": [
            {"period": "2026 前三季", "period_end": "2026-09-30", "revenue_usd": 33_200_000_000},
            {"period": "2025 全年", "period_end": "2025-12-31", "revenue_usd": 4_600_000_000},
        ],
        "annualized_revenue_usd": 44_266_666_667,
    }
    generated = {
        "symbol": "ANT",
        "archetype": "sec_edgar_draft",
        "updated_at": "2026-12-10",
        "last_filing": {
            "form": "424B4",
            "period_end": None,
            "filed": "2026-11-19",
            "accession": "0002130357-26-000010",
            "url": "https://www.sec.gov/edgar/browse/?CIK=0002130357",
            "note_zh": "自动生成占位说明",
        },
        "periods": [{"period": "2026 前三季", "period_end": "2026-09-30", "revenue_usd": 33_200_000_000}],
        "annualized_revenue_usd": 40_000_000_000,
    }
    merged = merge_dossier(existing, generated, refresh_periods=True)
    assert merged["last_filing"]["period_end"] == "2026-09-30"
    assert merged["last_filing"]["note_zh"] == "IPO 最终招股说明书（人工校准）"
    assert merged["last_filing"]["accession"] == "0002130357-26-000010"
    assert len(merged["periods"]) == 2
    assert merged["annualized_revenue_usd"] == 44_266_666_667


def test_build_script_from_picks_and_ticker_resolution():
    """回归：--from-picks 读取 stocks + watchlist，且 resolve_ticker_meta 支持 . 与 - 互转。"""
    import importlib.util
    import types

    spec = importlib.util.spec_from_file_location("build_sec_dossiers", REPO_ROOT / "scripts" / "build_sec_dossiers.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    args = types.SimpleNamespace(
        symbols="",
        from_picks=True,
        picks_path=str(REAL_PICKS),
        from_watchlist=False,
        watchlist_path="",
    )
    syms = mod._load_symbols(args)
    assert len(syms) == 46
    assert "NBIS" in syms and "TSM" in syms and "NOK" in syms and "SKHY" in syms

    tm = {"BRK-B": {"cik": "0001067983", "title": "BERKSHIRE HATHAWAY INC"}}
    assert resolve_ticker_meta("BRK.B", tm) == tm["BRK-B"]
    assert resolve_ticker_meta("BRK-B", tm) == tm["BRK-B"]


def test_real_dossiers_cover_all_picks_and_core_symbols():
    dossiers = load_stock_dossiers(REAL_DOSSIERS)
    picks_doc = json.loads(REAL_PICKS.read_text(encoding="utf-8"))
    pick_syms = {
        str(x["symbol"]).strip().upper()
        for x in (picks_doc.get("stocks") or []) + (picks_doc.get("watchlist") or [])
        if isinstance(x, dict) and x.get("symbol")
    }
    expected = pick_syms | {"IBKR"}
    assert len(pick_syms) == 46
    assert expected == set(dossiers)
    validate_dossier_integrity(dossiers)

    for sym in sorted(expected):
        dos = dossiers[sym]
        assert dos.get("last_filing", {}).get("url", "").startswith("https://www.sec.gov/")
        assert dos.get("last_filing", {}).get("form"), f"{sym} 缺少 last_filing.form"
        periods = dos.get("periods") or []
        labels = [p.get("period") for p in periods]
        assert len(labels) == len(set(labels)), f"{sym} 存在重复期间标签: {labels}"
        if sym not in {"NOK", "SKHY"}:
            assert len(periods) >= 2, f"{sym} 缺少多期 SEC 财报"
            assert dos.get("annualized_revenue_usd") and dos["annualized_revenue_usd"] > 0, f"{sym} 缺年化营收"
        else:
            assert periods == []
            assert dos.get("annualized_revenue_usd") is None
        analysis = build_stock_analysis(
            symbol=sym,
            today_et=date(2026, 12, 10),
            dossier=dos,
            metric_row={"shares": 1_000_000_000, "mcap": 100_000_000_000},
            live_price=100.0,
            daily_bars=[{"date": "2026-12-09", "open": 98, "high": 101, "low": 97, "close": 100}],
            pick=None,
            picks={"stocks": [], "watchlist": []},
        )
        assert analysis["has_dossier"] is True
        assert analysis["symbol"] == sym

    assert "EUR" in dossiers["NOK"]["last_filing"]["note_zh"]
    assert "IFRS" in dossiers["TSM"]["periods"][0]["quality_note_zh"]


def test_merge_dossier_curated_period_granularity_and_ibkr_revenue_tag():
    """回归：curated 按期无损合并保留招股书基准年与人工拆股批注；金融总净营收标签优先。"""
    # 1. SPCX：新草案仅含更晚单季 2026 Q4，合并后必须保留招股书 2025 全年基准行且按 period_end 降序
    spcx_existing = {
        "symbol": "SPCX",
        "archetype": "frontier_growth",
        "updated_at": "2026-12-10",
        "periods": [
            {"period": "2026 Q3", "period_end": "2026-09-30", "form": "10-Q", "revenue_usd": 14_575_000_000, "quality_note_zh": "SEC 10-Q"},
            {"period": "2025 全年", "period_end": "2025-12-31", "form": "424B4", "revenue_usd": 18_680_000_000, "quality_note_zh": "招股书披露三大分部收入"},
        ],
        "annualized_revenue_usd": 58_300_000_000,
        "annualized_revenue_basis_zh": "按 2026 Q3 线性折算",
    }
    spcx_gen = {
        "symbol": "SPCX",
        "archetype": "sec_edgar_draft",
        "updated_at": "2027-02-28",
        "periods": [
            {"period": "2026 Q4", "period_end": "2026-12-31", "form": "10-Q", "revenue_usd": 16_000_000_000, "quality_note_zh": "SEC 10-Q（自动）"},
        ],
        "annualized_revenue_usd": 64_000_000_000,
        "annualized_revenue_basis_zh": "按最新单季 10-Q 线性年化",
    }
    spcx_merged = merge_dossier(spcx_existing, spcx_gen, refresh_periods=True)
    spcx_ends = [p["period_end"] for p in spcx_merged["periods"]]
    assert spcx_ends == sorted(spcx_ends, reverse=True)
    assert any(p.get("form") == "424B4" and p.get("period") == "2025 全年" for p in spcx_merged["periods"])
    assert spcx_merged["periods"][0]["period_end"] == "2026-12-31"

    # 2. SNDK：同 period_end、同期数的自动刷新绝不覆盖手工拆股校准 quality_note_zh
    sndk_existing = {
        "symbol": "SNDK",
        "archetype": "cyclical_semi",
        "updated_at": "2026-12-10",
        "periods": [
            {
                "period": "FY2027 Q1",
                "period_end": "2026-10-02",
                "form": "10-Q",
                "revenue_usd": 11_031_000_000,
                "eps_diluted": 52.6,
                "quality_note_zh": "2026-10-30 披露；原文稀释 EPS（$52.60）为 11-20 1 拆 8 拆股前口径",
            }
        ],
        "annualized_revenue_usd": 20_248_000_000,
        "annualized_revenue_basis_zh": "按 FY2026 Form 10-K 全年经审计营收计",
    }
    sndk_gen = {
        "symbol": "SNDK",
        "archetype": "sec_edgar_draft",
        "updated_at": "2026-12-11",
        "periods": [
            {
                "period": "FY2027 Q1",
                "period_end": "2026-10-02",
                "form": "10-Q",
                "revenue_usd": 11_031_000_000,
                "eps_diluted": 52.6,
                "quality_note_zh": "SEC 10-Q（2026-07-04 至 2026-10-02，申报日 2026-10-30）",
            }
        ],
        "annualized_revenue_usd": 44_124_000_000,
        "annualized_revenue_basis_zh": "按最新单季 10-Q 营收线性年化",
    }
    sndk_merged = merge_dossier(sndk_existing, sndk_gen, refresh_periods=True)
    assert "1 拆 8" in sndk_merged["periods"][0]["quality_note_zh"]
    assert sndk_merged["annualized_revenue_usd"] == 20_248_000_000

    # 3. IBKR：同一期同时存在窄口径客户合同收入与 RevenuesNetOfInterestExpense 时，优先命中含净利息总净营收
    ibkr_facts = {
        "facts": {
            "us-gaap": {
                "RevenueFromContractWithCustomerExcludingAssessedTax": {
                    "units": {
                        "USD": [
                            {"start": "2025-01-01", "end": "2025-12-31", "val": 2_440_000_000, "form": "10-K", "fp": "FY", "fy": 2025, "filed": "2026-02-27"},
                        ]
                    }
                },
                "RevenuesNetOfInterestExpense": {
                    "units": {
                        "USD": [
                            {"start": "2025-01-01", "end": "2025-12-31", "val": 6_205_000_000, "form": "10-K", "fp": "FY", "fy": 2025, "filed": "2026-02-27"},
                            {"start": "2026-07-01", "end": "2026-09-30", "val": 1_914_000_000, "form": "10-Q", "fp": "Q3", "fy": 2026, "filed": "2026-11-05"},
                        ]
                    }
                },
            }
        }
    }
    ibkr_periods, ibkr_ann, _ = extract_periods_from_companyfacts(ibkr_facts)
    assert ibkr_ann == 6_205_000_000
    assert ibkr_periods[0]["revenue_usd"] == 1_914_000_000
    assert ibkr_periods[1]["revenue_usd"] == 6_205_000_000
    ibkr_existing = {
        "symbol": "IBKR",
        "archetype": "financial_compounder",
        "periods": [ibkr_periods[1]],
        "annualized_revenue_usd": 6_205_000_000,
        "annualized_revenue_basis_zh": "按 FY2025 Form 10-K 经审计总净营收 62.05 亿美元计",
    }
    ibkr_draft = {
        "symbol": "IBKR",
        "archetype": "sec_edgar_draft",
        "periods": ibkr_periods,
        "annualized_revenue_usd": ibkr_ann,
        "annualized_revenue_basis_zh": "按最新 10-K 全年经审计营收（截至 2025-12-31）",
    }
    ibkr_merged = merge_dossier(ibkr_existing, ibkr_draft, refresh_periods=True)
    assert ibkr_merged["annualized_revenue_usd"] == 6_205_000_000


def test_curated_20_high_weight_dossiers_qualitative_and_event_gates():
    """回归门禁：20 只高权重核心标的定性事实、前瞻事件日历、时间倒序及 MU urgent 窗口。"""
    import re

    ref_today = date(2026, 12, 10)
    dossiers = load_stock_dossiers(REAL_DOSSIERS)
    core_20 = {
        "SNDK", "IBKR", "NVDA", "SPCX", "ANT", "GOOGL", "TSLA", "CRWV",
        "MU", "NOK", "INTC", "TSM", "SKHY", "NBIS", "AMD", "BE", "DELL", "AVGO", "IONQ", "GEV",
    }
    iso_re = re.compile(r"^\d{4}-\d{2}-\d{2}$")

    # 1. 全部 47 只标的：非空 periods 必须按 period_end 严格从新到旧单调非增排列
    for sym, dos in dossiers.items():
        ends = [str(p.get("period_end") or "") for p in (dos.get("periods") or [])]
        assert ends == sorted(ends, reverse=True), f"{sym} periods 未按 period_end 降序排列: {ends}"

    # 2. 20 只核心高权重标的完整性门禁
    for sym in sorted(core_20):
        dos = dossiers[sym]
        assert dos.get("archetype") not in (None, "", "sec_edgar_draft"), f"{sym} 仍为 sec_edgar_draft"
        assert not str(dos.get("archetype_zh") or "").startswith("SEC EDGAR 档案"), f"{sym} archetype_zh 未升级"
        assert len(dos.get("bull_facts") or []) >= 3, f"{sym} bull_facts 不足 3 条"
        assert len(dos.get("bear_facts") or []) >= 3, f"{sym} bear_facts 不足 3 条"
        assert len(dos.get("watch_metrics") or []) >= 2, f"{sym} watch_metrics 不足 2 条"
        events = dos.get("events") or []
        assert any(str(ev.get("date") or "") >= "2026-12-10" for ev in events), f"{sym} 缺少前瞻事件日历"
        for ev in events:
            d_str = str(ev.get("date") or "")
            assert iso_re.match(d_str), f"{sym} 事件日期非 ISO 格式: {d_str}"
            if str(ev.get("kind") or "").endswith("_est"):
                assert "预计" in str(ev.get("title") or ""), f"{sym} 预估事件标题未标注预计: {ev}"

    # 3. SNDK 原始拆股前 EPS 锚定防重复除权
    sndk_q1 = dossiers["SNDK"]["periods"][0]
    assert sndk_q1["period"] == "FY2027 Q1"
    assert sndk_q1["revenue_usd"] == 11_031_000_000
    assert sndk_q1["eps_diluted"] == 52.6

    # 4. NOK 与 SKHY 缺美元 XBRL 原因须在 watch_metrics 中显式承载（防兜底卡片隐藏后信息丢失）
    nok_wm = json.dumps(dossiers["NOK"]["watch_metrics"], ensure_ascii=False)
    assert "EUR" in nok_wm or "欧元" in nok_wm
    skhy_wm = json.dumps(dossiers["SKHY"]["watch_metrics"], ensure_ascii=False)
    assert "424B4" in skhy_wm and "XBRL" in skhy_wm

    # 5. MU 近期财报排雷：2026-12-10 恰好触发 1 条 urgent（2026-12-17），2026-12-18 过期后归零
    mu_on = build_stock_analysis(
        symbol="MU",
        today_et=ref_today,
        dossier=dossiers["MU"],
        metric_row={"shares": 1_000_000_000, "mcap": 100_000_000_000},
        live_price=100.0,
        daily_bars=[{"date": "2026-12-09", "open": 98, "high": 101, "low": 97, "close": 100}],
        pick=None,
        picks={"stocks": [], "watchlist": []},
    )
    urgent_on = [e for e in mu_on["events"] if e.get("urgent")]
    assert len(urgent_on) == 1 and urgent_on[0]["date"] == "2026-12-17"

    mu_after = build_stock_analysis(
        symbol="MU",
        today_et=date(2026, 12, 18),
        dossier=dossiers["MU"],
        metric_row={"shares": 1_000_000_000, "mcap": 100_000_000_000},
        live_price=100.0,
        daily_bars=[{"date": "2026-12-17", "open": 98, "high": 101, "low": 97, "close": 100}],
        pick=None,
        picks={"stocks": [], "watchlist": []},
    )
    assert not any(e.get("urgent") for e in mu_after["events"])
