"""SEC EDGAR 半自动投研档案生成模块与 8 只实盘持仓/关注池投研档案回归测试。"""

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
