#!/usr/bin/env python3
"""选股（2026-12-06 定稿「大盘高波」规则；原 #50 分散底仓 15 只已作废）：
  - 大市值硬下限：市值 >= 100 亿美元（$10B，缺失市值不放行；点名必进除外）
  - 高波弹性：20 日 ADR% >= 3.0%（Qullamaggie 口径），淘汰低波防守股
  - 流动性底线：流动性评分 >= 6 分（日均成交额 60% + 买卖点差 30% + 日均成交股数 10%）
  - AI 产业链 15 只（ai_universe.yaml）+ 大盘高波龙头 15 只（替代已作废的 #50 分散底仓）；另有「峰哥关注」栏。

  AI 产业链 15 只：从 ai_universe.yaml（约 40 只，9 个环节）里挑。点名必进的直接进，不参加排名；
      其余要流动性分 >=6，先给还没有股票的环节各取 1 只（该环节日均成交额最高），
      再按日均成交额补满 15 只，每个环节最多 2 只（点名的也算）。可以是在美上市的外国公司（ADR 等）。
  分散底仓 15 只：在「标普 500 ∪ 纳指 100」里，按 板块名额（科技2/金融3/医疗3/消费2/能源2/工业1）
      + 基本面 2 只（不同板块）挑，排序 流动性评分→日均成交额；已选进 AI 的排除，AI 清单里落选的可以进。
  峰哥关注：watchlist.yaml，照样算分，标出是否已在 30 只里。

流动性评分（峰哥已确认）：日均成交额 60% + 买卖点差 30% + 日均成交股数 10%，各项在「股票池 300 只」里排名，
十分位换算 1–10 分；<=5 分排除。不在 300 只里的 AI/关注股，用同一把尺子（和这 300 只比排名）打分，不挤掉原有股票。

买卖点差：优先用美股盘中真实报价（先在交易时段跑 --quotes 抓 3 次取中间值）；没有可用报价时，
全部改用日线高低价估算（Corwin-Schultz），并在输出里标明「点差为估算，待开盘实测重跑」。

用法（在本目录）：
  .venv/bin/python run_picks.py                 # 用 cache/ 里已下载的数据重算（可复现）；缺的股票只补下载缺的
  .venv/bin/python run_picks.py --refresh       # 重新下载成分股名单、行情、公司资料、财报、上市目录（数据会变）
  .venv/bin/python run_picks.py --quotes        # 美股交易时段：抓真实买卖报价存 cache/quotes.json（不生成名单）
  .venv/bin/python run_picks.py --out PATH      # 名单写到别处（默认个人目录 engine/data/user/，没有则 engine/config/）
数据源（全部免费，不用账号）：Wikipedia 成分股列表；Yahoo Finance（yfinance）日线/公司资料/年报/报价；
  nasdaqtrader.com 全美上市股票目录（核对交易所、是否 ADR）。公司名/总部/CEO（含中文）经网络核对后写在 verified_profiles.json。
不使用任何 IBKR 接口，不下单。
"""
from __future__ import annotations

import datetime as dt
import io
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import yaml

D = os.path.dirname(os.path.abspath(__file__))
C = os.path.join(D, 'cache')
OUT_DIR = os.path.join(D, 'output')
_ENGINE = os.path.normpath(os.path.join(D, '..', '..', 'engine'))
# 面板启动过就写它读的个人目录（ADR-0037），否则写仓库里的旧位置。
_USER = os.path.join(os.environ.get('IBKR_ENGINE_DATA_DIR') or os.path.join(_ENGINE, 'data'), 'user')
DEFAULT_OUT = os.path.join(_USER if os.path.isdir(_USER) else os.path.join(_ENGINE, 'config'), 'stock_picks.json')
H = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64)'}
SP_URL = 'https://en.wikipedia.org/wiki/List_of_S%26P_500_companies'
NDX_URL = 'https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies'
SYMDIR = {'nasdaqlisted.txt': 'https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt',
          'otherlisted.txt': 'https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt'}
NY = ZoneInfo('America/New_York')
HKT = dt.timezone(dt.timedelta(hours=8))

# ---------------- 参数 ----------------
N_DAYS = 63; POOL_N = 300
MIN_DAYS = 20                                    # 新股至少 20 个交易日才参与；不足 63 日按实有天数算
W = dict(adv=0.6, spread=0.3, vol=0.1)          # 峰哥已确认
def _load_engine_screening_cfg():
    sec = {}
    # 程序默认，再叠加个人设置
    for path in (os.path.join(_ENGINE, 'defaults', 'engine.yaml'), os.path.join(_USER, 'engine.yaml')):
        try:
            raw = yaml.safe_load(open(path, encoding='utf-8')) if os.path.exists(path) else {}
        except Exception:
            raw = {}
        if isinstance(raw, dict) and isinstance(raw.get('screening'), dict):
            sec.update({k: v for k, v in raw['screening'].items() if v is not None})
    return sec

_ENG_SCR = _load_engine_screening_cfg()
MIN_SCORE = int(_ENG_SCR.get('min_liquidity_score', 6))                  # 峰哥已确认: <=5 排除（点名必进不受此限）
MIN_MCAP_USD = float(_ENG_SCR.get('min_mcap_yi_usd', 100.0)) * 1e8       # 2026-12-06 拍板：美股大盘硬下限 100 亿美元（$10B）
MIN_ADR20_PCT = float(_ENG_SCR.get('min_adr20_pct', 3.0))                # 2026-12-06 拍板：20 日 ADR% 高波门槛
LEGACY_DIVERSIFIED_ENABLED = False               # 2026-12-06 拍板：正式作废 #50 分散底仓 15 只
DIV_QUOTA = {'科技': 2, '金融': 3, '医疗': 3, '消费': 2, '能源': 2, '工业': 1}   # 历史对照保留（已停用）
FUND_N = 2                                       # 基本面名额，各来自不同 GICS 板块
SUB_CAP = 2                                      # 同一细分行业在一个板块名额内最多 2 只
TOTAL = 30
DUP_CLASS = {'GOOG': 'GOOGL', 'FOX': 'FOXA', 'NWS': 'NWSA'}   # 同一公司多类股只保留一类
ADR_EXTRA = {'TSM'}                              # 目录名称里没写 Depositary、但实为 ADR 的（台积电 ADS，1 ADS=5 股）
QUOTE_MAX_AGE_DAYS = 7                           # 盘中报价距离行情截止日最多几天
QUOTE_MIN_COVERAGE = 0.9                         # 报价覆盖不到九成就全部用估算，不混用
QUOTE_MAX_SPREAD_PCT = 5.0                       # 报价点差 >5% 视为异常报价
AI_BUCKET = 'AI 产业链'
ORDER = [AI_BUCKET, '科技', '金融', '医疗', '消费', '能源', '工业', '基本面']
SPREAD_EST_LABEL = '估算（待开盘实测重跑）'


def _args(argv):
    """只认 --refresh / --quotes / --out PATH / --help；不认识的参数直接报错退出，免得误跑一次重新生成。"""
    argv = list(argv)
    if '-h' in argv or '--help' in argv:
        print(__doc__)
        raise SystemExit(0)
    a = dict(refresh=False, quotes=False, out=DEFAULT_OUT)
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == '--refresh':
            a['refresh'] = True
        elif arg == '--quotes':
            a['quotes'] = True
        elif arg == '--out' and i + 1 < len(argv):
            a['out'] = os.path.abspath(argv[i + 1])
            i += 1
        else:
            raise SystemExit(f'不认识的参数：{arg}（用 --help 看用法）')
        i += 1
    return a


