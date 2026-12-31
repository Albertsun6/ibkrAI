"""录视频用的演示面板：数据全部虚构，假 broker 不连网也发不出单，钥匙串用内存字典代替。argv: data_dir port"""
import os, sys
for k in list(os.environ):
    if k.startswith(("IBKR_ENGINE_","IB_")) or k in {"GEMINI_API_KEY","GOOGLE_API_KEY"}: del os.environ[k]
os.environ.update(IBKR_ENGINE_NEWS_MONITOR_DISABLE="1",IBKR_ENGINE_KEYCHAIN_PREFIX="hetian-demo-fake",IBKR_ENGINE_LOAD_DOTENV="0")
from pathlib import Path
from datetime import datetime, timedelta, timezone, date
import ibkr_engine.secrets as s
V={}
class R:
    def __init__(s,c=0,o=""): s.returncode,s.stdout,s.stderr=c,o,""
class Fake:
    DEVNULL=-3; TimeoutExpired=TimeoutError
    @staticmethod
    def run(a,**kw):
        if a[1]=="-i":
            w=kw["input"].split(); V[w[w.index("-s")+1]]=bytes.fromhex(w[w.index("-X")+1]).decode(); return R()
        n=a[a.index("-s")+1]; return R(0,V[n]) if n in V else R(44)
s.subprocess=Fake; s._keychain_available=lambda:True
from ibkr_engine.config import load_config
from ibkr_engine.personal import prepare_personal_dir
from ibkr_engine.ib.fake import FakeBroker, fake_daily_bars
from ibkr_engine.models import *
from ibkr_engine.runtime import Engine
from ibkr_engine.web.app import create_app
import ibkr_engine.grid.paper as _switch
_switch.Paper.start=lambda s,cfg: None  # 演示绝不拉起下单程序，免得连上本机真的 Gateway
T0=datetime(2026,12,23,15,40,tzinfo=timezone.utc); W0=datetime.now(timezone.utc)
class DemoClock:
    def now_utc(s): return T0+(datetime.now(timezone.utc)-W0)
    def now_et(s):
        from zoneinfo import ZoneInfo; return s.now_utc().astimezone(ZoneInfo("America/New_York"))
    def today_et(s): return s.now_et().date()
d=Path(sys.argv[1]); prepare_personal_dir(d)
P=[("AAPL",265598,40,231.2,246.35,244.10),("MSFT",272093,20,452.0,468.7,471.2),("NVDA",4815747,60,128.4,139.85,137.2),("SPY",756733,30,601.5,624.8,622.9),("TLT",15547841,-50,91.3,89.6,90.1)]
pos=[];quotes=[]
for sym,cid,q,cost,px,prev in P:
    pos.append(Position(sym,cid,qty=q,avg_cost=cost,market_price=px,market_value=round(q*px,2),unrealized_pnl=round(q*(px-cost),2),daily_pnl=round(q*(px-prev),2),weight_pct=q*px/96000,unrealized_pnl_pct=(px-cost)/cost*(1 if q>0 else -1)))
    quotes.append(Quote(sym,cid,px,px-.02,px+.02,prev,T0,open=prev,high=px*1.008,low=px*.992,volume=21e6,bid_size=300,ask_size=500))
pos.append(Position("AAPL",101,qty=2,sec_type="OPT",avg_cost=520,expiry="2027-01-15",strike=250,right="CALL",multiplier=100,market_price=6.4,market_value=1280,unrealized_pnl=240,daily_pnl=66,local_symbol="AAPL  270115C00250000",weight_pct=.013,unrealized_pnl_pct=.23,delta=.44,gamma=.03,theta=-.11,vega=.21))
nav=96412.35; daily=sum(p.daily_pnl for p in pos); unr=sum(p.unrealized_pnl for p in pos)
b=FakeBroker(quotes=quotes,positions=pos,accounts=["DU0000000"],pnl=AccountPnL(round(daily,2),round(unr,2),182.4,nav,41200,18500,14200,.42,updated_at=T0.isoformat()))
import inspect
b.inject_open_order(ObservedOrder(4101,"AAPL","BUY",10,0,10,241.5,"Submitted",con_id=265598,order_type="LMT",tif="DAY",sec_type="STK",perm_id=9001))
b.inject_open_order(ObservedOrder(4102,"MSFT","SELL",5,0,5,480.0,"Submitted",con_id=272093,order_type="LMT",tif="GTC",sec_type="STK",perm_id=9002))
for sym,cid,q,cost,px,prev in P:
    bars=fake_daily_bars(prev*.8,days=250,end=date(2026,12,22),seed=len(sym)+cid%7); k=prev/bars[-1]["close"]
    for x in bars:
        for f in("open","high","low","close"): x[f]=round(x[f]*k,2)
    b.set_detail(sym,con_id=cid,bars=bars,bars_fresh=True,bars_fetched_at=T0.isoformat(),chart_view="day",chart_bars=bars,chart_fresh=True,chart_fetched_at=T0.isoformat(),quote={"last":px,"bid":px-.02,"ask":px+.02,"close":prev,"open":prev,"high":round(px*1.008,2),"low":round(px*.992,2),"volume":21000000},md_type=1,quote_at=T0.isoformat(),streaming=True,contract={"long_name":{"AAPL":"Apple Inc","MSFT":"Microsoft Corp","NVDA":"NVIDIA Corp","SPY":"SPDR S&P 500 ETF","TLT":"iShares 20+ Year Treasury ETF"}[sym],"min_tick":.01})
