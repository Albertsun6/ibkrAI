"""把 rules.py 的规则接到 NautilusTrader 的回测引擎上。规则本身不在这里。"""
from nautilus_trader.model.data import BarType
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.objects import Price, Quantity
from nautilus_trader.trading.strategy import Strategy

from autotrade.rules import Rules

SIDE = {1: OrderSide.BUY, -1: OrderSide.SELL}
Q = Quantity.from_int


class TwoEnds(Rules, Strategy):
    def __init__(self, spec, instrument, bar_type: BarType, rounds, version):
        Strategy.__init__(self)
        self.setup(spec, rounds, version)
        self.ins, self.bt = instrument, bar_type

    def on_start(self):
        self.subscribe_bars(self.bt)

    def _price(self, p):
        return Price(self.px(p), self.spec.prec)

    def do_submit(self, o, role):
        self.remember(o, role)
        self.submit_order(o)
        return o

    def do_limit(self, side, q, p, role):
        return self.do_submit(self.order_factory.limit(self.ins.id, SIDE[side], Q(q), self._price(p), tags=[role[0]]), role)

    def do_market(self, side, q, role):
        return self.do_submit(self.order_factory.market(self.ins.id, SIDE[side], Q(q), tags=[role[0]]), role)

    def do_stop(self, side, q, p, role):
        return self.do_submit(self.order_factory.stop_market(self.ins.id, SIDE[side], Q(q), self._price(p), tags=[role[0]]), role)

    def do_resize(self, o, q, trigger=None):
        if trigger is None:
            self.modify_order(o, Q(q))
        else:
            self.modify_order(o, Q(q), trigger_price=self._price(trigger))

    def do_cancel(self, o):
        self.cancel_order(o)

    def do_cancel_all(self):
        self.cancel_all_orders(self.ins.id)

    def on_order_filled(self, ev):
        self.fill(self.role[ev.client_order_id], 1 if ev.order_side == OrderSide.BUY else -1,
                  int(ev.last_qty.as_double()), ev.last_px.as_double())

    def on_order_rejected(self, ev):
        raise RuntimeError(f"拒单 {ev}")

    def on_order_denied(self, ev):
        raise RuntimeError(f"拒单 {ev}")

    def on_bar(self, bar):
        # 第二段走完，才是一根完整的线
        self.step(bar.ts_event // 1_000_000_000, bar.ts_event % 1_000_000_000 == 0,
                  bar.high.as_double(), bar.low.as_double(), bar.close.as_double())