def _yf():
    import yfinance as yf    # 延迟导入：测试不需要联网库
    return yf


# ---------------- 0. 配置文件 ----------------
def load_ai_universe(path=os.path.join(D, 'ai_universe.yaml')):
    cfg = yaml.safe_load(open(path, encoding='utf-8'))
    segs = [s['name'] for s in cfg['segments']]
    short = {s['name']: s.get('short') or s['name'] for s in cfg['segments']}
    rows = []
    seen = set()
    for s in cfg['stocks']:
        sym = str(s['symbol']).strip().upper()
        if sym in seen: raise ValueError(f'ai_universe.yaml 重复代码 {sym}')
        if s['segment'] not in segs: raise ValueError(f'ai_universe.yaml {sym} 的环节「{s["segment"]}」不在 segments 里')
        seen.add(sym)
        rows.append(dict(symbol=sym, segment=s['segment'], must=bool(s.get('must')), ai_note=s.get('note') or ''))
    return dict(total=int(cfg.get('ai_total', 15)), cap=int(cfg.get('segment_cap', 2)), segments=segs, short=short,
                stocks=pd.DataFrame(rows))


def load_watchlist(path=os.path.join(D, 'watchlist.yaml')):
    cfg = yaml.safe_load(open(path, encoding='utf-8')) or {}
    return [dict(symbol=str(x['symbol']).strip().upper(), note=x.get('note') or '') for x in (cfg.get('watchlist') or [])]


def yf_sym(s):
    return s.replace('.', '-')


# ---------------- 1. 候选全集 ----------------
def universe(refresh):
    f = os.path.join(C, 'universe.csv')
    if os.path.exists(f) and not refresh: return pd.read_csv(f)
    sp = pd.read_html(io.StringIO(requests.get(SP_URL, headers=H, timeout=30).text))[0]
    nd = [t for t in pd.read_html(io.StringIO(requests.get(NDX_URL, headers=H, timeout=30).text)) if 'Ticker' in t.columns][0]
    a = pd.DataFrame({'symbol': sp['Symbol'], 'wiki_name': sp['Security'], 'gics_sector': sp['GICS Sector'], 'gics_sub': sp['GICS Sub-Industry'], 'wiki_hq': sp['Headquarters Location'], 'in_sp500': True})
    b = pd.DataFrame({'symbol': nd['Ticker'], 'wiki_name': nd['Company'], 'icb_industry': nd.iloc[:, 2], 'icb_sub': nd.iloc[:, 3], 'in_ndx': True})
    u = a.merge(b, on='symbol', how='outer', suffixes=('', '_ndx'))
    u['wiki_name'] = u['wiki_name'].fillna(u['wiki_name_ndx']); u = u.drop(columns=['wiki_name_ndx'])
    u['in_sp500'] = u['in_sp500'].fillna(False).astype(bool); u['in_ndx'] = u['in_ndx'].fillna(False).astype(bool)
    u['yf_symbol'] = u['symbol'].map(yf_sym)
    u.to_csv(f, index=False); return u


def symbol_directory(refresh):
    """纳斯达克官网全美上市股票目录 -> {代码: (交易所中文, 证券名称)}。免费、每日更新。"""
    out = {}
    for name, url in SYMDIR.items():
        f = os.path.join(C, name)
        if refresh or not os.path.exists(f):
            r = requests.get(url, headers=H, timeout=30); r.raise_for_status()
            open(f, 'w', encoding='utf-8').write(r.text)
        for line in open(f, encoding='utf-8'):
            p = line.rstrip('\n').split('|')
            if len(p) < 7 or p[0] in ('Symbol', 'ACT Symbol') or line.startswith('File Creation'): continue
            if name == 'nasdaqlisted.txt':
                if p[3] == 'Y' or p[6] == 'Y': continue          # 测试代码 / ETF
                out[p[0]] = ('纳斯达克', p[1])
            else:
                if p[6] == 'Y' or p[4] == 'Y': continue
                ex = {'N': '纽交所', 'A': '纽交所美国', 'P': '纽交所高增长板', 'Z': 'Cboe'}.get(p[2], p[2])
                out[p[0].replace('.', '.')] = (ex, p[1])
    return out


def is_adr(symbol, sec_name):
    s = (sec_name or '')
    return symbol in ADR_EXTRA or 'Depositary' in s or ' ADS' in s or 'ADR' in s


def extend_universe(u, extra_syms, symdir):
    """把 AI 清单、关注名单里不在两个指数里的股票加进候选；查不到上市目录的报警并跳过，不悄悄放进来。"""
    have = set(u.symbol)
    add, missing = [], []
    for s in extra_syms:
        if s in have: continue
        if s not in symdir: missing.append(s); continue
        add.append(dict(symbol=s, wiki_name=symdir[s][1], in_sp500=False, in_ndx=False, yf_symbol=yf_sym(s)))
    if missing: print('WARNING 不在全美上市目录里（未纳入）：', missing)
    if add:
        u = pd.concat([u, pd.DataFrame(add)], ignore_index=True)
        u['in_sp500'] = u['in_sp500'].fillna(False).astype(bool); u['in_ndx'] = u['in_ndx'].fillna(False).astype(bool)
    u['in_index'] = u.in_sp500 | u.in_ndx
    return u, missing


# ---------------- 2. 行情 ----------------
def _download(syms):
    yf = _yf()
    syms = list(syms)
    df = yf.download(syms, period='6mo', interval='1d', auto_adjust=False, group_by='ticker', threads=True, progress=False)
    if not isinstance(df.columns, pd.MultiIndex):
        df.columns = pd.MultiIndex.from_product([syms, df.columns])
    for _ in range(3):
        bad = [s for s in syms if s not in df.columns.get_level_values(0) or df[s]['Close'].dropna().empty]
        if not bad: break
        time.sleep(3)
        r = yf.download(bad, period='6mo', interval='1d', auto_adjust=False, group_by='ticker', threads=False, progress=False)
        for s in bad:
            sub = r[s] if isinstance(r.columns, pd.MultiIndex) else r
            for col in sub.columns: df[(s, col)] = sub[col]
    return df


def history(syms, refresh):
    """有缓存就用缓存；缓存里缺的股票只补下载缺的那几只（不重下全部）。"""
    f = os.path.join(C, 'history.pkl')
    syms = list(dict.fromkeys(syms))
    if os.path.exists(f) and not refresh:
        df = pd.read_pickle(f)
        miss = [s for s in syms if s not in set(df.columns.get_level_values(0))]
        if miss:
            print('补下载行情：', miss)
            new = _download(miss)
            new = new.reindex(df.index.union(new.index))
            df = df.reindex(new.index)
            df = pd.concat([df, new[[c for c in new.columns if c[0] in miss]]], axis=1)
            df.to_pickle(f)
        return df
    df = _download(syms); df.to_pickle(f); return df


