"""选股脚本测试：不联网，全用假数据（issue #50）。

运行：在 restart/screening/picks 目录下  .venv/bin/python -m pytest -q tests
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import sys

import numpy as np
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
PICKS = os.path.dirname(HERE)
sys.path.insert(0, PICKS)
import run_picks as rp  # noqa: E402

REPO_PICKS_JSON = os.path.normpath(os.path.join(PICKS, '..', '..', 'engine', 'config', 'stock_picks.json'))


# ---------- 盘中报价 ----------
def test_quote_spread_pct_valid_and_invalid():
    assert rp.quote_spread_pct(99.99, 100.01) == pytest.approx(0.02, rel=1e-6)
    assert math.isnan(rp.quote_spread_pct(None, 100))
    assert math.isnan(rp.quote_spread_pct(0, 100))
    assert math.isnan(rp.quote_spread_pct(101, 100))           # 倒挂
    assert math.isnan(rp.quote_spread_pct(225.20, 234.37 * 1.5))  # 离谱（>5%）
    assert math.isnan(rp.quote_spread_pct('x', 1))


def test_us_market_open_by_new_york_clock():
    ny = rp.NY
    assert rp.us_market_open(dt.datetime(2026, 10, 5, 10, 0, tzinfo=ny))        # 周一上午
    assert not rp.us_market_open(dt.datetime(2026, 10, 5, 9, 29, tzinfo=ny))    # 盘前
    assert not rp.us_market_open(dt.datetime(2026, 10, 5, 16, 0, tzinfo=ny))    # 收盘
    assert not rp.us_market_open(dt.datetime(2026, 10, 4, 12, 0, tzinfo=ny))    # 周日
    # 香港时间周日晚上 = 美东周日上午，也不算开盘
    assert not rp.us_market_open(dt.datetime(2026, 10, 4, 21, 0, tzinfo=rp.HKT))


def test_sample_quotes_takes_median_and_drops_bad_samples():
    seq = {'AAA': [(10.00, 10.01), (10.00, 10.03), (10.00, 10.02)],
           'BBB': [(5, 4), (None, None), (5.00, 5.05)],
           'CCC': [(0, 0), (0, 0), (0, 0)]}
    calls = {k: 0 for k in seq}
    def getter(s):
        b, a = seq[s][calls[s]]; calls[s] += 1
        return dict(bid=b, ask=a, market_state='REGULAR')
    slept = []
    doc = rp.sample_quotes(list(seq), samples=3, interval_s=600, getter=getter, sleep=slept.append,
                           now=dt.datetime(2026, 10, 5, 15, 0, tzinfo=dt.timezone.utc), workers=1)
    assert slept == [600, 600]
    assert doc['session_date'] == '2026-10-05' and doc['market_states'] == ['REGULAR']
    assert doc['quotes']['AAA']['spread_pct'] == pytest.approx(rp.quote_spread_pct(10.00, 10.02))
    assert doc['quotes']['AAA']['n'] == 3
    assert doc['quotes']['BBB']['n'] == 1                       # 倒挂和缺失的样本丢掉
    assert 'CCC' not in doc['quotes']


def _m(n=10):
    return pd.DataFrame(dict(symbol=[f'S{i}' for i in range(n)], yf_symbol=[f'S{i}' for i in range(n)],
                             cs_spread_pct=np.linspace(0.3, 1.2, n)))


def test_choose_spread_falls_back_to_estimate_without_quotes():
    m = _m()
    s, src, note = rp.choose_spread(m, None, '2026-10-02')
    assert (s == m.cs_spread_pct).all() and (src == rp.SPREAD_EST_LABEL).all()
    assert '估算' in note


def test_choose_spread_uses_quotes_when_fresh_and_covered():
    m = _m()
    q = {f'S{i}': dict(spread_pct=0.01 * (i + 1), n=3) for i in range(9)}        # 9/10 = 90%
    doc = dict(session_date='2026-10-05', samples=3, quotes=q)
    s, src, note = rp.choose_spread(m, doc, '2026-10-02')
    assert s.iloc[0] == pytest.approx(0.01)
    assert src.iloc[0].startswith('盘中报价（2026-10-05')
    assert src.iloc[9] == '估算（该股缺盘中报价）' and s.iloc[9] == pytest.approx(m.cs_spread_pct.iloc[9])
    assert '90%' in note


def test_choose_spread_rejects_stale_or_thin_quotes():
    m = _m()
    q = {f'S{i}': dict(spread_pct=0.01, n=3) for i in range(10)}
    stale = dict(session_date='2026-09-01', quotes=q)
    s, src, note = rp.choose_spread(m, stale, '2026-10-02')
    assert (src == rp.SPREAD_EST_LABEL).all() and '超过' in note
    thin = dict(session_date='2026-10-05', quotes={k: v for k, v in list(q.items())[:5]})
    s, src, note = rp.choose_spread(m, thin, '2026-10-02')
    assert (src == rp.SPREAD_EST_LABEL).all() and '不混用' in note


# ---------- 新股不满 63 天 ----------
def _hist(syms_days, end='2026-10-02', total=120):
    idx = pd.bdate_range(end=end, periods=total)
    cols = {}
    for s, days in syms_days.items():
        for c in ['Open', 'High', 'Low', 'Close', 'Adj Close', 'Volume']:
            v = np.full(total, np.nan)
            base = np.linspace(100, 110, total)
            val = {'High': base * 1.01, 'Low': base * 0.99, 'Volume': np.full(total, 1e6)}.get(c, base)
            v[total - days:] = val[total - days:]
            cols[(s, c)] = v
    return pd.DataFrame(cols, index=idx)


def test_metrics_new_listing_does_not_crash_and_uses_actual_days():
    u = pd.DataFrame(dict(symbol=['OLD', 'NEW', 'BABY'], yf_symbol=['OLD', 'NEW', 'BABY']))
    m, as_of, skipped = rp.metrics(u, _hist({'OLD': 120, 'NEW': 30, 'BABY': 10}))
    assert as_of == '2026-10-02'
    got = dict(zip(m.symbol, m.n_days))
    assert got == {'OLD': 63, 'NEW': 30}
    assert ('BABY', '上市不足 20 个交易日（10 日）') in skipped


def test_metrics_skips_stale_symbol():
    u = pd.DataFrame(dict(symbol=['A', 'B', 'C'], yf_symbol=['A', 'B', 'C']))
    h = _hist({'A': 120, 'B': 120, 'C': 120})
    h.loc[h.index[-3]:, ('C', 'Close')] = np.nan
    m, as_of, skipped = rp.metrics(u, h)
    assert set(m.symbol) == {'A', 'B'} and skipped[0][0] == 'C'


# ---------- 打分 ----------
def test_score_against_matches_pool_ranking():
    ref = pd.Series(np.arange(300, 0, -1, dtype=float))        # 300..1，越大越好
    scores = rp.rank_to_score(ref, False)
    for i in (0, 29, 30, 150, 299):
        s, rank = rp.score_against(ref, ref.iloc[i] + 1e-9 * 0, False)
        assert rank == i + 1 and s == scores.iloc[i]
    assert rp.score_against(ref, 1e9, False) == (10, 1)
    assert rp.score_against(ref, -1, False)[0] == 1
    assert rp.score_against(pd.Series([0.1, 0.2, 0.3]), 0.15, True) == (7, 2)


# ---------- AI 15 只挑法 ----------
def _ai_cfg():
    segs = ['芯片', '存储', '光', '电', '太空']
    stocks = pd.DataFrame([
        dict(symbol='N1', segment='芯片', must=True, ai_note=''), dict(symbol='C2', segment='芯片', must=False, ai_note=''),
        dict(symbol='C3', segment='芯片', must=False, ai_note=''),
        dict(symbol='M1', segment='存储', must=True, ai_note=''), dict(symbol='M2', segment='存储', must=False, ai_note=''),
        dict(symbol='O1', segment='光', must=False, ai_note=''), dict(symbol='O2', segment='光', must=False, ai_note=''),
        dict(symbol='E1', segment='电', must=False, ai_note=''), dict(symbol='E2', segment='电', must=False, ai_note=''),
        dict(symbol='S1', segment='太空', must=True, ai_note=''), dict(symbol='S2', segment='太空', must=True, ai_note=''),
        dict(symbol='S3', segment='太空', must=False, ai_note=''),
    ])
    return dict(total=8, cap=2, segments=segs, short={s: s for s in segs}, stocks=stocks)


def _p(adv, score, low=()):
    rows = [dict(symbol=s, adv_usd=a, liquidity_score=(4 if s in low else score), eligible=(s not in low)) for s, a in adv.items()]
    return pd.DataFrame(rows)


def test_select_ai_must_cover_then_fill_with_cap():
    ai = _ai_cfg()
    adv = dict(N1=100, C2=99, C3=98, M1=10, M2=97, O1=5, O2=4, E1=3, E2=2, S1=1, S2=1, S3=96)
    picks, how, cand = rp.select_ai(_p(adv, 7, low=('S1',)), ai)
    # 点名 4 只都在，哪怕 S1 流动性不到 6 分
    assert {'N1', 'M1', 'S1', 'S2'} <= set(picks) and how['S1'][0] == 'must'
    # 先覆盖：光、电 各 1 只（成交额最高的）
    assert how['O1'] == ('cover', 1) and how['E1'] == ('cover', 1)
    # 再补：芯片、存储各补到 2 只；太空已被两只点名占满，S3 成交额再高也不进
    assert 'C2' in picks and 'M2' in picks and 'S3' not in picks and 'C3' not in picks
    assert len(picks) == 8


def test_select_ai_low_score_competitor_skipped():
    ai = _ai_cfg()
    adv = dict(N1=100, C2=99, C3=98, M1=10, M2=97, O1=50, O2=4, E1=3, E2=2, S1=1, S2=1, S3=96)
    picks, how, _ = rp.select_ai(_p(adv, 7, low=('O1',)), ai)
    assert 'O1' not in picks and how['O2'] == ('cover', 1)


def test_select_ai_missing_must_data_raises():
    ai = _ai_cfg()
    adv = dict(N1=100, C2=99, M2=97, O1=5, E1=3, S1=1, S2=1)
    with pytest.raises(RuntimeError, match='M1'):
        rp.select_ai(_p(adv, 7), ai)


# ---------- 分散 15 只 ----------
def test_select_diversified_excludes_ai_picks_but_allows_unpicked_ai_list():
    rows = []
    def add(sym, bucket, sub, score, adv, sector='X'):
        rows.append(dict(symbol=sym, yf_symbol=sym, in_pool=True, eligible=score >= 6, liquidity_score=score, adv_usd=adv,
                         bucket_sector=bucket, sub_ind=sub, sector_gics=sector))
    add('PICKED', '科技', 'a', 9, 100, 'IT'); add('GOOGL', '科技', 'b', 9, 90, 'CS'); add('AAPL', '科技', 'c', 9, 80, 'IT')
    add('GOOG', '科技', 'b', 9, 95, 'CS')
    add('F1', '金融', 'x', 9, 10, 'F'); add('F2', '金融', 'x', 9, 9, 'F'); add('F3', '金融', 'x', 9, 8, 'F'); add('F4', '金融', 'y', 8, 7, 'F')
    add('LOW', '工业', 'z', 5, 50, 'I'); add('I1', '工业', 'z', 7, 5, 'I')
    p = pd.DataFrame(rows)
    fund = {'F3': {'eps': {'2022': 1, '2023': 2, '2024': 3, '2025': 4}}}
    picks, log, warn = rp.select_diversified(p, fund, exclude={'PICKED'}, quota={'科技': 2, '金融': 3, '工业': 1}, fund_n=1)
    syms = [x['symbol'] for x in picks]
    assert syms[:2] == ['GOOGL', 'AAPL']                   # PICKED 排除、GOOG 多类股去重；AI 清单落选的 GOOGL 可以进
    assert syms[2:5] == ['F1', 'F2', 'F4']                  # 同一细分行业最多 2 只
    assert 'I1' in syms and 'LOW' not in syms               # ≤5 分不参与
    assert syms[-1] == 'F3' and picks[-1]['bucket'] == '基本面'


# ---------- 配置文件 ----------
def test_ai_universe_file_is_valid():
    ai = rp.load_ai_universe()
    st = ai['stocks']
    assert len(st) == 40 and len(ai['segments']) == 9
    assert set(st[st.must].symbol) == {'MU', 'NVDA', 'SPCX', 'TSLA'}
    assert ai['total'] == 15 and ai['cap'] == 2
    for s in ('NOK', 'TSM', 'AMD', 'AVGO', 'ASML', 'MSFT', 'GOOGL', 'META', 'AMZN', 'ORCL', 'ANET', 'VRT', 'CEG', 'VST', 'COHR'):
        assert s in set(st.symbol), s


def test_ai_universe_rejects_unknown_segment(tmp_path):
    f = tmp_path / 'ai.yaml'
    f.write_text('segments: [{name: 芯片}]\nstocks: [{symbol: X, segment: 存储}]\n', encoding='utf-8')
    with pytest.raises(ValueError, match='环节'):
        rp.load_ai_universe(str(f))


def test_watchlist_first_batch_is_nok():
    assert [w['symbol'] for w in rp.load_watchlist()] == ['NOK']


def test_profiles_keep_chinese_hq_and_ceo():
    prof = json.load(open(os.path.join(PICKS, 'verified_profiles.json'), encoding='utf-8'))
    assert prof['V']['ceo_zh'] == '麦凯恩'
    assert prof['COST']['ceo_zh'] == '罗恩·瓦克里斯'
    assert prof['TJX']['ceo_zh'] == '厄尼·赫尔曼'
    for sym, pr in prof.items():
        for k in ('name', 'headquarters', 'headquarters_zh', 'ceo', 'ceo_zh', 'verify_sources', 'verified_on'):
            assert pr.get(k), (sym, k)


def test_synthetic_build_selects_high_vol_leaders_and_maps_profiles():
    """合成行情下验证大盘高波 build() 配额、去重与中文资料映射，不依赖外部网络或静态只数。"""
    ai = rp.load_ai_universe()
    pool = [f'POOL{i}' for i in range(18)]
    symbols = [*ai['stocks'].symbol, *pool]
    rows = []
    for rank, sym in enumerate(symbols, 1):
        rows.append(
            dict(
                symbol=sym,
                yf_symbol=sym,
                in_pool=sym in pool,
                eligible=True,
                adv_rank=rank,
                adv_usd=1e9 / rank,
                adr20=5.0,
                n_days=63,
                liquidity_score=8,
                s_adv=8,
                s_spread=8,
                s_vol=8,
                avg_volume=1e7,
                spread_pct=0.1,
                spread_source='合成行情',
                yf_country='US',
                sector_gics='Information Technology',
                bucket_sector='科技',
                sub_ind=f'行业{rank}',
            )
        )
    profiles = {s: dict(headquarters_zh=f'测试总部{s}', ceo_zh=f'测试负责人{s}') for s in symbols}
    info = {s: dict(marketCap=20_000_000_000) for s in pool}
    market = pd.DataFrame(rows)
    stocks, watch, _, _, warnings, missing, _ = rp.build(
        market,
        ai,
        {},
        [dict(symbol='NOK', note='演练')],
        profiles,
        info,
        {},
        '2026-10-02',
        '合成行情',
        [],
        market,
    )
    assert not warnings and not missing
    assert len(stocks) == len({s['symbol'] for s in stocks}) == 30
    ai_picked = [s for s in stocks if s['bucket'] == rp.AI_BUCKET]
    assert len(ai_picked) == 15 and all(s['ai_segment'] for s in ai_picked)
    assert {s['symbol'] for s in ai_picked if s['must_include']} == {'MU', 'NVDA', 'SPCX', 'TSLA'}
    assert len([s for s in stocks if s['symbol'].startswith('POOL')]) == 15
    assert [w['symbol'] for w in watch] == ['NOK']
    for item in stocks + watch:
        assert item['headquarters_zh'] == profiles[item['symbol']]['headquarters_zh']
        assert item['ceo_zh'] == profiles[item['symbol']]['ceo_zh']


def test_generated_file_has_chinese_for_every_stock_and_watch_item():
    """仓库里的 stock_picks.json 遵循 ADR-0014 大盘高波 45+1 契约：已收录资料与 verified_profiles 一致。"""
    raw = json.load(open(REPO_PICKS_JSON, encoding='utf-8'))
    prof = json.load(open(os.path.join(PICKS, 'verified_profiles.json'), encoding='utf-8'))
    stocks = raw['stocks']
    assert len(stocks) > 40 and len({s['symbol'] for s in stocks}) == len(stocks)
    ai = [s for s in stocks if s['bucket'] == rp.AI_BUCKET]
    assert len(ai) >= 15 and {'MU', 'NVDA', 'SPCX', 'TSLA'} <= {s['symbol'] for s in ai}
    assert all(s['ai_segment'] for s in ai)
    for s in stocks + raw['watchlist']:
        assert s.get('name') and s.get('bucket')
        assert int(s['liquidity_score']) >= rp.MIN_SCORE
        assert float(s['adv_usd']) >= 50_000_000.0
        sp = float(s['spread_pct'])
        assert math.isfinite(sp) and 0 < sp <= 2.5
        pr = prof.get(s['symbol'])
        if pr is not None:
            assert s['headquarters_zh'] == pr['headquarters_zh'] and s['ceo_zh'] == pr['ceo_zh'], s['symbol']
    assert [w['symbol'] for w in raw['watchlist']] == ['NOK']


def test_quotes_mode_refuses_outside_market_hours(monkeypatch, tmp_path):
    monkeypatch.setattr(rp, 'us_market_open', lambda now=None: False)
    monkeypatch.setattr(rp, 'C', str(tmp_path))
    assert rp.run_quotes(dict(refresh=False, quotes=True, out='x')) == 2
    assert not (tmp_path / 'quotes.json').exists()


def test_args_help_and_unknown_do_not_run(capsys):
    with pytest.raises(SystemExit) as e:
        rp._args(['--help'])
    assert e.value.code == 0
    assert '用法' in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        rp._args(['--bogus'])
    assert '不认识的参数' in str(e.value.code)
    with pytest.raises(SystemExit):
        rp._args(['--out'])          # 缺路径
    a = rp._args(['--quotes', '--out', 'x.json'])
    assert a['quotes'] and not a['refresh'] and a['out'].endswith('x.json')
    assert rp._args([]) == dict(refresh=False, quotes=False, out=rp.DEFAULT_OUT)


def test_ai_segment_short_names_do_not_repeat_ai():
    import yaml
    with open(os.path.join(PICKS, 'ai_universe.yaml'), encoding='utf-8') as f:
        cfg = yaml.safe_load(f)
    shorts = [s['short'] for s in cfg['segments']]
    assert len(shorts) == 9 and len(set(shorts)) == 9
    for short in shorts:
        assert not short.upper().startswith('AI'), short   # 板块格是「AI·{short}」，不要出现「AI·AI…」
