"""三套规则：1 区间（两头）、2 网格（再加中间几格）、3 防单边（再加减量与停手）。只看得到 Plan 和已走完的行情。

所有决定在 on_bar 里做；on_order_filled 只记账。订单 tag 写明角色，供 referee 归类。
"""
import math

from nautilus_trader.model.data import BarType
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.objects import Price, Quantity
from nautilus_trader.trading.strategy import Strategy

B, S = 1, -1


class Cell:
    def __init__(self, lo, hi, d):
        self.lo, self.hi, self.d = lo, hi, d
        self.pos = 0
        self.entry = None
        self.exits = []
        self.todo = 0


class TwoEnds(Strategy):
    def __init__(self, spec, instrument, bar_type: BarType, rounds, version):
        super().__init__()
        self.spec, self.ins, self.bt, self.rounds, self.ver = spec, instrument, bar_type, rounds, version
        self.k = -1
        self.active = False
        self.role = {}
        self.info = {}          # day -> 统计
        self.seg = 0

    def on_start(self):
        self.subscribe_bars(self.bt)

    # ---------- 小工具 ----------
    def px(self, p):
        return Price(round(p / self.spec.tick) * self.spec.tick, self.spec.prec)

    def _send(self, o, role):
        self.role[o.client_order_id] = role
        self.submit_order(o)
        return o

    def limit(self, side, q, p, role):
        return self._send(self.order_factory.limit(
            self.ins.id, OrderSide.BUY if side > 0 else OrderSide.SELL, Quantity.from_int(int(q)), self.px(p),
            tags=[role[0]]), role)

    def market(self, side, q, role):
        return self._send(self.order_factory.market(
            self.ins.id, OrderSide.BUY if side > 0 else OrderSide.SELL, Quantity.from_int(int(q)), tags=[role[0]]), role)

    def kill(self, o):
        if o is not None and not o.is_closed and not o.is_pending_cancel:
            self.cancel_order(o)

    @staticmethod
    def filled(o):
        return int(o.filled_qty.as_double())

    # ---------- 一轮的开始和结束 ----------
    def begin(self, price):
        r = self.rounds[self.k]
        p = r["plan"]
        self.p, self.r, self.start_px = p, r, price
        self.base, self.gq = p.edge, p.cell
        self.mid = (p.L + p.H) / 2
        self.ent_px = {B: [p.L + p.eL, p.L + p.eL / 2, p.L], S: [p.H - p.eH, p.H - p.eH / 2, p.H]}
        self.stop_px = {B: p.stop_low, S: p.stop_high}
        self.E = {B: [None] * 3, S: [None] * 3}
        self.frac = {B: 1.0, S: 1.0}
        self.off = {B: False, S: False}
        self.done = False
        self._reset_trade()
        self.grid, self.gpos = None, 0
        self.beyond, self.block_grid = 0, False
        self.st = self.info[p.day] = dict(entered=0, tp=0, stop=0, be=0, timed=0, boxes=0, cells=0.0, mae=[],
                                          trend1=0, trend2=0)
        self.active = True
        self.arm(B, price)
        self.arm(S, price)
        self.minute(r["start"], price, first=True)

    def _reset_trade(self):
        self.side = self.pos = self.entered = 0
        self.cost = 0.0
        self.T, self.tpf, self.stp = [None] * 3, [0] * 3, None
        self.hit_stop = self.be = self.dirty = False
        self.worst, self.ent_seg = 0.0, -1

    def finish(self):
        self.cancel_all_orders(self.ins.id)
        if self.pos:
            self.st["timed"] += 1
            self.market(-self.side, abs(self.pos), ("X",))
        if self.gpos:
            self.market(-1 if self.gpos > 0 else 1, abs(self.gpos), ("GF",))
        self.grid = None
        self.active = False

    # ---------- 两头 ----------
    def arm(self, side, price):
        if self.done or self.off[side]:
            return
        if (price <= self.stop_px[B]) if side == B else (price >= self.stop_px[S]):
            return
        q = int(self.base * self.frac[side])
        for i, x in enumerate(self.ent_px[side]):
            if self.E[side][i] is None and q > 0:
                self.E[side][i] = self.limit(side, q, x, ("E", side, i))

    def drop(self, side):
        for i in range(3):
            self.kill(self.E[side][i])
            self.E[side][i] = None

    def main(self, hi, lo, c):
        if not self.side:
            return
        s = self.side
        if self.pos == 0:
            for o in (*self.T, self.stp):
                self.kill(o)
            self.drop(s)
            self.off[s] = True
            if self.hit_stop:
                self.st["be" if self.be else "stop"] += 1
            else:
                self.st["tp"] += 1
                self.st["mae"].append(self.worst)
                self.done = True
            self._reset_trade()
            if not self.done:
                self.arm(-s, c)
            return
        same = self.ent_seg == self.seg
        up, dn = (c, c) if same else (hi, lo)
        self.worst = max(self.worst, self.cost - (c if same else lo) if s == B else (c if same else hi) - self.cost)
        if not self.be and (up >= self.mid if s == B else dn <= self.mid):
            self.be = True
            self.drop(s)
            self.dirty = True
        if not self.dirty:
            return
        self.dirty = False
        self.drop(-s)
        t = self.stop_px[s]
        if self.be:
            f = math.ceil if s == B else math.floor
            t = f(self.cost / self.spec.tick - (1e-6 if s == B else -1e-6)) * self.spec.tick
        n = abs(self.pos)
        if self.stp is None or self.stp.is_closed:
            self.stp = self._send(self.order_factory.stop_market(
                self.ins.id, OrderSide.SELL if s == B else OrderSide.BUY, Quantity.from_int(n), self.px(t),
                tags=["S"]), ("S",))
        else:
            self.modify_order(self.stp, Quantity.from_int(self.filled(self.stp) + n), trigger_price=self.px(t))
        for i in range(3):
            a = self.entered // 3 + (1 if i < self.entered % 3 else 0)
            o = self.T[i]
            if o is None:
                if a > self.tpf[i]:
                    self.T[i] = self.limit(-s, a - self.tpf[i], self.ent_px[-s][i], ("T", i))
            elif not o.is_closed and a != int(o.quantity.as_double()):
                self.modify_order(o, Quantity.from_int(max(a, self.filled(o))))

    # ---------- 网格 ----------
    def grid_open(self, box, c, t):
        p, (bot, top) = self.p, box
        lo_, hi_ = p.L + p.eL, p.H - p.eH
        m, g = (bot + top) / 2, (top - bot) / 4
        if g < self.spec.gmin or not lo_ <= m <= hi_ or not bot <= c <= top:
            return
        near = abs(m - self.mid) <= 0.1 * (p.H - p.L)
        cells = []
        for i in range(4):
            a, b = bot + i * g, bot + (i + 1) * g
            if a < lo_ or b > hi_:
                continue
            d = (B if i < 2 else S) if near else (B if m < self.mid else S)
            cells.append(Cell(a, b, d))
        if cells and self.gq > 0:
            self.grid = dict(cells=cells, bot=bot, top=top, g=g, dirs={x.d for x in cells})
            self.st["boxes"] += 1

    def grid_close(self):
        for x in self.grid["cells"]:
            self.kill(x.entry)
            for o in x.exits:
                self.kill(o)
        if self.gpos:
            self.market(-1 if self.gpos > 0 else 1, abs(self.gpos), ("GF",))
        self.grid = None

    def grid_step(self, hi, lo, c, t, allow):
        G = self.grid
        if G is None:
            return
        # 破箱：不管哪边，超出一格就收工。反向时平掉持仓，顺向时持仓早已在格线上了结。
        if lo < G["bot"] - G["g"] or hi > G["top"] + G["g"]:
            self.grid_close()
            return
        for x in G["cells"]:
            if x.todo:
                x.exits.append(self.limit(-x.d, x.todo, x.hi if x.d == B else x.lo, ("GX", x)))
                x.todo = 0
            if x.entry is not None and x.entry.is_closed and x.pos == 0:
                x.entry, x.exits = None, []
            if not allow:
                if x.entry is not None and not x.entry.is_closed:
                    self.kill(x.entry)
            elif x.entry is None and (c > x.lo if x.d == B else c < x.hi):
                x.entry = self.limit(x.d, self.gq, x.lo if x.d == B else x.hi, ("GE", x))

    # ---------- 每分钟 ----------
    def minute(self, t, c, first=False):
        sig = self.r["sig"].get(t)
        if sig is None:
            return
        box, s1, s2 = sig
        self.block_grid = False
        left = self.r["end"] - t
        if self.ver == 3:
            if not first:
                d = 1 if c > self.p.H else -1 if c < self.p.L else 0
                self.beyond = 0 if d == 0 else (self.beyond + d if self.beyond * d >= 0 else d)
            s3 = 1 if self.beyond >= 5 else -1 if self.beyond <= -5 else 0
            for d in (1, -1):
                n, side = (s1 == d) + (s2 == d) + (s3 == d), -d
                if n >= 2 and not self.off[side]:
                    self.st["trend2"] += 1
                    self.off[side] = True
                    if self.side != -side:
                        self.drop(side)
                f = 0.5 if n == 1 else 1.0
                if n:
                    self.block_grid = True
                    self.st["trend1"] += 1
                if f != self.frac[side]:
                    self.frac[side] = f
                    q = int(self.base * f)
                    for o in self.E[side]:
                        if o is not None and not o.is_closed and self.filled(o) == 0 and q > 0:
                            self.modify_order(o, Quantity.from_int(q))
            if left <= 1200:
                self.block_grid = True
            if left <= 300 and self.grid:
                self.grid_close()
            elif self.grid and self.block_grid and left > 1200:
                self.grid_close()
        if self.ver >= 2 and self.grid is None and not self.block_grid and self.gpos == 0 and box and left > 60:
            self.grid_open(box, c, t)

    # ---------- 事件 ----------
    def on_order_filled(self, ev):
        r = self.role[ev.client_order_id]
        q = int(ev.last_qty.as_double())
        x = ev.last_px.as_double()
        sg = 1 if ev.order_side == OrderSide.BUY else -1
        k = r[0]
        if k == "E":
            if self.side == 0:
                self.side = r[1]
                self.st["entered"] += 1
            assert self.side == r[1], "两头同时持仓"
            self.cost = (self.cost * self.entered + x * q) / (self.entered + q)
            self.entered += q
            self.pos += sg * q
            self.dirty, self.ent_seg = True, self.seg + 1
        elif k in ("T", "S", "X"):
            self.pos += sg * q
            self.dirty = True
            if k == "T":
                self.tpf[r[1]] += q
            elif k == "S":
                self.hit_stop = True
            assert self.pos * self.side >= 0, "平过头，仓位反号"
            if k != "S" and self.stp is not None and not self.stp.is_closed:
                # 止盈一成交就缩止损，不等下一步，免得止损多平
                if self.pos:
                    self.modify_order(self.stp, Quantity.from_int(self.filled(self.stp) + abs(self.pos)))
                else:
                    self.kill(self.stp)
        else:
            self.gpos += sg * q
            if k == "GE":
                r[1].pos += sg * q
                r[1].todo += q
            elif k == "GX":
                r[1].pos += sg * q
                self.st["cells"] += q / self.gq

    def on_order_rejected(self, ev):
        raise RuntimeError(f"拒单 {ev}")

    def on_order_denied(self, ev):
        raise RuntimeError(f"拒单 {ev}")

    def on_bar(self, bar):
        self.seg += 1
        t = bar.ts_event // 1_000_000_000
        whole = bar.ts_event % 1_000_000_000 == 0      # 第二段走完，才是一根完整的线
        c = bar.close.as_double()
        if not self.active:
            if self.k + 1 < len(self.rounds) and t == self.rounds[self.k + 1]["start"]:
                self.k += 1
                self.begin(c)
            return
        hi, lo = bar.high.as_double(), bar.low.as_double()
        self.main(hi, lo, c)
        if whole and t >= self.r["end"]:
            self.finish()
            return
        if whole and t % 60 == 0:
            self.minute(t, c)
        if self.ver >= 2:
            self.grid_step(hi, lo, c, t, not self.block_grid)