def corwin_schultz(h, l, c):
    """Corwin & Schultz (2012) 高低价点差估计（含隔夜跳空调整）；对相邻两日估计值取均值，负值置0；返回比例."""
    h, l, c = (np.asarray(x, float) for x in (h, l, c)); k = 3 - 2 * np.sqrt(2); out = []
    for t in range(1, len(h)):
        h0, l0, h1, l1, pc = h[t-1], l[t-1], h[t], l[t], c[t-1]
        if pc > h1: h1, l1 = h1 + (pc - h1), l1 + (pc - h1)
        elif pc < l1: h1, l1 = h1 - (l1 - pc), l1 - (l1 - pc)
        if min(l0, l1) <= 0: continue
        beta = np.log(h0 / l0) ** 2 + np.log(h1 / l1) ** 2
        gamma = np.log(max(h0, h1) / min(l0, l1)) ** 2
        alpha = (np.sqrt(2 * beta) - np.sqrt(beta)) / k - np.sqrt(gamma / k)
        out.append(max(2 * (np.exp(alpha) - 1) / (1 + np.exp(alpha)), 0.0))
    return float(np.mean(out)) if out else np.nan


def metrics(u, hist, n_days=N_DAYS, min_days=MIN_DAYS):
    """每只算近 n_days 日指标。不满 n_days 的新股按实有天数算（>=min_days），不足 min_days 的跳过。
    行情截止日和大多数股票不一致的（停牌/退市）也跳过并报警。不再因为一只新股让整个脚本停下。"""
    rows, skipped = [], []
    have = set(hist.columns.get_level_values(0))
    for _, r in u.iterrows():
        if r.yf_symbol not in have: skipped.append((r.symbol, '无行情')); continue
        d = hist[r.yf_symbol].dropna(subset=['Close', 'Volume', 'High', 'Low']); d = d[d['Volume'] > 0]
        if d.empty: skipped.append((r.symbol, '无行情')); continue
        last = d.tail(n_days); cs = d.tail(n_days + 1); adr_w = d.tail(20)
        adr20 = float(((adr_w['High'] / adr_w['Low'] - 1.0) * 100.0).mean()) if len(adr_w) >= 10 else float('nan')
        rows.append(dict(symbol=r.symbol, yf_symbol=r.yf_symbol, n_days=len(last), start=str(last.index.min().date()), end=str(last.index.max().date()),
                         adv_usd=float((last['Close'] * last['Volume']).mean()), avg_volume=float(last['Volume'].mean()),
                         last_close=float(last['Close'].iloc[-1]), cs_spread_pct=corwin_schultz(cs['High'], cs['Low'], cs['Close']) * 100,
                         adr20=adr20))
    m = pd.DataFrame(rows)
    as_of = m.end.mode().iloc[0]
    stale = m[m.end != as_of]
    for s in stale.symbol: skipped.append((s, f'行情截止日不是 {as_of}'))
    short = m[(m.end == as_of) & (m.n_days < min_days)]
    for s, n in zip(short.symbol, short.n_days): skipped.append((s, f'上市不足 {min_days} 个交易日（{n} 日）'))
    m = m[(m.end == as_of) & (m.n_days >= min_days)].reset_index(drop=True)
    if skipped: print('跳过：', skipped)
    return m, as_of, skipped


def fetch_info(syms, refresh):
    f = os.path.join(C, 'info.json'); info = json.load(open(f)) if os.path.exists(f) and not refresh else {}
    todo = [s for s in syms if not info.get(s)]
    for s in todo:
        for _ in range(3):
            try: info[s] = _yf().Ticker(s).info; break
            except Exception as e: print('info err', s, e); time.sleep(2)
    if todo: json.dump(info, open(f, 'w'))
    return info


# ---------------- 3. 买卖点差：盘中真实报价 ----------------
def quote_spread_pct(bid, ask, max_pct=QUOTE_MAX_SPREAD_PCT):
    """(卖一-买一)/中间价×100。买一/卖一缺失、<=0、倒挂、或点差离谱（>max_pct%）都返回 NaN。"""
    try:
        bid = float(bid); ask = float(ask)
    except (TypeError, ValueError):
        return float('nan')
    if not (bid > 0 and ask > 0) or ask < bid or math.isnan(bid) or math.isnan(ask):
        return float('nan')
    mid = (bid + ask) / 2
    pct = (ask - bid) / mid * 100
    return pct if pct <= max_pct else float('nan')


def us_market_open(now=None):
    """美东周一到周五 9:30–16:00 视为开盘（节假日由 Yahoo 的 marketState 再确认）。"""
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(NY)
    if now.weekday() >= 5: return False
    t = now.time()
    return dt.time(9, 30) <= t < dt.time(16, 0)


def _yahoo_quote(sym):
    i = _yf().Ticker(sym).info
    return dict(bid=i.get('bid'), ask=i.get('ask'), market_state=i.get('marketState'))


def sample_quotes(yf_syms, samples=3, interval_s=600, getter=_yahoo_quote, sleep=time.sleep, now=None, workers=8):
    """抓 samples 次买一/卖一，每次间隔 interval_s 秒；每只取有效点差的中间值（中位数）。"""
    per = {s: [] for s in yf_syms}; states = []
    for k in range(samples):
        if k: sleep(interval_s)
        def one(s):
            try: return s, getter(s)
            except Exception as e: return s, dict(error=str(e))
        with ThreadPoolExecutor(workers) as ex:
            for s, q in ex.map(one, yf_syms):
                if q.get('market_state'): states.append(q['market_state'])
                pct = quote_spread_pct(q.get('bid'), q.get('ask'))
                if not math.isnan(pct): per[s].append(pct)
    taken = (now or dt.datetime.now(dt.timezone.utc))
    quotes = {s: dict(spread_pct=float(np.median(v)), n=len(v)) for s, v in per.items() if v}
    return dict(taken_at_utc=taken.astimezone(dt.timezone.utc).isoformat(), session_date=str(taken.astimezone(NY).date()),
                samples=samples, interval_s=interval_s, market_states=sorted(set(states)), requested=len(yf_syms), quotes=quotes)


def choose_spread(m, quotes_doc, data_as_of, max_age_days=QUOTE_MAX_AGE_DAYS, min_cov=QUOTE_MIN_COVERAGE):
    """决定这次用哪种点差。返回 (每只点差 Series, 点差来源文字, 说明)。
    报价够新、覆盖够九成 -> 全部用盘中报价（个别缺的用估算并注明）；否则全部用估算，不混用。"""
    est = m.cs_spread_pct
    if not quotes_doc:
        return est, pd.Series(SPREAD_EST_LABEL, index=m.index), '没有盘中报价文件（cache/quotes.json），全部用日线高低价估算。'
    age = abs((dt.date.fromisoformat(quotes_doc['session_date']) - dt.date.fromisoformat(data_as_of)).days)
    q = quotes_doc.get('quotes') or {}
    got = m.yf_symbol.map(lambda s: (q.get(s) or {}).get('spread_pct'))
    cov = float(got.notna().mean()) if len(m) else 0.0
    if age > max_age_days:
        return est, pd.Series(SPREAD_EST_LABEL, index=m.index), f"盘中报价是 {quotes_doc['session_date']} 抓的，离行情截止日 {data_as_of} 超过 {max_age_days} 天，全部用估算。"
    if cov < min_cov:
        return est, pd.Series(SPREAD_EST_LABEL, index=m.index), f'盘中报价只覆盖 {cov:.0%}（要求 ≥{min_cov:.0%}），全部用估算，不混用。'
    label = f"盘中报价（{quotes_doc['session_date']} 美东，{quotes_doc.get('samples', 3)} 次取中间值）"
    src = pd.Series(label, index=m.index).where(got.notna(), '估算（该股缺盘中报价）')
    return got.fillna(est), src, f"点差用 {quotes_doc['session_date']} 美东盘中真实买卖报价，覆盖 {cov:.0%}；缺报价的 {int(got.isna().sum())} 只用估算并逐只注明。"


