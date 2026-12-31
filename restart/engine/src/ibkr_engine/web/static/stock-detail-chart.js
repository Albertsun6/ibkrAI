/* 个股详情与工作台共用 SVG K 线/分时图表引擎（从 stock-detail.js 拆离）。纯渲染，不发请求。 */
(function (root) {
  "use strict";

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function LT() {
    return root.ListTable || {};
  }

  function withCommas(text) {
    var neg = text.charAt(0) === "-";
    var body = neg ? text.slice(1) : text;
    var bits = body.split(".");
    bits[0] = bits[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
    return (neg ? "-" : "") + bits.join(".");
  }

  function num(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.num) {
      return window.DeskCore.num(value);
    }
    if (value === null || value === undefined || value === "") return null;
    var n = Number(value);
    return isFinite(n) ? n : null;
  }

  function money(value) {
    if (LT().formatMoney) return LT().formatMoney(value);
    var n = num(value);
    return n === null ? "—" : withCommas(n.toFixed(2));
  }

  function pct(fraction, digits) {
    if (LT().formatPct) return LT().formatPct(fraction, digits);
    var n = num(fraction);
    return n === null ? "—" : (n * 100).toFixed(digits == null ? 2 : digits) + "%";
  }

  function signedPct(fraction) {
    var n = num(fraction);
    if (n === null) return "—";
    var body = pct(Math.abs(n), 2);
    if (body === "—") return body;
    if (n > 0) return "+" + body;
    if (n < 0) return "-" + body;
    return body;
  }

  function pnlClass(value) {
    var n = num(value);
    if (n === null || n === 0) return "";
    return n > 0 ? "pnl-up" : "pnl-down";
  }

  /* 数量、成本金额、市值、未实现盈亏：只显示整数（截断，不四舍五入），
     虚线下划线，悬停看完整数（和 #46 列表规则一致）。 */
  function trunc(value, digits) {
    var n = num(value);
    if (n === null) return "—";
    var shown = withCommas(String(Math.trunc(n)));
    var full = digits === 0 ? String(n) : withCommas(n.toFixed(digits == null ? 2 : digits));
    if (LT().formatQtyFull && digits === 0) full = LT().formatQtyFull(n);
    if (shown === full) return esc(shown);
    return '<span class="qty-tip" title="' + esc(full) + '">' + esc(shown) + "</span>";
  }

  function bigCount(value) {
    var n = num(value);
    if (n === null) return "—";
    if (n >= 1e8) return (n / 1e8).toFixed(2) + " 亿";
    if (n >= 1e6) return Math.round(n / 1e4) + " 万";
    if (n >= 1e4) return (n / 1e4).toFixed(1) + " 万";
    return withCommas(String(Math.round(n)));
  }

  function priceToY(v, m) {
    var val = num(v);
    if (val === null || !m || !isFinite(m.lo) || !isFinite(m.hi) || m.hi <= m.lo) return NaN;
    var top = isFinite(m.topInset) ? m.topInset : 10;
    var bot = isFinite(m.botInset) ? m.botInset : 10;
    var spanY = Math.max(1, (m.ph || 100) - top - bot);
    var ratio;
    if (m.log && m.lo > 0 && val > 0) {
      var lHi = Math.log(m.hi);
      var lLo = Math.log(m.lo);
      ratio = (Math.log(val) - lLo) / Math.max(1e-9, lHi - lLo);
    } else {
      ratio = (val - m.lo) / (m.hi - m.lo);
    }
    return top + spanY * (1 - ratio);
  }

  function yToPrice(sy, m) {
    if (!m || !isFinite(sy) || !isFinite(m.lo) || !isFinite(m.hi) || m.hi <= m.lo) return NaN;
    var top = isFinite(m.topInset) ? m.topInset : 10;
    var bot = isFinite(m.botInset) ? m.botInset : 10;
    var spanY = Math.max(1, (m.ph || 100) - top - bot);
    var clamped = Math.max(top, Math.min((m.ph || 100) - bot, sy));
    var frac = (clamped - top) / spanY;
    if (m.log && m.lo > 0) {
      var lHi = Math.log(m.hi);
      var lLo = Math.log(m.lo);
      return Math.exp(lHi - frac * (lHi - lLo));
    }
    return m.hi - frac * (m.hi - m.lo);
  }

  function slotToX(slot, m) {
    var plotL = m && isFinite(m.plotL) ? m.plotL : 0;
    var plotW = m && isFinite(m.plotW) ? m.plotW : 100;
    var slots = m && m.slots > 0 ? m.slots : Math.max(1, (m && m.n) || 1);
    var step = plotW / slots;
    return plotL + step * slot + step / 2;
  }

  function xToSlot(sx, m) {
    var plotL = m && isFinite(m.plotL) ? m.plotL : 0;
    var plotW = m && isFinite(m.plotW) ? m.plotW : 100;
    var slots = m && m.slots > 0 ? m.slots : Math.max(1, (m && m.n) || 1);
    var step = plotW / slots;
    var clamped = Math.max(plotL, Math.min(plotL + plotW - 1e-4, sx));
    return Math.max(0, Math.min(slots - 1, Math.floor((clamped - plotL) / Math.max(1e-6, step))));
  }

  function clipSegment(x0, y0, x1, y1, minX, minY, maxX, maxY) {
    var dx = x1 - x0;
    var dy = y1 - y0;
    var t0 = 0;
    var t1 = 1;
    var checks = [
      [-dx, x0 - minX],
      [dx, maxX - x0],
      [-dy, y0 - minY],
      [dy, maxY - y0]
    ];
    for (var i = 0; i < 4; i++) {
      var p = checks[i][0];
      var q = checks[i][1];
      if (Math.abs(p) < 1e-9) {
        if (q < 0) return null;
      } else {
        var r = q / p;
        if (p < 0) {
          if (r > t1) return null;
          if (r > t0) t0 = r;
        } else {
          if (r < t0) return null;
          if (r < t1) t1 = r;
        }
      }
    }
    return [x0 + t0 * dx, y0 + t0 * dy, x0 + t1 * dx, y0 + t1 * dy];
  }

  function localOf(b) { return root.DeskCore && root.DeskCore.localTime ? root.DeskCore.localTime(b) : null; }
  /* 分时折线或 K 线 + 副图。纯 SVG，不引第三方库。涨绿跌红，跟面板盈亏同一套。 */
  function chartSvg(bars, chart, i0, box, ctx) {
    var _ctx = ctx || {};
    var baseStyle = (chart && chart.style) || "candle";
    var style = (box && box.chartStyle) || baseStyle;
    var overlay = box && box.overlay != null ? box.overlay : (_ctx.overlay || "ma");
    var sub = box && box.sub != null ? box.sub : (_ctx.sub || "vol");
    var rawW = box && box.w ? Math.round(box.w) : 0;
    var rawH = box && box.h ? Math.round(box.h) : 0;
    var compact = rawH > 0 && rawH < 140;
    var medium = !compact && rawH > 0 && rawH < 280;
    var noSub = !compact && sub === "none";
    var W = Math.max(compact ? 180 : medium ? 200 : 280, rawW || 1000);
    var H = compact ? Math.max(64, rawH) : medium ? Math.max(140, rawH) : Math.max(280, rawH || 520);
    var local = H >= 200 && bars.length ? localOf(bars[0]) : null, localH = local ? 17 : 0, axisH = (compact ? 16 : medium ? 20 : 22) + localH;  // 分钟图的时间下面再写一行本地时间
    var isLineView = baseStyle === "line" || style === "line" || style === "area";
    var GAP = (compact || noSub) ? 0 : (medium || isLineView) ? 8 : 18;
    var SH = (compact || noSub) ? 0 : medium ? Math.round(Math.max(30, Math.min(56, H * 0.22))) : (isLineView ? Math.round(Math.max(44, Math.min(72, H * 0.15))) : Math.round(Math.max(72, Math.min(150, H * 0.22))));
    var PH = H - GAP - SH - axisH;
    if (!compact && !medium && !noSub && PH < 120) {
      SH = Math.max(44, H - GAP - axisH - 120);
      PH = H - GAP - SH - axisH;
    }
    var n = bars.length;
    var isLineLike = style === "line" || style === "area";
    var priceKeys = isLineLike ? (baseStyle === "line" ? ["close", "avg"] : ["close"]) : ["high", "low", "close", "open"];
    if (baseStyle === "line" && !isLineLike) priceKeys.push("avg");
    if (baseStyle !== "line" && !isLineLike) {
      if (overlay === "ma") priceKeys.push("ma5", "ma10", "ma20", "ma60");
      else if (overlay === "ema") priceKeys.push("ema12", "ema26");
      else if (overlay === "boll") priceKeys.push("boll_mid", "boll_up", "boll_dn");
    }
    var hi = -Infinity;
    var lo = Infinity;
    bars.forEach(function (b) {
      priceKeys.forEach(function (k) {
        var x = num(b[k]);
        if (x === null) return;
        if (x > hi) hi = x;
        if (x < lo) lo = x;
      });
    });
    if (baseStyle === "line" && num(chart.prev_close) !== null) {
      var pc0 = num(chart.prev_close);
      if (pc0 > hi) hi = pc0;
      if (pc0 < lo) lo = pc0;
    }
    var dayBands = (chart && chart.view === "intraday" && box && box.showBands) ? chart.bands : null;
    if (dayBands) {
      [dayBands.low1, dayBands.high1].forEach(function (v) {
        var bv = num(v);
        if (bv === null) return;
        if (bv > hi) hi = bv;
        if (bv < lo) lo = bv;
      });
    }
    if (!isFinite(hi) || !isFinite(lo)) return "";
    var isIntradayLike = chart && (chart.view === "intraday" || chart.view === "d5");
    var useLog = !isIntradayLike && !!(box && box.logScale) && lo > 0 && hi > lo;
    var manualY = box && box.yRange && isFinite(Number(box.yRange.lo)) && isFinite(Number(box.yRange.hi)) && Number(box.yRange.hi) > Number(box.yRange.lo)
      ? { lo: Number(box.yRange.lo), hi: Number(box.yRange.hi) }
      : null;
    if (manualY && (!useLog || manualY.lo > 0)) {
      // 纵轴手动锁定时直接使用渲染最终上下限，跳过 6% 留白与 yScale 避免拖拽帧漂移
      lo = manualY.lo;
      hi = manualY.hi;
    } else {
      // Auto-Y 模式：距当前可见 K 线极值 ±3% 内的近端挂单温和纳入首屏视野，远端单交给边缘浮标
      if (!compact && box && Array.isArray(box.nearOrderPrices) && box.nearOrderPrices.length) {
        var barHi = hi;
        var barLo = lo;
        box.nearOrderPrices.forEach(function (op) {
          var v = num(op);
          if (v === null || v <= 0) return;
          if (v > barHi && (v - barHi) / Math.max(1, barHi) <= 0.03) hi = Math.max(hi, v);
          if (v < barLo && (barLo - v) / Math.max(1, barLo) <= 0.03) lo = Math.min(lo, v);
        });
      }
      var yScale = box && typeof box.yScale === "number" && isFinite(box.yScale) && box.yScale > 0 ? box.yScale : 1;
      if (useLog) {
        var lHi = Math.log(hi);
        var lLo = Math.log(lo);
        var lSpan = lHi - lLo || 0.04;
        lHi += lSpan * 0.06;
        lLo -= lSpan * 0.06;
        if (Math.abs(yScale - 1) > 0.001) {
          var lMid = (lHi + lLo) / 2;
          var lHalf = (lHi - lLo) / 2 / yScale;
          lHi = lMid + lHalf;
          lLo = lMid - lHalf;
        }
        hi = Math.exp(lHi);
        lo = Math.exp(lLo);
      } else {
        var span = hi - lo || Math.abs(hi) * 0.02 || 1;
        hi += span * 0.06;
        lo -= span * 0.06;
        if (Math.abs(yScale - 1) > 0.001) {
          var mid = (hi + lo) / 2;
          var half = (hi - lo) / 2 / yScale;
          hi = mid + half;
          lo = mid - half;
        }
      }
    }
    var barLastPx = null;
    var barLastIdx = -1;
    for (var li = n - 1; li >= 0; li--) {
      var lc = num(bars[li].close);
      if (lc !== null) {
        barLastPx = lc;
        barLastIdx = li;
        break;
      }
    }
    var boxLivePx = box && num(box.livePrice) !== null && num(box.livePrice) > 0 ? num(box.livePrice) : null;
    var metaLivePx = chart && num(chart.live_price) !== null && num(chart.live_price) > 0 ? num(chart.live_price) : null;
    var suppressLive = !!(
      (box && box.suppressLivePrice)
      || (chart && Object.prototype.hasOwnProperty.call(chart, "live_price") && chart.live_price == null && boxLivePx === null)
    );
    var lastPx = boxLivePx !== null ? boxLivePx : ((box && box.suppressLivePrice) ? null : (metaLivePx !== null ? metaLivePx : (suppressLive ? null : barLastPx)));
    var outTop = lastPx !== null && lastPx > hi;
    var outBot = lastPx !== null && lastPx < lo;
    var tailInView = !(box && box.tailInView === false);
    var dotIdx = (tailInView && !outTop && !outBot && barLastIdx >= 0 && lastPx !== null && barLastPx !== null && Math.abs(lastPx - barLastPx) <= 1e-4) ? barLastIdx : -1;
    var barLast = barLastIdx >= 0 ? bars[barLastIdx] : null;
    var liveLabel = String((box && box.liveLabel) || (chart && chart.live_price_label) || "").trim();
    var liveSession = String((box && box.liveSession) || (chart && chart.live_price_session) || "").trim();
    var base = num(chart.prev_close);
    var liveBase = (base !== null && base !== 0 && box && num(box.liveBase) !== null && num(box.liveBase) > 0) ? num(box.liveBase) : base;
    var showPct = base !== null && base !== 0 && lastPx !== null;
    function axisBox(text) {
      return Math.ceil(String(text).length * 7.4) + 18;
    }
    var rightPillTxt = (outTop ? "↑ " : (outBot ? "↓ " : "")) + money(lastPx !== null ? lastPx : hi);
    var pctBase = !compact && W >= 440 && box && num(box.pctBase) > 0 ? num(box.pctBase) : null;  // 左边那列：比昨收涨跌多少
    var padL = compact ? 6 : pctBase ? 70 : 10;
    var padR = Math.min(112, box && box.lockedPadR >= 48 ? Math.round(box.lockedPadR) : compact ? 58 : Math.max(72, axisBox(rightPillTxt)));
    if (W - padL - padR < 140) padR = Math.max(48, Math.min(padR, W - padL - 140));
    var plotL = padL;
    var plotW = Math.max(40, W - padL - padR);
    var plotR = plotL + plotW;
    var rightPad = (!compact && box && typeof box.rightPad === "number" && isFinite(box.rightPad) && box.rightPad > 0)
      ? Math.max(0, box.rightPad)
      : 0;
    var slots = Math.max(n, 1) + rightPad;
    var step = plotW / slots;
    var bodyW = Math.max(1, Math.min(9, step * 0.62));
    var hasSession = bars.some(function (b) { return b.session; });
    var topInset = compact ? (hasSession ? 16 : 6) : (hasSession ? 40 : (isLineLike ? 36 : 10));
    var botInset = compact ? 6 : 10;
    var yMetric = { ph: PH, topInset: topInset, botInset: botInset, lo: lo, hi: hi, log: useLog };
    function yPrice(v) {
      return priceToY(v, yMetric);
    }
    function xAt(i) {
      return plotL + step * i + step / 2;
    }
    var subTop = PH + GAP;
    var subKeys = sub === "macd" ? ["macd", "macd_signal", "macd_hist"] : sub === "kdj" ? ["k", "d", "j"] : sub === "rsi" ? ["rsi"] : ["volume", "vma5", "vma20"];
    var volMa5 = null;
    var volMa20 = null;
    if (sub === "vol") {
      var needVma = bars.some(function (b) { return num(b.vma5) !== null || num(b.vma20) !== null; });
      if (!needVma) {
        var calcVma = function (n) {
          var out = [];
          var sum = 0;
          var cnt = 0;
          for (var vi = 0; vi < bars.length; vi++) {
            var vv = num(bars[vi] && bars[vi].volume);
            if (vv !== null) { sum += vv; cnt += 1; }
            if (vi >= n) {
              var old = num(bars[vi - n] && bars[vi - n].volume);
              if (old !== null) { sum -= old; cnt -= 1; }
            }
            out.push(vi >= n - 1 && cnt === n ? sum / n : null);
          }
          return out;
        };
        volMa5 = calcVma(5);
        volMa20 = calcVma(20);
      }
    }
    var shi = -Infinity;
    var slo = Infinity;
    if (sub === "vol") slo = 0;
    if (sub === "macd") {
      shi = 0;
      slo = 0;
    }
    if (sub === "kdj" || sub === "rsi") {
      shi = 100;
      slo = 0;
    }
    bars.forEach(function (b) {
      subKeys.forEach(function (k) {
        var x = num(b[k]);
        if (x === null) return;
        if (x > shi) shi = x;
        if (x < slo) slo = x;
      });
    });
    if (!isFinite(shi) || !isFinite(slo) || shi === slo) {
      shi = (isFinite(shi) ? shi : 1) + 1;
      slo = isFinite(slo) ? slo : 0;
      if (shi === slo) shi = slo + 1;
    }
    var sSpan = shi - slo || 1;
    shi += sSpan * 0.08;
    slo -= sub === "vol" ? 0 : sSpan * 0.08;
    function ySub(v) {
      return subTop + 4 + (SH - 8) * (1 - (v - slo) / (shi - slo));
    }
    function pathOf(key, yFn) {
      var d = "";
      var pen = false;
      bars.forEach(function (b, i) {
        var v = num(b[key]);
        if (v === null) {
          pen = false;
          return;
        }
        d += (pen ? "L" : "M") + xAt(i).toFixed(1) + " " + yFn(v).toFixed(1) + " ";
        pen = true;
      });
      return d ? '<path class="' + keyClass(key) + '" d="' + d + '"/>' : "";
    }
    var OVERLAY = { ma: ["ma5", "ma10", "ma20", "ma60"], ema: ["ema12", "ema26"], boll: ["boll_up", "boll_mid", "boll_dn"] };
    function pushOverlay() { (OVERLAY[overlay] || []).forEach(function (k) { parts.push(pathOf(k, yPrice)); }); }
    function keyClass(key) {
      var map = {
        avg: "sd-avg",
        ma5: "sd-ma sd-ma5",
        ma10: "sd-ma sd-ma10",
        ma20: "sd-ma sd-ma20",
        ma60: "sd-ma sd-ma60",
        ema12: "sd-ma sd-ema12",
        ema26: "sd-ma sd-ema26",
        boll_mid: "sd-ma sd-boll-mid",
        boll_up: "sd-ma sd-boll",
        boll_dn: "sd-ma sd-boll",
        macd: "sd-ma sd-ema12",
        macd_signal: "sd-ma sd-ema26",
        k: "sd-ma sd-ma5",
        d: "sd-ma sd-ma10",
        j: "sd-ma sd-ma60",
        rsi: "sd-ma sd-ema12",
        vma5: "sd-vma5",
        vma20: "sd-vma20",
      };
      return map[key] || "sd-ma";
    }
    var parts = ['<defs><clipPath id="sd-pclip"><rect x="' + plotL + '" y="0" width="' + plotW + '" height="' + PH + '"/></clipPath></defs>'];
    if (hasSession) pushSessionBands(parts, bars, xAt, step, plotL, plotR, subTop + SH, compact);
    var yLast = lastPx === null ? null : yPrice(lastPx);
    var yLastShown = yLast === null ? null : (outTop ? Math.max(1, topInset) : (outBot ? Math.max(1, PH - botInset) : Math.max(1, Math.min(PH - 1, yLast))));
    var yTicks = compact ? 2 : (PH < 110 ? 2 : (isLineLike ? Math.max(6, Math.min(14, Math.round(PH / 38))) : Math.max(4, Math.min(8, Math.round(PH / 64)))));
    var logLo = useLog ? Math.log(lo) : 0;
    var logHi = useLog ? Math.log(hi) : 0;
    var yZero = pctBase && pctBase > lo && pctBase < hi ? yPrice(pctBase) : null;
    if (yZero !== null && baseStyle !== "line") parts.push('<line class="sd-prev" x1="' + plotL + '" x2="' + plotR + '" y1="' + yZero.toFixed(1) + '" y2="' + yZero.toFixed(1) + '"/>');
    if (yZero !== null && (yLastShown === null || Math.abs(yZero - yLastShown) >= 18)) pctTick(parts, plotL, yZero, pctBase, pctBase, null);
    for (var t = 0; t <= yTicks; t++) {
      var pv = useLog ? Math.exp(logLo + ((logHi - logLo) * t) / yTicks) : (lo + ((hi - lo) * t) / yTicks);
      var yy = yPrice(pv);
      var hideTick = yLastShown !== null && Math.abs(yy - yLastShown) < (isLineLike ? 13 : 18);
      parts.push(
        '<line class="sd-grid" x1="' + plotL + '" x2="' + plotR + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>'
      );
      if (hideTick) continue;
      parts.push(
        '<text class="sd-axis" data-y="' + yy.toFixed(1) + '" text-anchor="start" x="' + (plotR + 6).toFixed(1) + '" y="' + (yy + 4).toFixed(1) + '">' + esc(money(pv)) + "</text>"
      );
      if (pctBase) pctTick(parts, plotL, yy, pv, pctBase, yZero);
    }
    var labelPx = isLineLike ? 78 : 64;
    var labelEvery = Math.max(1, Math.ceil((n * labelPx) / Math.max(plotW, 1)));
    var hasMultiDay = n > 1 && String(bars[0].date || "") !== String(bars[n - 1].date || "");
    var clockStepMin = labelEvery >= 45 ? 60 : (labelEvery >= 22 ? 30 : (labelEvery >= 11 ? 15 : (labelEvery >= 6 ? 10 : (labelEvery >= 3 ? 5 : 1))));
    var lastDate = "", lastLabelRight = -Infinity;
    var lastBarW = 0;
    if (n > 0) {
      var lastB = bars[n - 1];
      var lastLbl = lastB.time ? lastB.time : String(lastB.date || "").slice(5);
      lastBarW = Math.ceil(String(lastLbl).length * 7.6) + 12;
    }
    var vGridBot = SH > 0 ? (subTop + SH) : PH;
    bars.forEach(function (b, i) {
      var date = String(b.date || "");
      var timeStr = String(b.time || "");
      var show = i === 0 || i === n - 1;
      if (!show && timeStr && clockStepMin > 1) {
        var mm = parseInt(timeStr.slice(3, 5), 10);
        if (!isNaN(mm) && (mm % clockStepMin === 0 || (clockStepMin === 60 && timeStr === "09:30"))) show = true;
      } else if (!show && i % labelEvery === 0) {
        show = true;
      }
      if (date && date !== lastDate && (hasMultiDay || (!isLineLike && step >= labelPx))) show = true;
      var label = timeStr ? timeStr : date.slice(5);
      if (timeStr && date && date !== lastDate && (hasMultiDay || !isLineLike)) label = date.slice(5) + " " + timeStr;
      var estW = Math.ceil(String(label).length * 7.6) + 10;
      var cx = xAt(i);
      if (i !== 0 && i !== n - 1) {
        if (cx < lastLabelRight + 8 || cx + estW > plotR - Math.max(48, lastBarW + 10)) show = false;
      }
      if (i === n - 1 && n > 1 && cx - estW < lastLabelRight + 6) {
        show = false;
      }
      if (!show) {
        if (date) lastDate = date;
        return;
      }
      lastDate = date;
      var anchor = i === n - 1 ? "end" : "start";
      var tx = i === n - 1 ? Math.min(plotR - 2, cx) : cx;
      lastLabelRight = i === n - 1 ? plotR : (tx + estW);
      parts.push(
        '<line class="sd-grid" x1="' + cx.toFixed(1) + '" x2="' + cx.toFixed(1) + '" y1="0" y2="' + vGridBot + '"/>' +
          '<text class="sd-axis" text-anchor="' + anchor + '" x="' + tx.toFixed(1) + '" y="' + (H - 4 - localH) + '">' + esc(label) + "</text>" +
          (local ? '<text class="sd-axis sd-axis-local" text-anchor="' + anchor + '" x="' + tx.toFixed(1) + '" y="' + (H - 4) + '">' + esc((localOf(b) || local).hm) + "</text>" : "")
      );
    });
    if (local) parts.push('<text class="sd-axis" x="' + (plotR + 6) + '" y="' + (H - 4 - localH) + '">美东</text><text class="sd-axis sd-axis-local" x="' + (plotR + 6) + '" y="' + (H - 4) + '">' + esc(local.label) + "</text>");
    var prevLabelY = null;
    if (baseStyle === "line" && num(chart.prev_close) !== null) {
      var py = yPrice(num(chart.prev_close));
      prevLabelY = Math.max(topInset + 10, py - 4);
      if (yLast !== null && Math.abs(py - yLast) < 16) prevLabelY = Math.min(PH - 4, py + 14);
      parts.push(
        '<line class="sd-prev" x1="' + plotL + '" x2="' + plotR + '" y1="' + py.toFixed(1) + '" y2="' + py.toFixed(1) + '"/>' +
          '<text class="sd-axis" text-anchor="start" x="' + (plotL + 6).toFixed(1) + '" y="' + prevLabelY.toFixed(1) + '">昨收</text>'
      );
    }
    if (dayBands) {
      [dayBands.low1, dayBands.high1].forEach(function (v) {
        var bv = num(v);
        if (bv === null) return;
        var by = yPrice(bv);
        parts.push(
          '<line class="sd-band1" x1="' + plotL + '" x2="' + plotR + '" y1="' + by.toFixed(1) + '" y2="' + by.toFixed(1) + '"/>'
        );
      });
    }
    if (SH > 0) {
      bars.forEach(function (b, i) {
        var vol = num(b.volume);
        if (vol === null || sub !== "vol") return;
        var top = ySub(vol);
        var bot = ySub(0);
        var up = barUp(b, i, bars, isLineLike ? "line" : "candle");
        parts.push(
          '<rect class="' + (up ? "sd-vol-up" : "sd-vol-down") + '" x="' + (xAt(i) - bodyW / 2).toFixed(1) + '" y="' + Math.min(top, bot).toFixed(1) +
            '" width="' + bodyW.toFixed(1) + '" height="' + Math.max(0.5, Math.abs(bot - top)).toFixed(1) + '"/>'
        );
      });
      if (sub === "vol" && !compact) {
        if (volMa5 && volMa20) {
          var buildVmaPath = function (arr, clsName) {
            var vd = "";
            var vpen = false;
            arr.forEach(function (val, idx) {
              if (val === null) { vpen = false; return; }
              vd += (vpen ? "L" : "M") + xAt(idx).toFixed(1) + " " + ySub(val).toFixed(1) + " ";
              vpen = true;
            });
            return vd ? '<path class="' + clsName + '" d="' + vd + '"/>' : "";
          };
          parts.push(buildVmaPath(volMa5, "sd-vma5"));
          parts.push(buildVmaPath(volMa20, "sd-vma20"));
        } else {
          parts.push(pathOf("vma5", ySub));
          parts.push(pathOf("vma20", ySub));
        }
      }
    }
    if (SH > 0 && sub === "macd") {
      var zero = ySub(0);
      parts.push('<line class="sd-zero" x1="' + plotL + '" x2="' + plotR + '" y1="' + zero.toFixed(1) + '" y2="' + zero.toFixed(1) + '"/>');
      bars.forEach(function (b, i) {
        var h = num(b.macd_hist);
        if (h === null) return;
        var y1 = ySub(h);
        var y0 = ySub(0);
        parts.push(
          '<rect class="' + (h >= 0 ? "sd-vol-up" : "sd-vol-down") + '" x="' + (xAt(i) - bodyW / 2).toFixed(1) + '" y="' + Math.min(y0, y1).toFixed(1) +
            '" width="' + Math.max(1, bodyW).toFixed(1) + '" height="' + Math.max(0.8, Math.abs(y1 - y0)).toFixed(1) + '"/>'
        );
      });
      parts.push(pathOf("macd", ySub));
      parts.push(pathOf("macd_signal", ySub));
    } else if (SH > 0 && sub === "kdj") {
      [20, 80].forEach(function (g) {
        var gy = ySub(g);
        parts.push('<line class="sd-guide" x1="' + plotL + '" x2="' + plotR + '" y1="' + gy.toFixed(1) + '" y2="' + gy.toFixed(1) + '"/>');
      });
      parts.push(pathOf("k", ySub));
      parts.push(pathOf("d", ySub));
      parts.push(pathOf("j", ySub));
    } else if (SH > 0 && sub === "rsi") {
      [30, 70].forEach(function (g) {
        var gy = ySub(g);
        parts.push('<line class="sd-guide" x1="' + plotL + '" x2="' + plotR + '" y1="' + gy.toFixed(1) + '" y2="' + gy.toFixed(1) + '"/>');
      });
      parts.push(pathOf("rsi", ySub));
    }
    if (isLineLike) {
      var last = bars[bars.length - 1];
      var refCmp = num(chart.prev_close) !== null ? num(chart.prev_close) : num(bars[0] && bars[0].close);
      var upLine = refCmp === null || num(last && last.close) >= refCmp;
      var d = "";
      var areaD = "";
      var segStartX = null;
      var segLastX = null;
      var areaBot = (PH - botInset).toFixed(1);
      var pen = false;
      bars.forEach(function (b, i) {
        var v = num(b.close);
        if (v === null) {
          if (pen && segStartX !== null && segLastX !== null && style === "area") {
            areaD += "L" + segLastX + " " + areaBot + " L" + segStartX + " " + areaBot + " Z ";
          }
          pen = false;
          segStartX = null;
          return;
        }
        var px = xAt(i).toFixed(1);
        var pyy = yPrice(v).toFixed(1);
        d += (pen ? "L" : "M") + px + " " + pyy + " ";
        if (style === "area") {
          if (!pen) {
            segStartX = px;
            areaD += "M" + px + " " + pyy + " ";
          } else {
            areaD += "L" + px + " " + pyy + " ";
          }
          segLastX = px;
        }
        pen = true;
      });
      if (pen && segStartX !== null && segLastX !== null && style === "area") {
        areaD += "L" + segLastX + " " + areaBot + " L" + segStartX + " " + areaBot + " Z ";
      }
      if (style === "area" && areaD) {
        parts.push('<path class="sd-area sd-area-lb ' + (upLine ? "sd-area-up" : "sd-area-down") + '" d="' + areaD + '"/>');
      }
      if (d) parts.push('<path class="sd-price sd-price-lb ' + (upLine ? "sd-price-up" : "sd-price-down") + '" d="' + d + '"/>');
      parts.push('<g clip-path="url(#sd-pclip)">' + pathOf("avg", yPrice));
      if (baseStyle !== "line") pushOverlay();
      parts.push("</g>");
    } else {
      bars.forEach(function (b, i) {
        var o = num(b.open);
        var c = num(b.close);
        var h = num(b.high);
        var l = num(b.low);
        if (c === null) return;
        if (o === null) o = c;
        if (h === null) h = Math.max(o, c);
        if (l === null) l = Math.min(o, c);
        var up = c >= o;
        var cls = up ? "sd-up" : "sd-down";
        var cx = xAt(i);
        if (style === "ohlc") {
          var tickW = Math.max(2, bodyW * 0.65);
          parts.push(
            '<line class="' + cls + ' sd-ohlc" x1="' + cx.toFixed(1) + '" x2="' + cx.toFixed(1) + '" y1="' + yPrice(h).toFixed(1) + '" y2="' + yPrice(l).toFixed(1) + '"/>' +
            '<line class="' + cls + ' sd-ohlc" x1="' + (cx - tickW).toFixed(1) + '" x2="' + cx.toFixed(1) + '" y1="' + yPrice(o).toFixed(1) + '" y2="' + yPrice(o).toFixed(1) + '"/>' +
            '<line class="' + cls + ' sd-ohlc" x1="' + cx.toFixed(1) + '" x2="' + (cx + tickW).toFixed(1) + '" y1="' + yPrice(c).toFixed(1) + '" y2="' + yPrice(c).toFixed(1) + '"/>'
          );
          return;
        }
        var top = yPrice(Math.max(o, c));
        var bot = yPrice(Math.min(o, c));
        var hollowCls = style === "hollow" && up ? " sd-hollow" : "";
        parts.push(
          '<line class="' + cls + '" x1="' + cx.toFixed(1) + '" x2="' + cx.toFixed(1) + '" y1="' + yPrice(h).toFixed(1) + '" y2="' + yPrice(l).toFixed(1) + '"/>' +
            '<rect class="' + cls + hollowCls + '" x="' + (cx - bodyW / 2).toFixed(1) + '" y="' + top.toFixed(1) + '" width="' + bodyW.toFixed(1) +
            '" height="' + Math.max(style === "hollow" && up ? 1.5 : 1, bot - top).toFixed(1) + '"/>'
        );
      });
      pushOverlay();
    }
    var refTags = [], pills = [];  // pills：已放的标签
    if (!compact && box && Array.isArray(box.refLines) && box.refLines.length) {
      box.refLines.forEach(function (ref) {
        if (!ref) return;
        var rp = num(ref.price), ry = rp === null || rp < lo || rp > hi ? NaN : yPrice(rp);
        if (!isFinite(ry) || ry < topInset || ry > PH - botInset) return;
        var kind = ref.kind === "buy" ? "buy" : ref.kind === "sell" ? "sell" : ref.kind === "alert" ? "alert" : ref.kind === "stop" ? "stop" : "cost";
        if (ref.ghost) { parts.push('<line class="sd-ref sd-ref-' + kind + ' is-ghost" x1="' + plotL.toFixed(1) + '" x2="' + plotR.toFixed(1) + '" y1="' + ry.toFixed(1) + '" y2="' + ry.toFixed(1) + '"/>'); return; }
        var lbl = String(ref.label || money(rp));
        var lw = Math.ceil(lbl.length * 6.8 + (lbl.match(/[^\x00-\xff]/g) || []).length * 6) + 12;
        var pillX = kind === "cost" ? (plotL + 6) : Math.max(plotL + 2, plotR - lw - 4);
        var pillY = Math.max(topInset + 1, Math.min(PH - botInset - 17, ry - 8));
        if (kind !== "cost") pills.forEach(function (q) { if (Math.abs(q.y - pillY) < 17 && pillX + lw > q.x) pillX = q.x - lw - 4; });  // 挨得近就往左让
        pills.push({ x: pillX, y: pillY });
        parts.push('<line class="sd-ref sd-ref-' + kind + (ref.wait ? " is-wait" : "") + '" data-ref-label="' + esc(lbl) + '" x1="' + plotL.toFixed(1) + '" x2="' + plotR.toFixed(1) + '" y1="' + ry.toFixed(1) + '" y2="' + ry.toFixed(1) + '"/>');
        refTags.push('<g' + (ref.ordKey ? ' class="sd-ref-tag' + (ref.canAmend ? " is-amendable" : "") + (ref.on ? " is-on" : "") + '" data-ord-key="' + esc(ref.ordKey) + '"' : "") + '>' +
          '<rect class="sd-ref-pill sd-ref-pill-' + kind + '" x="' + pillX.toFixed(1) + '" y="' + pillY.toFixed(1) + '" width="' + lw + '" height="16" rx="4"/>' +
          '<text class="sd-ref-t sd-ref-t-' + kind + '" text-anchor="middle" dominant-baseline="middle" x="' + (pillX + lw / 2).toFixed(1) + '" y="' + (pillY + 8).toFixed(1) + '">' + esc(lbl) + "</text></g>");
      });
    }
    if (!compact && box && Array.isArray(box.drawings) && box.drawings.length) {
      box.drawings.forEach(function (dr) {
        if (!dr) return;
        var prevCls = dr.preview ? " sd-draw-preview" : "";
        if (dr.type === "hline") {
          var hp = num(dr.price);
          if (hp === null || hp < lo || hp > hi) return;
          var hy = yPrice(hp);
          if (!isFinite(hy) || hy < topInset || hy > PH - botInset) return;
          var hLbl = money(hp);
          var hw = Math.ceil(hLbl.length * 6.8) + 10;
          var hyPill = Math.max(topInset + 1, Math.min(PH - botInset - 16, hy - 8));
          parts.push(
            '<line class="sd-draw-line' + prevCls + '" x1="' + plotL.toFixed(1) + '" x2="' + plotR.toFixed(1) + '" y1="' + hy.toFixed(1) + '" y2="' + hy.toFixed(1) + '"/>' +
            '<rect class="sd-draw-pill" x="' + (plotL + 4).toFixed(1) + '" y="' + hyPill.toFixed(1) + '" width="' + hw + '" height="16" rx="4"/>' +
            '<text class="sd-draw-t" text-anchor="middle" dominant-baseline="middle" x="' + (plotL + 4 + hw / 2).toFixed(1) + '" y="' + (hyPill + 8).toFixed(1) + '">' + esc(hLbl) + "</text>"
          );
        } else if (dr.type === "trend") {
          var p0 = num(dr.p0);
          var p1 = num(dr.p1);
          var s0 = num(dr.s0);
          var s1 = num(dr.s1);
          if (p0 === null || p1 === null || s0 === null || s1 === null) return;
          var tx0 = xAt(s0);
          var ty0 = yPrice(p0);
          var tx1 = xAt(s1);
          var ty1 = yPrice(p1);
          if (!isFinite(tx0) || !isFinite(ty0) || !isFinite(tx1) || !isFinite(ty1)) return;
          var seg = clipSegment(tx0, ty0, tx1, ty1, plotL, topInset, plotR, PH - botInset);
          if (seg) {
            parts.push(
              '<line class="sd-draw-line' + prevCls + '" x1="' + seg[0].toFixed(1) + '" y1="' + seg[1].toFixed(1) + '" x2="' + seg[2].toFixed(1) + '" y2="' + seg[3].toFixed(1) + '"/>'
            );
          }
          if (tx0 >= plotL && tx0 <= plotR && ty0 >= topInset && ty0 <= PH - botInset) {
            parts.push('<circle class="sd-draw-pt" cx="' + tx0.toFixed(1) + '" cy="' + ty0.toFixed(1) + '" r="3.2"/>');
          }
          if (tx1 >= plotL && tx1 <= plotR && ty1 >= topInset && ty1 <= PH - botInset) {
            parts.push('<circle class="sd-draw-pt" cx="' + tx1.toFixed(1) + '" cy="' + ty1.toFixed(1) + '" r="3.2"/>');
          }
        }
      });
    }
    if (!compact && box && box.measure) {
      var ms = box.measure;
      var mi0 = Math.max(0, Math.min(n - 1, Number(ms.i0) || 0));
      var mi1 = Math.max(0, Math.min(n - 1, Number(ms.i1) || 0));
      var mx0 = xAt(mi0);
      var mx1 = xAt(mi1);
      var mLeft = Math.min(mx0, mx1);
      var mW = Math.max(2, Math.abs(mx1 - mx0));
      parts.push(
        '<rect class="sd-meas-box" x="' + mLeft.toFixed(1) + '" y="' + topInset + '" width="' + mW.toFixed(1) + '" height="' + Math.max(1, PH - topInset - botInset) + '"/>'
      );
      var mp0 = num(ms.p0);
      var mp1 = num(ms.p1);
      if (mp0 !== null && mp1 !== null) {
        var my0 = Math.max(topInset, Math.min(PH - botInset, yPrice(mp0)));
        var my1 = Math.max(topInset, Math.min(PH - botInset, yPrice(mp1)));
        if (isFinite(my0) && isFinite(my1)) {
          parts.push(
            '<line class="sd-meas-line" x1="' + mx0.toFixed(1) + '" y1="' + my0.toFixed(1) + '" x2="' + mx1.toFixed(1) + '" y2="' + my1.toFixed(1) + '"/>' +
            '<circle class="sd-meas-pt" cx="' + mx0.toFixed(1) + '" cy="' + my0.toFixed(1) + '" r="3.5"/>' +
            '<circle class="sd-meas-pt" cx="' + mx1.toFixed(1) + '" cy="' + my1.toFixed(1) + '" r="3.5"/>'
          );
        }
      }
    }
    if (!compact) {
      markExtreme(parts, bars, xAt, yPrice, isLineLike ? "close" : "high", true, plotL, plotR, PH, topInset, prevLabelY);
      markExtreme(parts, bars, xAt, yPrice, isLineLike ? "close" : "low", false, plotL, plotR, PH, topInset, prevLabelY);
    }
    var lastTagHtml = pushLastPrice(parts, lastPx, dotIdx, yLast, outTop, outBot, topInset, botInset, showPct, liveBase, plotL, plotR, xAt, PH, W, {
      compact: compact, tailInView: tailInView, barLastPx: barLastPx, barLast: barLast, liveLabel: liveLabel, liveSession: liveSession, pctBase: pctBase
    });
    parts.push('<line class="sd-cross" id="sd-cross" x1="' + plotL + '" x2="' + plotL + '" y1="0" y2="' + (subTop + SH) + '" visibility="hidden"/>');
    parts.push('<line class="sd-cross sd-cross-y" id="sd-cross-y" x1="' + plotL + '" x2="' + plotR + '" y1="0" y2="0" visibility="hidden"/>');
    parts.push('<rect class="sd-hit" id="sd-hit" x="' + plotL + '" y="0" width="' + plotW + '" height="' + (subTop + SH) + '"/>');
    parts = parts.concat(refTags);  // 标签放在鼠标层上面，才点得到
    if (lastTagHtml) parts.push(lastTagHtml);
    if (chart && chart.stale_until) parts.push(staleTag(chart, plotL, plotR, PH - botInset));
    if (!compact && box && Array.isArray(box.barFills) && box.barFills.length && typeof window !== "undefined" && window.DeskChartTrading && window.DeskChartTrading.renderBarFillsSvg) {
      window.DeskChartTrading.renderBarFillsSvg(parts, box.barFills, bars, { plotL: plotL, plotR: plotR, topInset: topInset, botInset: botInset, PH: PH, xAt: xAt, yPrice: yPrice, pick: box.pickLink });
    }
    var aria = isLineLike ? "分时走势图" : "K 线走势图";
    return (
      '<svg class="sd-chart" id="sd-chart" viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="none" role="img" aria-label="' +
      esc((box && box.symbol) || _ctx.symbol || "") + " " + aria + '" data-w="' + W + '" data-h="' + H + '" data-step="' + step + '" data-plotl="' + plotL + '" data-plotw="' + plotW + '" data-padl="' + padL + '" data-padr="' + padR + '" data-plotr="' + plotR + '" data-i0="' + i0 + '" data-count="' + n + '" data-n="' + n + '" data-slots="' + slots +
      '" data-ph="' + PH + '" data-top-inset="' + topInset + '" data-bot-inset="' + botInset + '" data-sub-top="' + subTop + '" data-sh="' + SH + '" data-sub="' + esc(sub) + '" data-lo="' + lo + '" data-hi="' + hi + '" data-log="' + (useLog ? "1" : "0") + '" data-base="' + (base !== null ? base : "") + '" data-pct="' + (pctBase || "") + '">' + parts.join("") + "</svg>"
    );
  }

  /* 横虚线始终指示实时现价，左侧药丸显示该价格（超出当前视口纵轴时贴顶/贴底吸附带箭头，不压扁历史 K 线）。整段共用昨收时，右侧同高放涨跌幅。 */
  function pushLastPrice(parts, lastPx, dotIdx, yLast, outTop, outBot, topInset, botInset, showPct, base, plotL, plotR, xAt, priceH, svgW, meta) {
    if (lastPx === null || yLast === null || !isFinite(yLast)) return;
    var minLineY = Math.max(1, topInset || 1);
    var maxLineY = Math.max(minLineY, priceH - Math.max(1, botInset || 1));
    var yLine = outTop ? minLineY : (outBot ? maxLineY : Math.max(1, Math.min(priceH - 1, yLast)));
    var pillH = 20;
    var yPill = Math.max(pillH / 2 + 1, Math.min(priceH - pillH / 2 - 1, yLine));
    var lineCls = "sd-last-line" + ((outTop || outBot) ? " sd-last-clamped" : "");
    parts.push(
      '<line class="' + lineCls + '" x1="' + plotL.toFixed(1) + '" x2="' + plotR.toFixed(1) +
      '" y1="' + yLine.toFixed(1) + '" y2="' + yLine.toFixed(1) + '"/>'
    );
    if (!outTop && !outBot && dotIdx >= 0) {
      var cx = xAt(dotIdx);
      parts.push(
        '<circle class="sd-last-glow" cx="' + cx.toFixed(1) + '" cy="' + yLast.toFixed(1) + '" r="7"/>' +
        '<circle class="sd-last-dot" cx="' + cx.toFixed(1) + '" cy="' + yLast.toFixed(1) + '" r="3.2"/>'
      );
    }
    var m = meta || {};
    var barLast = m.barLast || null;
    var liveLabel = String(m.liveLabel || "").trim();
    var liveSession = String(m.liveSession || "").trim();
    var barSessCode = barLast && barLast.session ? String(barLast.session).trim() : "";
    var barSessZh = barLast && barLast.session_zh ? String(barLast.session_zh).trim() : "";
    var normLiveSess = (liveSession === "weekend_24_7" || liveSession === "early") ? "overnight" : liveSession;
    var isCrossSession = (normLiveSess && barSessCode)
      ? (normLiveSess !== barSessCode || ((liveSession === "weekend_24_7" || liveSession === "early") && !!barSessZh && barSessZh !== liveLabel))
      : (barSessZh ? (liveLabel !== barSessZh) : (liveLabel !== "盘中"));
    var showDetachedTag = !m.compact && m.tailInView !== false && dotIdx < 0
      && m.barLastPx !== null && m.barLastPx !== undefined && Math.abs(lastPx - m.barLastPx) > 1e-4
      && !!liveLabel && isCrossSession;
    var tagHtml = "";
    if (showDetachedTag && plotR - plotL >= 180) {
      var tagTw = 0;
      for (var ti = 0; ti < liveLabel.length; ti++) tagTw += liveLabel.charCodeAt(ti) > 127 ? 12 : 7.4;
      var tagW = Math.ceil(tagTw) + 12;
      var tagH = 16;
      var tagX = Math.max(plotL + 84, plotR - tagW - 6);
      var tagY = Math.max((topInset || 0) + 1, Math.min(priceH - (botInset || 0) - tagH - 1, yLine - tagH / 2));
      var barStamp = barLast ? [barLast.date || "", barLast.time || ""].filter(Boolean).join(" ") : "";
      var barSess = barLast && barLast.session_zh ? String(barLast.session_zh) : "";
      var tipTxt = liveLabel.indexOf("24/7") >= 0
        ? (liveLabel + " 实时价 " + money(lastPx) + "；历史走势截至 " + barStamp + (barSess ? " " + barSess : "") + " " + money(m.barLastPx) + "（IB 历史分钟线暂不含 24/7 周末/ATS 成交）")
        : (liveLabel + " 实时价 " + money(lastPx) + "；当前走势截至 " + barStamp + (barSess ? " " + barSess : "") + " " + money(m.barLastPx));
      tagHtml = '<g class="sd-last-tag" data-tip="' + esc(tipTxt) + '"><title>' + esc(tipTxt) + '</title>' +
        '<rect class="sd-last-tag-bg" x="' + tagX.toFixed(1) + '" y="' + tagY.toFixed(1) + '" width="' + tagW.toFixed(1) + '" height="' + tagH + '" rx="4"/>' +
        '<text class="sd-last-tag-t" text-anchor="middle" dominant-baseline="middle" x="' + (tagX + tagW / 2).toFixed(1) + '" y="' + (tagY + tagH / 2).toFixed(1) + '">' + esc(liveLabel) + "</text></g>";
    }
    var prefix = outTop ? "↑ " : (outBot ? "↓ " : "");
    parts.push(lastPill(plotR + 4, yPill, prefix + money(lastPx), "right", svgW));
    if (m.pctBase) parts.push(lastPill(plotL - 4, yPill, pctOf(lastPx, m.pctBase), "left", svgW));
    return tagHtml;
  }

  /* K 线过旧时在图左下角标明停在哪一刻，原因放悬停提示。 */
  function staleTag(chart, plotL, plotR, bottom) {
    var full = "旧数据 · 停在 " + chart.stale_until;
    var label = plotR - plotL >= 210 ? full : "旧数据";
    var w = Math.ceil(label.replace(/[^\x00-\x7f]/g, "aa").length * 7) + 14, y = bottom - 24;
    var tip = full + "（美东）。" + (chart.message || "");
    return '<g class="sd-last-tag sd-stale-tag" data-tip="' + esc(tip) + '"><title>' + esc(tip) + "</title>" +
      '<rect class="sd-last-tag-bg" x="' + (plotL + 6).toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + w + '" height="20" rx="4"/>' +
      '<text class="sd-last-tag-t" text-anchor="middle" dominant-baseline="middle" x="' + (plotL + 6 + w / 2).toFixed(1) + '" y="' + (y + 10).toFixed(1) + '">' + esc(label) + "</text></g>";
  }

  function pctOf(price, base) { var p = (price / base - 1) * 100, t = p.toFixed(2); return (Number(t) > 0 ? "+" : "") + (Number(t) === 0 ? "0.00" : t) + "%"; }
  function pctTick(parts, plotL, y, price, base, yZero) {
    if (yZero !== null && Math.abs(y - yZero) < 15) return;  // 给 0.00% 让位
    var t = pctOf(price, base);
    parts.push('<text class="sd-axis sd-pct' + (t === "0.00%" ? "" : t.charAt(0) === "+" ? " is-up" : " is-down") + '" data-y="' + y.toFixed(1) + '" text-anchor="end" x="' + (plotL - 6) + '" y="' + (y + 4).toFixed(1) + '">' + t + "</text>");
  }

  function lastPill(edge, y, label, side, svgW) {
    var tw = Math.ceil(String(label).length * 7.4);
    var w = tw + 14;
    var h = 20;
    var x = side === "left" ? edge - w : edge;
    if (x < 1) x = 1;
    if (x + w > svgW - 1) x = Math.max(1, svgW - 1 - w);
    var y0 = y - h / 2;
    return (
      '<rect class="sd-last-pill" x="' + x.toFixed(1) + '" y="' + y0.toFixed(1) +
      '" width="' + w.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="10" ry="10"/>' +
      '<text class="sd-last-pill-t" text-anchor="middle" dominant-baseline="middle" x="' +
      (x + w / 2).toFixed(1) + '" y="' + y.toFixed(1) + '">' + esc(label) + "</text>"
    );
  }

  function pushSessionBands(parts, bars, xAt, step, plotL, plotR, bandH, compact) {
    var runs = [];
    bars.forEach(function (b, i) {
      var s = b.session || "";
      if (!s) return;
      var last = runs[runs.length - 1];
      if (!last || last.session !== s || (last.zh || "") !== (b.session_zh || "")) runs.push({ session: s, zh: b.session_zh || "", i0: i, i1: i });
      else last.i1 = i;
    });
    runs.forEach(function (run, idx) {
      var x0 = Math.max(plotL, xAt(run.i0) - step / 2);
      var x1 = Math.min(plotR, xAt(run.i1) + step / 2);
      var cls = run.session === "overnight"
        ? "sd-band-ovn"
        : run.session === "pre"
          ? "sd-band-pre sd-band-ext"
          : run.session === "rth"
            ? "sd-band-rth"
            : "sd-band-post sd-band-ext";
      var lblCls = run.session === "overnight"
        ? "sd-band-label-ovn"
        : run.session === "pre"
          ? "sd-band-label-pre"
          : run.session === "rth"
            ? "sd-band-label-rth"
            : "sd-band-label-post";
      parts.push(
        '<rect class="' + cls + '" x="' + x0.toFixed(1) + '" y="0" width="' + Math.max(0, x1 - x0).toFixed(1) +
        '" height="' + bandH + '"/>'
      );
      if (idx > 0) {
        parts.push(
          '<line class="sd-band-line" x1="' + x0.toFixed(1) + '" x2="' + x0.toFixed(1) + '" y1="0" y2="' + bandH + '"/>'
        );
      }
      if (x1 - x0 >= 32 && run.zh) {
        var lblY = compact ? 13 : 32;
        parts.push(
          '<text class="sd-axis sd-band-label ' + lblCls + '" text-anchor="middle" x="' + ((x0 + x1) / 2).toFixed(1) + '" y="' + lblY + '">' +
          esc(run.zh) + "</text>"
        );
      }
    });
  }

  function barUp(b, i, bars, style) {
    var c = num(b.close);
    if (style === "line") {
      var prev = i > 0 ? num(bars[i - 1].close) : num(b.ref);
      if (prev === null) prev = num(b.open);
      return c !== null && prev !== null ? c >= prev : true;
    }
    var o = num(b.open);
    if (o === null) return true;
    return c !== null && c >= o;
  }

  function markExtreme(parts, bars, xAt, yPrice, key, isHigh, plotL, plotR, priceH, topInset, avoidRightY) {
    var best = null;
    var idx = -1;
    bars.forEach(function (b, i) {
      var v = num(b[key]);
      if (v === null) return;
      if (best === null || (isHigh ? v > best : v < best)) {
        best = v;
        idx = i;
      }
    });
    if (idx < 0) return;
    var yy = yPrice(best);
    var yLimit = priceH || 246;
    var cx = xAt(idx);
    var xLimit = Math.min(plotR - 64, plotL + Math.max(0, plotR - plotL) * 0.8);
    var toLeft = cx > xLimit;
    var anchor = toLeft ? "end" : "start";
    var yText = Math.max((topInset || 14) + 6, Math.min(yLimit - 8, yy));
    if (toLeft && avoidRightY != null && Math.abs(yText - avoidRightY) < 14) {
      yText = isHigh ? Math.max((topInset || 14) + 6, avoidRightY - 14) : Math.min(yLimit - 8, avoidRightY + 14);
    }
    var tx1 = toLeft ? cx - 2 : cx + 2;
    var tx2 = toLeft ? cx - 9 : cx + 9;
    var x = toLeft ? cx - 11 : cx + 11;
    parts.push(
      '<line class="sd-mark-tick" x1="' + tx1.toFixed(1) + '" x2="' + tx2.toFixed(1) + '" y1="' + yText.toFixed(1) + '" y2="' + yText.toFixed(1) + '"/>' +
      '<text class="sd-mark" dominant-baseline="middle" text-anchor="' + anchor + '" x="' + x.toFixed(1) + '" y="' + yText.toFixed(1) + '">' + esc(money(best)) + "</text>"
    );
  }

  function chgHtml(b) {
    if (!b || num(b.chg) === null) return "涨跌 —";
    var sign = b.chg > 0 ? "+" : "";
    return '<span class="' + pnlClass(b.chg) + '">' + sign + esc(money(b.chg)) + "（" + sign + esc(pct(b.chg_pct)) + "）</span>";
  }

  function overlayText(b, ctx) {
    var ov = (ctx && ctx.overlay) || "ma";
    if (!b || ov === "none") return "";
    if (ov === "ema") return ' · <span class="sd-ma5-t">EMA12 ' + esc(money(b.ema12)) + '</span> · <span class="sd-ma10-t">EMA26 ' + esc(money(b.ema26)) + "</span>";
    if (ov === "boll") return ' · <span class="sd-boll-t">BOLL ' + esc(money(b.boll_up)) + " / " + esc(money(b.boll_mid)) + " / " + esc(money(b.boll_dn)) + "</span>";
    return (
      ' · <span class="sd-ma5-t">MA5 ' + esc(money(b.ma5)) + '</span> · <span class="sd-ma10-t">MA10 ' + esc(money(b.ma10)) +
      '</span> · <span class="sd-ma20-t">MA20 ' + esc(money(b.ma20)) + '</span> · <span class="sd-ma60-t">MA60 ' + esc(money(b.ma60)) + "</span>"
    );
  }

  function subText(b, ctx) {
    var sub = (ctx && ctx.sub) || "vol";
    if (!b || sub === "vol") return "";
    if (sub === "macd") return " · MACD " + esc(money(b.macd)) + " / " + esc(money(b.macd_signal)) + " / " + esc(money(b.macd_hist));
    if (sub === "kdj") return " · KDJ " + esc(money(b.k)) + " / " + esc(money(b.d)) + " / " + esc(money(b.j));
    if (sub === "rsi") return " · RSI " + (num(b.rsi) === null ? "—" : esc(Number(b.rsi).toFixed(2)));
    return "";
  }

  function readout(b, chart, ctx) {
    var style = chart && chart.style;
    if (!b) return style === "line" ? "移动鼠标看分时价格、均价和相对昨收的涨跌" : "移动鼠标看这根 K 线的开高低收";
    var when = esc(b.date || "") + (b.time ? " " + esc(b.time) : "") + (root.DeskCore && root.DeskCore.localText ? esc(root.DeskCore.localText(b)) : "") + (b.session_zh ? " " + esc(b.session_zh) : "");
    if (style === "line") {
      return when + " · 价 " + esc(money(b.close)) + " · 均价 " + esc(money(b.avg)) + " · " + chgHtml(b) + " · 量 " + esc(bigCount(b.volume)) + subText(b, ctx);
    }
    return (
      when + " · 开 " + esc(money(b.open)) + " · 高 " + esc(money(b.high)) + " · 低 " + esc(money(b.low)) +
      " · 收 " + esc(money(b.close)) + " · " + chgHtml(b) + " · 量 " + esc(bigCount(b.volume)) + overlayText(b, ctx) + subText(b, ctx)
    );
  }

  function legendHtml(chart, ctx) {
    if ((chart.style || "") === "line") {
      var bandLegend = chart.view === "intraday" && chart.bands ? ' <i class="sd-l-band"></i>±1σ' : "";
      var prevLegend = chart.group === "min" && num(chart.prev_close) === null ? "" : ' <i class="sd-l-prev"></i>昨收';
      return '<span class="sd-legend"><i class="sd-l-price"></i>价格 <i class="sd-l-avg"></i>均价' + prevLegend + bandLegend + "</span>";
    }
    var ov = (ctx && ctx.overlay) || "ma";
    var bits = '<i class="sd-k-up"></i>涨 <i class="sd-k-down"></i>跌';
    if (ov === "ma") bits += ' <i class="sd-l-ma5"></i>MA5 <i class="sd-l-ma10"></i>MA10 <i class="sd-l-ma20"></i>MA20 <i class="sd-l-ma60"></i>MA60';
    else if (ov === "ema") bits += ' <i class="sd-l-ma5"></i>EMA12 <i class="sd-l-ma10"></i>EMA26';
    else if (ov === "boll") bits += ' <i class="sd-l-boll"></i>BOLL';
    return '<span class="sd-legend">' + bits + "</span>";
  }

  root.StockDetailChart = {
    priceToY: priceToY,
    yToPrice: yToPrice,
    slotToX: slotToX,
    xToSlot: xToSlot,
    clipSegment: clipSegment,
    chartSvg: chartSvg,
    readout: readout,
    legendHtml: legendHtml,
  };
})(window);
