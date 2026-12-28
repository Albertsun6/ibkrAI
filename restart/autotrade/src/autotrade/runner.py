"""把一条计划的行情喂给 NautilusTrader。每根线按 path（先高或先低）拆成单向小步。

引擎一次迭代里，一笔限价单成交后会把市价暂时挪到该价位，同一步跨过的其他价位要等下一次才成交；
所以每步不超过 spec.hop，避免一步跨多个价位。"""
import math
from decimal import Decimal

from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.backtest.models import FillModel
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, RiskEngineConfig
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.data import Bar, BarType
from nautilus_trader.model.enums import AccountType, AssetClass, OmsType
from nautilus_trader.model.identifiers import InstrumentId, Symbol, Venue
from nautilus_trader.model.instruments import Equity, FuturesContract
from nautilus_trader.model.objects import Money, Price, Quantity

from autotrade.strategy import TwoEnds

NS = 1_000_000_000
START = 1_000_000_000.0


def instrument(spec):
    iid = InstrumentId(Symbol(spec.symbol), Venue("SIM"))
    if spec.mult == 1:
        return Equity(iid, Symbol(spec.symbol), USD, spec.prec, Price(spec.tick, spec.prec), Quantity.from_int(1), 0, 0)
    return FuturesContract(iid, Symbol(spec.symbol), AssetClass.INDEX, USD, spec.prec, Price(spec.tick, spec.prec),
                           Quantity.from_int(spec.mult), Quantity.from_int(1), spec.symbol, 0, 4_000_000_000 * NS, 0, 0)


def bars_of(spec, sess, bt, path):
    P = lambda x: Price(x, spec.prec)
    out = []
    ts, o, *_ , v = sess.bars[0]
    out.append(Bar(bt, P(o), P(o), P(o), P(o), Quantity.from_int(max(4, int(v))), sess.start * NS, sess.start * NS))
    for ts, o, h, l, c, v in sess.bars:
        t2 = (int(ts) + sess.step) * NS
        legs = [(o, h), (h, l), (l, c)] if path == "HL" else [(o, l), (l, h), (h, c)]
        pts = [o]
        for a, b in legs:
            n = max(1, math.ceil(abs(b - a) / spec.hop - 1e-9)) if a != b else 0
            pts += [round((a + (b - a) * i / n) / spec.tick) * spec.tick for i in range(1, n + 1)]
        if len(pts) == 1:
            pts.append(o)
        k = len(pts) - 1
        q = Quantity.from_int(max(4, int(v / k)))
        for i in range(k):
            x, y, t = P(pts[i]), P(pts[i + 1]), t2 - (k - 1 - i) * 1_000_000
            out.append(Bar(bt, x, max(x, y), min(x, y), y, q, t, t))
    if out[-1].ts_event < sess.end * NS:      # 最后一根缺了，按最后的价格补到截止，好让它收工
        out.append(Bar(bt, P(c), P(c), P(c), P(c), Quantity.from_int(4), sess.end * NS, sess.end * NS))
    return out


class Market:
    """一段行情装一次，换计划反复跑。"""

    def __init__(self, spec, sess, path):
        self.spec, self.sess = spec, sess
        self.ins = instrument(spec)
        self.bt = BarType.from_str(f"{self.ins.id}-1-SECOND-LAST-EXTERNAL")
        self.eng = BacktestEngine(BacktestEngineConfig(
            logging=LoggingConfig(bypass_logging=True), risk_engine=RiskEngineConfig(bypass=True), run_analysis=False))
        self.eng.add_venue(Venue("SIM"), OmsType.NETTING, AccountType.MARGIN, [Money(START, USD)], base_currency=USD,
                           default_leverage=Decimal(100), bar_adaptive_high_low_ordering=True, reject_stop_orders=False,
                           fill_model=FillModel(prob_fill_on_limit=0.0))
        self.eng.add_instrument(self.ins)
        self.bars = bars_of(spec, sess, self.bt, path)

    def run(self, plan, sig, version):
        """返回 (策略统计, 成交流水, 引擎账户盈亏)。流水按成交先后：(秒, 角色, 方向, 数量, 价格)。"""
        self.eng.reset()
        self.eng.clear_data()
        self.eng.trader.clear_strategies()
        self.eng.add_data(self.bars)
        rnd = dict(plan=plan, start=self.sess.start, end=self.sess.end, sig=sig)
        st = TwoEnds(self.spec, self.ins, self.bt, [rnd], version)
        self.eng.add_strategy(st)
        self.eng.run()
        fills = []
        for o in self.eng.cache.orders():
            for ev in o.events:
                if type(ev).__name__ == "OrderFilled":
                    fills.append((ev.ts_event, len(fills), o.tags[0], 1 if o.is_buy else -1,
                                  int(ev.last_qty.as_double()), ev.last_px.as_double()))
        fills = [(t // NS, *f) for t, _, *f in sorted(fills)]
        assert not self.eng.cache.positions_open(), "收工后还有持仓"
        bal = self.eng.portfolio.account(Venue("SIM")).balance_total(USD).as_double() - START
        return st.info[plan.day], fills, bal