b.set_search_catalog([dict(symbol=a,con_id=c,sec_type="STK",currency="USD",primary_exchange="NASDAQ",long_name=a,name=a) for a,c,*_ in P])
cfg=load_config(data_dir=d,load_dotenv=False)
e=Engine.from_config(cfg,broker=b); e.clock=DemoClock()
trades=[("AAPL",265598,[("BOT",50,226.4),("SLD",30,238.9),("SLD",20,241.2)]),("NVDA",4815747,[("BOT",80,131.5),("SLD",80,136.8)]),("TLT",15547841,[("SLD",100,92.4),("BOT",60,91.1),("BOT",40,93.0)]),("MSFT",272093,[("BOT",15,475.0),("SLD",15,466.2)]),("SPY",756733,[("BOT",20,608.0),("SLD",20,619.4)])]
n=0
for i,(sym,cid,legs) in enumerate(trades):
    for j,(side,q,px) in enumerate(legs):
        n+=1; t=datetime(2026,12,[8,10,14,16,18][i]+j,15,5+7*j,tzinfo=timezone.utc)
        e.store.observe_execution(ObservedExecution(f"demo{n}",700+n,sym,side,q,px,t,con_id=cid,perm_id=700+n,commission=1.0,realized_pnl=0.0 if j==0 else None,currency="USD",sec_type="STK",trade_date=t.date().isoformat()))
import time as _t, datetime as _dtm
OFF=(T0-W0).total_seconds(); _real=_dtm.datetime; _rt=_t.time
class _M(type(_real)):
    def __instancecheck__(c,x): return isinstance(x,_real)
class DT(_real,metaclass=_M):
    @classmethod
    def now(c,tz=None): return _real.fromtimestamp(_rt()+OFF,tz)
    @classmethod
    def utcnow(c): return _real.fromtimestamp(_rt()+OFF,timezone.utc).replace(tzinfo=None)
_t.time=lambda:_rt()+OFF
import ibkr_engine.web.app
for n,m in list(sys.modules.items()):
    if n.startswith("ibkr_engine") and getattr(m,"datetime",None) is _real: m.datetime=DT
e.start()
import threading,time
app=create_app(e)
def loop():
    while True:
        try:
            e.tick(); h=getattr(app.state,"hub",None)
            if h: h.publish_if_changed(); h.publish_detail_if_changed()
        except Exception as x: print("tick",repr(x)[:200],flush=True)
        time.sleep(1)
import random
from dataclasses import replace
RND=random.Random(3); now_px={x[0]:x[4] for x in P}; prevs={x[0]:x[5] for x in P}
def wig():
    while True:
        n=DT.now(timezone.utc); qs=[]; ps=[]
        for q in b._quotes:
            px=round(max(q.close*1.002,min(q.close*1.02,now_px[q.symbol]*(1+RND.uniform(-.0002,.0002)))) if q.symbol!="TLT" else now_px["TLT"]+RND.choice([-.01,0,.01]),2); now_px[q.symbol]=px
            qs.append(replace(q,last=px,bid=round(px-.02,2),ask=round(px+.02,2),ts=n,last_ts=int(n.timestamp())))
            st=b._detail.get(q.symbol)
            if st: st["quote"]={**st["quote"],"last":px,"bid":round(px-.02,2),"ask":round(px+.02,2),"bid_size":300,"ask_size":500,"last_ts":int(n.timestamp())}; st["quote_at"]=n.isoformat()
        b._quotes=qs
        for p in b._positions:
            if p.sec_type=="STK":
                px=now_px[p.symbol]; p=replace(p,market_price=px,market_value=round(p.qty*px,2),unrealized_pnl=round(p.qty*(px-p.avg_cost),2),daily_pnl=round(p.qty*(px-prevs[p.symbol]),2),updated_at=n.isoformat())
            ps.append(p)
        b._positions=ps; time.sleep(1)
threading.Thread(target=wig,daemon=True).start()
threading.Thread(target=loop,daemon=True).start()
import uvicorn; uvicorn.run(app,host="127.0.0.1",port=int(sys.argv[2]),log_level="warning")