def load_quotes():
    f = os.path.join(C, 'quotes.json')
    return json.load(open(f)) if os.path.exists(f) else None


# ---------------- 4. 流动性评分 ----------------
def rank_to_score(series, ascending):
    """池内排名(1=最好) -> 1..10 分（十分位）：score = 10 - floor((rank-1)*10/N)"""
    n = len(series); r = series.rank(ascending=ascending, method='min')
    return (10 - np.floor((r - 1) * 10 / n)).astype(int)


def score_against(ref, value, ascending):
    """不在股票池里的股票，用同一把尺子：和池内 N 只比，算出它「相当于第几名」，再换算 1–10 分。"""
    n = len(ref)
    if value is None or (isinstance(value, float) and math.isnan(value)): return 1, n + 1
    better = int((ref < value).sum()) if ascending else int((ref > value).sum())
    rank = better + 1
    return int(10 - math.floor((min(rank, n) - 1) * 10 / n)), rank


def score_pool(m, spread, spread_src, info, u, extra_syms):
    """股票池 = 两个指数里日均成交额前 300 只（打分基准）；AI/关注股不在池里的，按同一把尺子额外打分。"""
    m = m.copy(); m['spread_pct'] = spread.values; m['spread_source'] = spread_src.values
    idx_syms = set(u[u.in_index].symbol)
    ref = m[m.symbol.isin(idx_syms)].sort_values('adv_usd', ascending=False).head(POOL_N).copy().reset_index(drop=True)
    ref['in_pool'] = True
    ref['adv_rank'] = range(1, len(ref) + 1)
    ref['s_adv'] = rank_to_score(ref.adv_usd, False)
    ref['s_spread'] = rank_to_score(ref.spread_pct, True)
    ref['s_vol'] = rank_to_score(ref.avg_volume, False)
    ext = m[m.symbol.isin(set(extra_syms) - set(ref.symbol))].copy().reset_index(drop=True)
    if len(ext):
        ext['in_pool'] = False
        ext['s_adv'], ext['adv_rank'] = zip(*[score_against(ref.adv_usd, v, False) for v in ext.adv_usd])
        ext['s_spread'] = [score_against(ref.spread_pct, v, True)[0] for v in ext.spread_pct]
        ext['s_vol'] = [score_against(ref.avg_volume, v, False)[0] for v in ext.avg_volume]
    p = pd.concat([ref, ext], ignore_index=True)
    p['weighted'] = W['adv'] * p.s_adv + W['spread'] * p.s_spread + W['vol'] * p.s_vol
    p['liquidity_score'] = np.floor(p.weighted + 0.5 + 1e-9).astype(int)   # 四舍五入（.5 进位）
    q = lambda s, k: (info.get(s) or {}).get(k)
    for k, col in [('sector', 'yf_sector'), ('industry', 'yf_industry'), ('country', 'yf_country'), ('longName', 'yf_name')]:
        p[col] = [q(s, k) for s in p.yf_symbol]
    p = p.merge(u[['symbol', 'wiki_name', 'gics_sector', 'gics_sub', 'in_sp500', 'in_ndx', 'in_index']], on='symbol', how='left')
    p['is_foreign'] = p.yf_country.fillna('United States') != 'United States'
    p['eligible'] = p.liquidity_score >= MIN_SCORE
    return p


# ---------------- 5. 板块 & 选股 ----------------
YF2GICS = {'Technology': 'Information Technology', 'Communication Services': 'Communication Services', 'Consumer Cyclical': 'Consumer Discretionary',
           'Consumer Defensive': 'Consumer Staples', 'Healthcare': 'Health Care', 'Financial Services': 'Financials', 'Energy': 'Energy',
           'Industrials': 'Industrials', 'Basic Materials': 'Materials', 'Real Estate': 'Real Estate', 'Utilities': 'Utilities'}
BUCKET_OF = {'Information Technology': '科技', 'Communication Services': '科技', 'Financials': '金融', 'Health Care': '医疗',
             'Consumer Discretionary': '消费', 'Consumer Staples': '消费', 'Energy': '能源', 'Industrials': '工业'}
SECTOR_ZH = {'Information Technology': '科技', 'Communication Services': '通信服务', 'Financials': '金融', 'Health Care': '医疗',
             'Consumer Discretionary': '可选消费', 'Consumer Staples': '必需消费', 'Energy': '能源', 'Industrials': '工业',
             'Materials': '原材料', 'Real Estate': '房地产', 'Utilities': '公用事业'}
SUB_ZH = {'Technology Hardware, Storage & Peripherals': '科技硬件与设备', 'Systems Software': '系统软件', 'Interactive Media & Services': '互动媒体与服务（搜索/广告）',
          'Semiconductors': '半导体', 'Movies & Entertainment': '流媒体与娱乐', 'Integrated Telecommunication Services': '综合电信服务',
          'Diversified Banks': '综合性银行', 'Transaction & Payment Processing Services': '支付网络与处理', 'Multi-Sector Holdings': '多元化控股（保险为主）',
          'Investment Banking & Brokerage': '投资银行与经纪', 'Pharmaceuticals': '制药', 'Managed Health Care': '管理式医疗（健康保险）',
          'Biotechnology': '生物科技', 'Health Care Equipment': '医疗器械', 'Broadline Retail': '综合零售（电商/云）',
          'Consumer Staples Merchandise Retail': '必需品综合零售', 'Soft Drinks & Non-alcoholic Beverages': '软饮料', 'Personal Care Products': '个人及家庭护理用品',
          'Integrated Oil & Gas': '综合油气', 'Oil & Gas Exploration & Production': '油气勘探与生产', 'Oil & Gas Refining & Marketing': '炼油与销售',
          'Apparel Retail': '服装折扣零售',
          # #50 新增
          'Semiconductor Materials & Equipment': '半导体设备与材料', 'Semiconductor Equipment & Materials': '半导体设备与材料',
          'Automobile Manufacturers': '汽车制造', 'Auto Manufacturers': '汽车制造', 'Aerospace & Defense': '航空航天与国防',
          'Electrical Components & Equipment': '电气部件与设备', 'Electrical Equipment & Parts': '电气部件与设备',
          'Heavy Electrical Equipment': '重型电气设备', 'Specialty Industrial Machinery': '专用工业机械',
          'Communications Equipment': '通信设备', 'Communication Equipment': '通信设备', 'Electronic Components': '电子元件',
          'Technology Hardware, Storage & Peripherals ': '科技硬件与设备', 'Computer Hardware': '计算机硬件',
          'Internet Content & Information': '互联网内容与信息', 'Software - Infrastructure': '基础软件',
          'Application Software': '应用软件', 'Internet Services & Infrastructure': '互联网服务与基础设施',
          'Construction Machinery & Heavy Transportation Equipment': '工程机械与重型运输设备', 'Farm & Heavy Construction Machinery': '农用与重型工程机械',
          'Independent Power Producers & Energy Traders': '独立发电商与能源交易', 'Utilities - Independent Power Producers': '独立发电商',
          'Electric Utilities': '电力公用事业', 'Data Center REITs': '数据中心房地产信托', 'Capital Markets': '资本市场',
          'Electronic Manufacturing Services': '电子制造服务', 'Telecom Services': '电信服务', 'Entertainment': '流媒体与娱乐'}


def classify(p):
    p = p.copy()
    p['sector_gics'] = p.gics_sector.fillna(p.yf_sector.map(YF2GICS)); p['sub_ind'] = p.gics_sub.fillna(p.yf_industry)
    p['bucket_sector'] = p.sector_gics.map(BUCKET_OF)
    return p


def select_ai(p, ai):
    """AI 产业链 15 只。返回 (入选列表, 每只的入选方式 dict, 候选明细 DataFrame)。"""
    cand = ai['stocks'].merge(p, on='symbol', how='left')
    nodata = cand[cand.adv_usd.isna()].symbol.tolist()
    if nodata: print('WARNING AI 清单里没有行情/评分的（未参与）：', nodata)
    cand = cand[cand.adv_usd.notna()].copy()
    must = cand[cand.must]
    missing_must = sorted(set(ai['stocks'][ai['stocks'].must].symbol) - set(must.symbol))
    if missing_must: raise RuntimeError(f'点名必进的股票没有行情数据：{missing_must}')
    cnt = {}; picks = []; how = {}
    for _, r in must.iterrows():
        picks.append(r.symbol); cnt[r.segment] = cnt.get(r.segment, 0) + 1; how[r.symbol] = ('must', None)
    comp = cand[~cand.must & cand.eligible.fillna(False).astype(bool)].sort_values('adv_usd', ascending=False)
    # 先保证覆盖：还没有股票的环节各取 1 只
    for seg in ai['segments']:
        if cnt.get(seg, 0) > 0: continue
        c = comp[(comp.segment == seg) & ~comp.symbol.isin(picks)]
        if c.empty: print(f'WARNING AI 环节「{seg}」没有流动性达标的候选'); continue
        s = c.iloc[0].symbol; picks.append(s); cnt[seg] = cnt.get(seg, 0) + 1; how[s] = ('cover', 1)
    # 再按日均成交额补满，每环节最多 cap 只（含点名）
    for _, r in comp.iterrows():
        if len(picks) >= ai['total']: break
        if r.symbol in picks or cnt.get(r.segment, 0) >= ai['cap']: continue
        picks.append(r.symbol); cnt[r.segment] = cnt.get(r.segment, 0) + 1; how[r.symbol] = ('fill', cnt[r.segment])
    if len(picks) < ai['total']:
        print(f'WARNING AI 候选按规则只凑到 {len(picks)} 只（每环节上限 {ai["cap"]}），不足 {ai["total"]} 只')
    # 每只在环节内的成交额名次（给理由用）
    cand['seg_rank'] = cand.groupby('segment').adv_usd.rank(ascending=False, method='min').astype(int)
    cand['ai_rank'] = cand.adv_usd.rank(ascending=False, method='min').astype(int)
    cand['picked'] = cand.symbol.isin(picks)
    return picks, how, cand


def eps_rule(rec):
    """临时标准（沿用）：最近 4 个财年的年报稀释 EPS 全部 >0 且逐年严格增长（连续 3 次同比增长）."""
    e = rec.get('eps', {}); keys = sorted(e)[-4:]; v = [e[k] for k in keys]
    ok = len(v) == 4 and all(x > 0 for x in v) and all(b > a for a, b in zip(v, v[1:]))
    return ok, keys, v


def select_high_vol_leaders(p, info, exclude, target_n=15, min_mcap_usd=MIN_MCAP_USD, min_adr20=MIN_ADR20_PCT, sub_cap=SUB_CAP):
    """大盘高波龙头（2026-12-06 替代原 #50 分散底仓）：市值 >= 100 亿美元（缺值不放行）、20 日 ADR% >= 3%、流动性 >= 6 分。"""
    q = p[p.in_pool & p.eligible & ~p.symbol.isin(DUP_CLASS.keys()) & ~p.symbol.isin(exclude)].copy()
    if 'adr20' not in q.columns:
        q['adr20'] = float('nan')
    q['mcap_usd'] = q['yf_symbol'].map(lambda s: float((info.get(s) or {}).get('marketCap') or 0.0))
    q = q[(q['mcap_usd'] >= min_mcap_usd) & q['adr20'].notna() & (q['adr20'] >= min_adr20)]
    q = q.sort_values(['adr20', 'liquidity_score', 'adv_usd'], ascending=[False, False, False])
    picks = []; cnt = {}; warn = []
    for _, r in q.iterrows():
        sub = str(r.get('sub_ind') or '')
        if sub and cnt.get(sub, 0) >= sub_cap:
            continue
        if sub:
            cnt[sub] = cnt.get(sub, 0) + 1
        bucket = str(r.get('bucket_sector') or '大盘高波')
        picks.append(dict(r, bucket=bucket))
        if len(picks) == target_n:
            break
    if len(picks) < target_n:
        warn.append(f'大盘高波候选不足 {target_n} 只（仅 {len(picks)} 只）')
    return picks, [], warn


def select_diversified(p, fund, exclude, quota=DIV_QUOTA, fund_n=FUND_N, sub_cap=SUB_CAP):
    """分散底仓：只在股票池（两个指数前 300 只）里挑；已选进 AI 的排除；AI 清单落选的可以进。"""
    q = p[p.in_pool & p.eligible & ~p.symbol.isin(DUP_CLASS.keys()) & ~p.symbol.isin(exclude)] \
        .sort_values(['liquidity_score', 'adv_usd'], ascending=[False, False])
    picks = []; warn = []
    for b, n in quota.items():
        cnt = {}; got = []
        for _, r in q[q.bucket_sector == b].iterrows():
            if cnt.get(r.sub_ind, 0) >= sub_cap: continue
            cnt[r.sub_ind] = cnt.get(r.sub_ind, 0) + 1; got.append(dict(r, bucket=b))
            if len(got) == n: break
        if len(got) < n: warn.append(f'{b}板块 ≥{MIN_SCORE} 分的只有 {len(got)} 只，名额 {n}')
        picks += got
    chosen = {x['symbol'] for x in picks}; used = set(); fp = []; log = []
    for _, r in q[~q.symbol.isin(chosen)].iterrows():
        ok, keys, v = eps_rule(fund.get(r.yf_symbol, {}))
        log.append(dict(symbol=r.symbol, liquidity_score=r.liquidity_score, eps_rule_pass=ok, eps_years=keys, eps=v, sector=r.sector_gics))
        if not ok or r.sector_gics in used: continue
        used.add(r.sector_gics); fp.append(dict(r, bucket='基本面', eps_years=keys, eps_vals=v))
        if len(fp) == fund_n: break
    if len(fp) < fund_n: warn.append(f'基本面名额只找到 {len(fp)} 只')
    for w in warn: print('WARNING', w)
    return picks + fp, log, warn


def fetch_fund(syms, refresh):
    f = os.path.join(C, 'fund.json'); out = json.load(open(f)) if os.path.exists(f) and not refresh else {}
    todo = [s for s in syms if s not in out]
    for s in todo:
        rec = {}
        for _ in range(3):
            try:
                inc = _yf().Ticker(s).income_stmt
                for row, key in [('Diluted EPS', 'eps'), ('Total Revenue', 'rev'), ('Net Income', 'ni')]:
                    if row in inc.index:
                        ser = inc.loc[row].dropna().sort_index(); rec[key] = {str(k.date()): float(v) for k, v in ser.items()}
                break
            except Exception as e: print('fund err', s, e); time.sleep(2)
        out[s] = rec
    if todo: json.dump(out, open(f, 'w'), indent=0)
    return out


# ---------------- 6. 输出 ----------------
def fmt_usd(x): return f"${x/1e8:,.1f} 亿"


def profile_for(sym, prof, info, missing):
    pr = prof.get(sym)
    if pr is None:
        missing.append(sym); inf = info.get(yf_sym(sym), {}) or {}
        ceo = next((o['name'] for o in inf.get('companyOfficers', []) if 'CEO' in o.get('title', '')), None)
        pr = dict(name=inf.get('longName'), name_zh=None, headquarters=', '.join(x for x in [inf.get('city'), inf.get('state'), inf.get('country')] if x),
                  headquarters_zh=None, ceo=ceo, ceo_zh=None, ceo_note='未经网络核对（仅 Yahoo 资料）', verify_sources=[])
    return pr


def base_text(r):
    days = f"近{int(r.n_days)}日" + ('' if r.n_days >= N_DAYS else f"（上市不足 {N_DAYS} 日，按 {int(r.n_days)} 日计算）")
    pos = f"池内第 {int(r.adv_rank)} 名" if r.in_pool else f"不在两个指数前 {POOL_N} 只里，按同一把尺子相当于第 {int(r.adv_rank)} 名"
    return f"流动性 {int(r.liquidity_score)} 分（{days}日均成交额 {fmt_usd(r.adv_usd)}，{pos}；分项 成交额{int(r.s_adv)}/点差{int(r.s_spread)}/成交股数{int(r.s_vol)}）"


def stock_record(r, rank, bucket, reason, prof, info, symdir, ai_seg, must, missing):
    pr = profile_for(r.symbol, prof, info, missing)
    sub_zh = SUB_ZH.get(r.sub_ind, r.sub_ind); sec_zh = SECTOR_ZH.get(r.sector_gics, r.sector_gics)
    industry = f"{sec_zh} / {sub_zh}" + ('（通信服务，归入科技名额）' if (bucket == '科技' and r.sector_gics == 'Communication Services') else '')
    if pr.get('ceo_note'): reason += f"。注：{pr['ceo_note']}"
    ex, sec_name = symdir.get(r.symbol, ('', ''))
    src = list(pr.get('verify_sources') or []) + [f"https://finance.yahoo.com/quote/{r.yf_symbol}/history", f"https://finance.yahoo.com/quote/{r.yf_symbol}/profile"]
    if bucket == '基本面': src.append(f"https://finance.yahoo.com/quote/{r.yf_symbol}/financials")
    name = pr.get('name') or r.symbol
    return dict(rank=rank, symbol=r.symbol, name=name + (f"（{pr['name_zh']}）" if pr.get('name_zh') else ''), name_zh=pr.get('name_zh'),
                headquarters=pr.get('headquarters') or '', headquarters_zh=pr.get('headquarters_zh'), ceo=pr.get('ceo') or '', ceo_zh=pr.get('ceo_zh'),
                sector=sec_zh, industry=industry, bucket=bucket, ai_segment=ai_seg, must_include=bool(must),
                exchange=ex, is_adr=bool(is_adr(r.symbol, sec_name)), country=r.yf_country,
                liquidity_score=int(r.liquidity_score), adv_usd=round(float(r.adv_usd), 0), avg_volume=round(float(r.avg_volume), 0),
                spread_pct=round(float(r.spread_pct), 4), spread_source=r.spread_source, n_days=int(r.n_days), reason=reason, sources=src)


def ai_reason(seg, how, row):
    kind, k = how
    if kind == 'must': return f"AI 产业链·{seg}：峰哥点名必进（不参加排名）"
    if kind == 'cover': return f"AI 产业链·{seg}：先保证每个环节至少 1 只，本环节日均成交额第 {int(row.seg_rank)} 名"
    return f"AI 产业链·{seg}：按日均成交额补位（AI 候选里排第 {int(row.ai_rank)} 名，本环节第 {k} 只）"


def build(p, ai, fund, watch, prof, info, symdir, data_as_of, spread_note, skipped, u, *, use_legacy_diversified=LEGACY_DIVERSIFIED_ENABLED):
    picks_ai, how, cand = select_ai(p, ai)
    if use_legacy_diversified:
        div, log, warn = select_diversified(p, fund, exclude=set(picks_ai))
    else:
        div, log, warn = select_high_vol_leaders(p, info, exclude=set(picks_ai), target_n=max(0, TOTAL - len(picks_ai)))
    pi = p.set_index('symbol'); cand_i = cand.set_index('symbol')
    stocks = []; missing = []
    seg_order = {s: i for i, s in enumerate(ai['segments'])}
    ai_rows = sorted(picks_ai, key=lambda s: (seg_order[cand_i.loc[s, 'segment']], -float(pi.loc[s, 'adv_usd'])))
    for s in ai_rows:
        r = pi.loc[s].copy(); r['symbol'] = s; seg = cand_i.loc[s, 'segment']
        reason = ai_reason(seg, how[s], cand_i.loc[s]) + '；' + base_text(r) + f"。为什么算 AI 股：{cand_i.loc[s, 'ai_note']}"
        stocks.append(stock_record(r, len(stocks) + 1, AI_BUCKET, reason, prof, info, symdir, ai['short'][seg], how[s][0] == 'must', missing))
    order = {b: i for i, b in enumerate(ORDER)}
    div = sorted(div, key=lambda x: (order[x['bucket']], -x['liquidity_score'], -x['adv_usd']))
    ai_seg_of = dict(zip(ai['stocks'].symbol, ai['stocks'].segment))
    for x in div:
        r = pd.Series(x); sub_zh = SUB_ZH.get(r.sub_ind, r.sub_ind); sec_zh = SECTOR_ZH.get(r.sector_gics, r.sector_gics)
        if r.bucket == '基本面':
            ev = '→'.join(f"{v:.2f}" for v in r.eps_vals); yrs = f"{r.eps_years[0][:4]}–{r.eps_years[-1][:4]} 财年"
            reason = f"基本面名额：{yrs}稀释 EPS {ev} 逐年增长且均为正，是板块名额之外满足标准、流动性最高的{sec_zh}股；{base_text(r)}"
        else:
            reason = f"{r.bucket}板块按评分→成交额排序入选（{sub_zh}）；{base_text(r)}"
        if r.symbol in ai_seg_of:
            reason += f"。也在 AI 清单（{ai_seg_of[r.symbol]}）里，AI 15 只该环节已满，按分散规则入选"
        stocks.append(stock_record(r, len(stocks) + 1, r.bucket, reason, prof, info, symdir, None, False, missing))
    # 峰哥关注
    in_main = {s['symbol']: s for s in stocks}
    wl = []
    for w in watch:
        s = w['symbol']
        if s not in pi.index:
            wl.append(dict(symbol=s, name=s, watch_note=w['note'], in_main_list='没有行情数据（可能不在美国上市或上市不足 20 日）', reason='', sources=[])); continue
        r = pi.loc[s].copy(); r['symbol'] = s
        seg = ai_seg_of.get(s)
        if s in in_main:
            m = in_main[s]; status = f"已在主表：{('AI·' + m['ai_segment']) if m.get('ai_segment') else m['bucket']}"
        elif seg is not None and s in cand_i.index:
            c = cand_i.loc[s]
            if not bool(c.eligible): status = f"未入选：流动性 {int(r.liquidity_score)} 分，≤5 分不参与竞争"
            else:
                n_seg = sum(1 for x in picks_ai if cand_i.loc[x, 'segment'] == seg)
                if n_seg >= ai['cap']:
                    status = f"未入选：AI·{ai['short'][seg]} 环节已满 {n_seg} 只，本环节日均成交额排第 {int(c.seg_rank)}"
                else:
                    status = (f"未入选：AI {ai['total']} 只按日均成交额补满时没排上（AI 候选里排第 {int(c.ai_rank)}，"
                              f"AI·{ai['short'][seg]} 环节排第 {int(c.seg_rank)}，该环节已入选 {n_seg} 只）")
        else:
            status = '未入选：不在 AI 清单，也没进分散名额'
        reason = f"峰哥关注（不占 30 个名额）；{status}；{base_text(r)}"
        rec = stock_record(r, 0, '峰哥关注', reason, prof, info, symdir, ai['short'][seg] if seg else None, False, missing)
        rec.pop('rank'); rec['watch_note'] = w['note']; rec['in_main_list'] = status
        wl.append(rec)
    return stocks, wl, cand, log, warn, missing, picks_ai


def texts(u, p, data_as_of, spread_note, spread_is_est, ai, n_ai_cand, skipped, warn):
    start = p[p.in_pool].start.min()
    n_elig = int((p.in_pool & p.eligible).sum())
    ext = p[~p.in_pool]
    universe_txt = (f"AI 产业链：ai_universe.yaml 里 {n_ai_cand} 只（9 个环节，含在美上市的外国公司/ADR，不限指数），点名必进 MU、NVDA、SPCX、TSLA。"
                    f"分散底仓：S&P 500（{int(u.in_sp500.sum())} 只）∪ Nasdaq-100（{int(u.in_ndx.sum())} 只）成分股（Wikipedia，2026-10-04 抓取），"
                    f"按 {start} 至 {data_as_of} 日均成交额取前 {POOL_N} 只为股票池，其中流动性 ≥{MIN_SCORE} 分的 {n_elig} 只参与。"
                    f"不在股票池里的 AI/关注股 {len(ext)} 只（{', '.join(sorted(ext.symbol))}）按同一把尺子打分。交易所和是否 ADR 对照 nasdaqtrader.com 全美上市股票目录核对。")
    method = [
        f"30 只 = AI 产业链 {ai['total']} 只 + 分散底仓 {TOTAL - ai['total']} 只；另有「峰哥关注」栏，不占名额（峰哥 2026-10-04 20:52、20:58 HKT 确认）。",
        f"AI 产业链：点名的 MU、NVDA、SPCX、TSLA 直接进，不参加排名；其余要流动性 ≥{MIN_SCORE} 分，先给还没有股票的环节各取 1 只（该环节日均成交额最高），"
        f"再按日均成交额补满 {ai['total']} 只，每个环节最多 {ai['cap']} 只（点名的也算）。",
        f"分散底仓：股票池内按 GICS 板块分组（通信服务并入科技，可选+必需消费并为消费），名额 " + '/'.join(f"{k}{v}" for k, v in DIV_QUOTA.items())
        + f"，板块内按流动性评分→日均成交额挑，同一细分行业每板块最多 {SUB_CAP} 只；再取 {FUND_N} 只「最近 4 个财年稀释 EPS 均为正且逐年增长」的基本面股（不同板块）。已选进 AI 的不重复；AI 清单里落选的可以进。",
        f"流动性评分：日均成交额（越大越好）、买卖点差（越小越好）、日均成交股数（越大越好）各自在 {POOL_N} 只池内排名，按十分位换算 1–10 分，"
        f"再按 60%/30%/10% 加权，四舍五入（.5 进位）取整；≤5 分排除（点名必进不受限）。",
    ]
    prov = []
    if spread_is_est:
        prov.append("点差为估算，待开盘实测重跑：本次生成时是周末，拿不到可靠的盘中买卖报价，点差暂用日线高低价估算（波动大的股票点差分偏低）。下个美股交易日盘中跑 --quotes 后重跑，名单可能会变。")
    prov += [
        "临时取值，可再调：AI 清单 40 只为初版（ai_universe.yaml，加减只改文件）；分散名额 " + '/'.join(f"{k}{v}" for k, v in DIV_QUOTA.items()) + f" + 基本面 {FUND_N}。",
        "临时取值，沿用：『盈利增长稳定』= 最近 4 个财年年报稀释 EPS 均为正且逐年增长；1–10 分换算采用池内排名十分位法；同一公司多类股只保留一类。",
    ]
    notes = [
        f"行情数据截至 {data_as_of} 收盘。数据源 Yahoo Finance（yfinance），未使用任何 IBKR 接口。",
        spread_note,
        f"spread_pct 单位为百分数数值：0.45 表示 0.45%。估算口径为 Corwin & Schultz (2012) 高低价点差估计（含隔夜跳空调整），取近 {N_DAYS} 日两日估计值均值，负值记 0；其绝对值明显高于大盘股真实报价点差，只适合池内相对排名。",
        "CEO 与总部（含中文译名）经网络核对，来源见各股 sources；中文译名依据见 restart/screening/picks/译名依据.md。",
        "adv_usd = 近 63 日（收盘价×成交量）的算术平均，单位美元；avg_volume = 近 63 日成交量均值，单位股。上市不足 63 日的按实有天数计算并在理由里注明。",
    ]
    if skipped: notes.append('未参与计算：' + '；'.join(f"{s}（{why}）" for s, why in skipped))
    if warn: notes.append('提醒：' + '；'.join(warn))
    return universe_txt, method, prov, notes


def _bi(zh, en):
    """中文在前、英文放括号；英文里已带同一个中文括注的不重复。"""
    zh = zh or ''; en = en or ''
    if zh and f"（{zh}）" in en: en = en.replace(f"（{zh}）", '')
    return f"{zh}（{en}）" if zh and en else (zh or en)


def write_md(o, path):
    L = [f"# {o['title']}", '', f"- 生成时间：{o['generated_at']}", f"- 行情数据截至：{o['data_as_of']}", f"- 候选：{o['universe']}", '',
         '## 一、30 只入选股票', '', '| # | 代码 | 公司名称 | 板块 | 总部 | CEO | 行业 | 流动性评分 | 交易所 |', '|---|---|---|---|---|---|---|---|---|']
    for s in o['stocks']:
        b = f"AI·{s['ai_segment']}" if s.get('ai_segment') else s['bucket']
        L.append(f"| {s['rank']} | {s['symbol']} | {s['name']} | {b}{'（点名）' if s.get('must_include') else ''} | {_bi(s.get('headquarters_zh'), s['headquarters'])} | {_bi(s.get('ceo_zh'), s['ceo'])} | {s['industry']} | {s['liquidity_score']} | {s['exchange']}{'·ADR' if s['is_adr'] else ''} |")
    L += ['', '## 二、峰哥关注（不占名额）', '', '| 代码 | 公司名称 | 状态 | 流动性评分 | 备注 |', '|---|---|---|---|---|']
    for s in o['watchlist']:
        L.append(f"| {s['symbol']} | {s.get('name')} | {s.get('in_main_list')} | {s.get('liquidity_score', '—')} | {s.get('watch_note')} |")
    L += ['', '## 三、算分数据与入选理由', '', '| # | 代码 | 日均成交额（美元） | 日均成交股数 | 点差（%） | 点差来源 | 入选理由 |', '|---|---|---|---|---|---|---|']
    for s in o['stocks']:
        L.append(f"| {s['rank']} | {s['symbol']} | {s['adv_usd']/1e8:,.1f} 亿 | {s['avg_volume']/1e4:,.0f} 万 | {s['spread_pct']:.3f} | {s['spread_source']} | {s['reason']} |")
    L += ['', '## 四、方法', ''] + [f"- {x}" for x in o['method_summary']]
    L += ['', '## 五、临时取值', ''] + [f"- {x}" for x in o['provisional']]
    L += ['', '## 六、说明', ''] + [f"- {x}" for x in o['notes']]
    L += ['', '## 七、数据来源', '', '| 代码 | 来源链接 |', '|---|---|']
    for s in o['stocks'] + [w for w in o['watchlist'] if w.get('sources')]:
        L.append(f"| {s['symbol']} | " + '<br>'.join(s['sources']) + ' |')
    open(path, 'w', encoding='utf-8').write('\n'.join(L) + '\n')


def run_quotes(a):
    """交易时段抓盘中报价。周末/盘前盘后直接退出，不写假数据。"""
    if not us_market_open():
        print('现在不是美股交易时段（美东周一至周五 9:30–16:00），不抓报价。'); return 2
    ai = load_ai_universe(); watch = load_watchlist()
    symdir = symbol_directory(a['refresh'])
    u, _ = extend_universe(universe(a['refresh']), list(ai['stocks'].symbol) + [w['symbol'] for w in watch], symdir)
    m, as_of, _ = metrics(u, history(u.yf_symbol, a['refresh']))
    idx = set(u[u.in_index].symbol)
    pool = m[m.symbol.isin(idx)].sort_values('adv_usd', ascending=False).head(POOL_N).yf_symbol.tolist()
    extra = m[m.symbol.isin(set(ai['stocks'].symbol) | {w['symbol'] for w in watch})].yf_symbol.tolist()
    syms = list(dict.fromkeys(pool + extra))
    doc = sample_quotes(syms)
    if doc['market_states'] and 'REGULAR' not in doc['market_states']:
        print('Yahoo 显示不是常规交易时段：', doc['market_states'], '，不保存。'); return 2
    json.dump(doc, open(os.path.join(C, 'quotes.json'), 'w'), indent=0)
    print(f"已保存盘中报价 {len(doc['quotes'])}/{doc['requested']} 只，{doc['session_date']} 美东。")
    return 0


def main(argv=None):
    a = _args(argv if argv is not None else sys.argv[1:])
    os.makedirs(C, exist_ok=True); os.makedirs(OUT_DIR, exist_ok=True)
    if a['quotes']: return run_quotes(a)
    ai = load_ai_universe(); watch = load_watchlist()
    extra = list(dict.fromkeys(list(ai['stocks'].symbol) + [w['symbol'] for w in watch]))
    symdir = symbol_directory(a['refresh'])
    u, not_listed = extend_universe(universe(a['refresh']), extra, symdir)
    hist = history(u.yf_symbol, a['refresh'])
    m, data_as_of, skipped = metrics(u, hist)
    idx = set(u[u.in_index].symbol)
    pool_syms = m[m.symbol.isin(idx)].sort_values('adv_usd', ascending=False).head(POOL_N).symbol.tolist()
    info = fetch_info([yf_sym(s) for s in dict.fromkeys(pool_syms + [s for s in extra if s in set(m.symbol)])], a['refresh'])
    quotes_doc = load_quotes()
    spread, spread_src, spread_note = choose_spread(m, quotes_doc, data_as_of)
    spread_is_est = bool((spread_src == SPREAD_EST_LABEL).all())
    p = classify(score_pool(m, spread, spread_src, info, u, extra))
    fund = fetch_fund(p[p.in_pool & p.eligible].yf_symbol, a['refresh'])
    prof = json.load(open(os.path.join(D, 'verified_profiles.json'), encoding='utf-8'))
    stocks, wl, cand, log, warn, missing, _ = build(p, ai, fund, watch, prof, info, symdir, data_as_of, spread_note, skipped, u)
    assert len(stocks) == TOTAL, f'只选出 {len(stocks)} 只'
    assert len({s['symbol'] for s in stocks}) == TOTAL, '有重复'
    assert all(s['liquidity_score'] >= MIN_SCORE or s['must_include'] for s in stocks)
    no_zh = [s['symbol'] for s in stocks + wl if s.get('name') and (not s.get('headquarters_zh') or not s.get('ceo_zh'))]
    if missing: print('WARNING 未经核对的股票（verified_profiles.json 里没有）:', sorted(set(missing)))
    if no_zh: print('WARNING 缺中文总部/CEO:', no_zh)
    universe_txt, method, prov, notes = texts(u, p, data_as_of, spread_note, spread_is_est, ai, len(ai['stocks']), skipped + [(s, '不在全美上市目录') for s in not_listed], warn)
    out = dict(title='选股', generated_at=dt.datetime.now(HKT).replace(microsecond=0).isoformat(), data_as_of=data_as_of,
               spread_status=('点差为估算，待开盘实测重跑' if spread_is_est else '点差为盘中真实报价'),
               universe=universe_txt, method_summary=method, provisional=prov, notes=notes, stocks=stocks, watchlist=wl)
    # 手动加入的股票在引擎数据目录 picks_manual.json。这里只重写选股名单，不读、不写那份文件。
    json.dump(out, open(a['out'], 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    open(a['out'], 'a', encoding='utf-8').write('\n')
    cols = ['adv_rank', 'symbol', 'in_pool', 'wiki_name', 'yf_name', 'gics_sector', 'gics_sub', 'yf_sector', 'yf_industry', 'yf_country', 'is_foreign', 'in_sp500', 'in_ndx',
            'n_days', 'start', 'end', 'last_close', 'adv_usd', 'avg_volume', 'cs_spread_pct', 'spread_pct', 'spread_source', 's_adv', 's_spread', 's_vol', 'weighted', 'liquidity_score', 'eligible']
    pc = p[cols].copy(); sel = {s['symbol']: (f"AI·{s['ai_segment']}" if s.get('ai_segment') else s['bucket']) for s in stocks}
    pc['selected'] = pc.symbol.map(sel)
    pc = pc.merge(ai['stocks'][['symbol', 'segment', 'must']].rename(columns={'segment': 'ai_segment', 'must': 'ai_must'}), on='symbol', how='left')
    pc.to_csv(os.path.join(OUT_DIR, 'pool_scores.csv'), index=False, encoding='utf-8')
    pd.DataFrame(log).to_csv(os.path.join(OUT_DIR, 'fundamentals_screen_log.csv'), index=False)
    cand[['symbol', 'segment', 'must', 'adv_usd', 'liquidity_score', 'eligible', 'seg_rank', 'ai_rank', 'picked']].to_csv(os.path.join(OUT_DIR, 'ai_candidates.csv'), index=False, encoding='utf-8')
    write_md(out, os.path.join(OUT_DIR, '选股结果.md'))
    print('OK', data_as_of, len(stocks), '关注', len(wl), out['spread_status'], '->', a['out'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
