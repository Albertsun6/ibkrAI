/* 个股主图交易交互层（window.DeskChartTrading）：
   负责正股买卖成交去重与多周期区间归属、挂单线和标签/远端边缘浮标、
   图上拖拽改价预览（绝不绕过二次确认）与高对比纯白成交悬停卡片。 */
(function (root) {
  "use strict";

  var AMENDABLE_TYPES = { LMT: 1, "STP LMT": 1, LIT: 1, LOC: 1 };
  var MIN_VIEW_MINS = {
    intraday: 1, d5: 5, "1min": 1, "2min": 2, "3min": 3,
    "5min": 5, "10min": 10, "15min": 15, "30min": 30, "60min": 60
  };
  var TYPE_ZH = {
    LMT: "限价", MKT: "市价", STP: "止损", "STP LMT": "止损限价",
    LIT: "触及限价", MIT: "触及市价", TRAIL: "追踪止损",
    "TRAIL LIMIT": "追踪限价", MOC: "收盘市价", LOC: "收盘限价", OCA: "止盈止损"
  };

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function normSym(s) {
    return String(s || "").trim().toUpperCase().replace(/ /g, ".");
  }

  function roundTick(px) {
    var v = Math.max(0.0001, Number(px));
    if (!isFinite(v)) return 0;
    return v < 1 ? Number(v.toFixed(4)) : Number(v.toFixed(2));
  }

  function fmtPx(v) {
    var n = Number(v);
    if (!isFinite(n) || n <= 0) return "--";
    return n < 1 ? n.toFixed(4) : n.toFixed(2);
  }

  function fmtQty(v) {
    var n = Number(v);
    if (!isFinite(n)) return "0";
    return Math.abs(n - Math.round(n)) < 1e-6 ? String(Math.round(n)) : String(Number(n.toFixed(2)));
  }

  function typeZhShort(code) {
    var up = String(code || "LMT").trim().toUpperCase();
    return TYPE_ZH[up] || up || "限价";
  }

  function splitExecId(execId) {
    var text = String(execId || "").trim();
    var idx = text.lastIndexOf(".");
    if (idx > 0) {
      var tail = text.slice(idx + 1);
      if (/^\d{2}$/.test(tail)) {
        return { family: text.slice(0, idx), seq: parseInt(tail, 10) };
      }
    }
    return { family: text, seq: 0 };
  }

  function parseEtPartsFromIso(iso) {
    var s = String(iso || "").trim();
    if (!s) return { date_et: "", hm_et: "", hms_et: "" };
    // 已含 YYYY-MM-DD HH:MM 或 YYYY-MM-DDTHH:MM（且无 Z/偏移）直接提取
    var mLocal = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::(\d{2}))?$/.exec(s);
    if (mLocal) {
      return { date_et: mLocal[1], hm_et: mLocal[2], hms_et: mLocal[2] + ":" + (mLocal[3] || "00") };
    }
    try {
      var d = new Date(s);
      if (isNaN(d.getTime())) return { date_et: "", hm_et: "", hms_et: "" };
      if (typeof Intl !== "undefined" && Intl.DateTimeFormat) {
        var fmt = new Intl.DateTimeFormat("en-CA", {
          timeZone: "America/New_York",
          year: "numeric", month: "2-digit", day: "2-digit",
          hour: "2-digit", minute: "2-digit", second: "2-digit",
          hour12: false
        });
        var parts = fmt.formatToParts(d);
        var map = {};
        parts.forEach(function (p) { map[p.type] = p.value; });
        var hh = map.hour === "24" ? "00" : map.hour;
        return {
          date_et: map.year + "-" + map.month + "-" + map.day,
          hm_et: hh + ":" + map.minute,
          hms_et: hh + ":" + map.minute + ":" + map.second
        };
      }
    } catch (_e) {}
    return { date_et: s.slice(0, 10), hm_et: "", hms_et: "" };
  }

  function extractStockFills(symbol, source, existingList, replaceAll) {
    var target = normSym(symbol);
    if (!target) return [];
    var byFamily = {};

    function ingest(item) {
      if (!item || typeof item !== "object") return;
      if (normSym(item.symbol) !== target) return;
      var sec = String(item.sec_type || "STK").trim().toUpperCase();
      if (sec !== "STK" || item.expiry || item.right || Number(item.strike || 0) > 0) return;
      var qty = Number(item.qty || 0);
      var price = Number(item.price || 0);
      if (!(qty > 0) || !(price > 0)) return;
      var sideRaw = String(item.side || "").trim().toUpperCase();
      var side = (sideRaw === "SELL" || sideRaw === "SLD" || sideRaw === "S") ? "SELL" : "BUY";
      var execId = String(item.exec_id || "").trim() ||
        ("anon|" + String(item.time || item.time_sort || "") + "|" + side + "|" + price + "|" + qty);
      var sp = splitExecId(execId);
      var prev = byFamily[sp.family];
      if (prev && prev.seq > sp.seq) return;
      var dateEt = String(item.date_et || "");
      var hmEt = String(item.hm_et || "");
      var hmsEt = String(item.hms_et || "");
      if (!dateEt || !hmEt) {
        var parsed = parseEtPartsFromIso(item.time || item.time_sort || "");
        if (!dateEt) dateEt = parsed.date_et;
        if (!hmEt) hmEt = parsed.hm_et;
        if (!hmsEt) hmsEt = parsed.hms_et;
      }
      var usSession = String(item.us_session || dateEt || "");
      byFamily[sp.family] = {
        seq: sp.seq,
        row: {
          exec_id: execId,
          exec_family: sp.family,
          ib_order_id: Number(item.ib_order_id || 0),
          perm_id: Number(item.perm_id || 0),
          symbol: target,
          sec_type: "STK",
          side: side,
          qty: qty,
          price: price,
          time: String(item.time || item.time_sort || ""),
          date_et: dateEt,
          hm_et: hmEt,
          hms_et: hmsEt || hmEt,
          us_session: usSession,
          link: item.link,
          net: item.net
        }
      };
    }

    if (!replaceAll && Array.isArray(existingList)) {
      existingList.forEach(ingest);
    }
    if (source && typeof source === "object") {
      var list = Array.isArray(source.fills) && source.fills.length
        ? source.fills
        : (Array.isArray(source.executions) && source.executions.length
          ? source.executions
          : (Array.isArray(source.executions_today) ? source.executions_today : []));
      list.forEach(ingest);
    }

    var out = Object.keys(byFamily).map(function (k) { return byFamily[k].row; });
    out.sort(function (a, b) {
      var ka = (a.date_et || "") + " " + (a.hms_et || a.time || "") + " " + a.exec_id;
      var kb = (b.date_et || "") + " " + (b.hms_et || b.time || "") + " " + b.exec_id;
      return ka < kb ? -1 : ka > kb ? 1 : 0;
    });
    return out;
  }

  function hmToMin(hm) {
    var m = /^(\d{1,2}):(\d{2})/.exec(String(hm || "").trim());
    if (!m) return -1;
    return parseInt(m[1], 10) * 60 + parseInt(m[2], 10);
  }

  function weekBucketOf(dateStr) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(dateStr || ""));
    if (!m) return "";
    var dt = new Date(Date.UTC(parseInt(m[1], 10), parseInt(m[2], 10) - 1, parseInt(m[3], 10)));
    var dow = (dt.getUTCDay() + 6) % 7; // Monday = 0
    dt.setUTCDate(dt.getUTCDate() - dow);
    return dt.toISOString().slice(0, 10);
  }

  function periodBucketKey(dateStr, view) {
    var d = String(dateStr || "").slice(0, 10);
    if (d.length < 10) return "";
    if (view === "year") return d.slice(0, 4);
    if (view === "quarter") {
      var mo = parseInt(d.slice(5, 7), 10);
      return d.slice(0, 4) + "-Q" + (Math.floor((mo - 1) / 3) + 1);
    }
    if (view === "month") return d.slice(0, 7);
    if (view === "week") return weekBucketOf(d);
    return d;
  }

  function matchFillsToBars(bars, fills, view, rthOnly) {
    if (!Array.isArray(bars) || !bars.length || !Array.isArray(fills) || !fills.length) return [];
    var barMins = MIN_VIEW_MINS[view] || 0;
    var byBarIdx = {};

    function addToBar(idx, f) {
      if (idx < 0 || idx >= bars.length) return;
      var slot = byBarIdx[idx];
      if (!slot) {
        slot = { idx: idx, buy: null, sell: null };
        byBarIdx[idx] = slot;
      }
      var sideKey = f.side === "SELL" ? "sell" : "buy";
      var bkt = slot[sideKey];
      if (!bkt) {
        bkt = { side: f.side, qty: 0, notional: 0, avgPrice: 0, fillCount: 0, orderKeys: {}, orderCount: 0, latestTime: "", isExt: false };
        slot[sideKey] = bkt;
      }
      if (f.link != null) { (slot.links = slot.links || []).push({ id: f.link, price: f.price, net: f.net }); (bkt.links = bkt.links || []).push(f.link); }
      bkt.qty += f.qty;
      bkt.notional += f.qty * f.price;
      bkt.avgPrice = bkt.qty > 0 ? (bkt.notional / bkt.qty) : f.price;
      bkt.fillCount += 1;
      var oKey = f.perm_id > 0 ? ("p:" + f.perm_id) : (f.ib_order_id > 0 ? ("o:" + f.ib_order_id) : ("e:" + (f.exec_family || f.exec_id)));
      if (!bkt.orderKeys[oKey]) {
        bkt.orderKeys[oKey] = 1;
        bkt.orderCount += 1;
      }
      var tStr = (f.date_et ? (f.date_et + " ") : "") + (f.hms_et || f.hm_et || "");
      if (tStr > bkt.latestTime) bkt.latestTime = tStr;
      var fMin = hmToMin(f.hm_et);
      if (fMin >= 0 && (fMin < 570 || fMin >= 960)) bkt.isExt = true;
    }

    if (barMins > 0) {
      // 分钟周期：按美东实际日历日 date_et + 左闭右开区间 [barStart, min(nextSameDayBarStart, barStart + barMins))
      var dayGroups = {};
      for (var i = 0; i < bars.length; i++) {
        var b = bars[i];
        var bd = String((b && b.date) || "").slice(0, 10);
        var bm = hmToMin(b && b.time);
        if (!bd || bm < 0) continue;
        if (!dayGroups[bd]) dayGroups[bd] = [];
        dayGroups[bd].push({ idx: i, min: bm });
      }
      fills.forEach(function (f) {
        var fd = f.date_et;
        var fm = hmToMin(f.hm_et);
        if (!fd || fm < 0) return;
        if (rthOnly && (fm < 570 || fm >= 960)) return;
        var grp = dayGroups[fd];
        if (!grp || !grp.length) return;
        for (var j = 0; j < grp.length; j++) {
          var cur = grp[j];
          var nextMin = j + 1 < grp.length ? grp[j + 1].min : Infinity;
          var hiBound = Math.min(nextMin, cur.min + barMins);
          if (fm >= cur.min && fm < hiBound) {
            addToBar(cur.idx, f);
            break;
          }
        }
      });
    } else {
      // 日线及以上：按 us_session（ADR-0010 归属交易日）与自然周期桶匹配，免疫段首/段末日期差异
      var bucketToIdx = {};
      for (var bi = 0; bi < bars.length; bi++) {
        var key = periodBucketKey(bars[bi] && bars[bi].date, view || "day");
        if (key) bucketToIdx[key] = bi;
      }
      fills.forEach(function (f) {
        var sess = f.us_session || f.date_et;
        if (!sess) return;
        var bk = periodBucketKey(sess, view || "day");
        if (bk && Object.prototype.hasOwnProperty.call(bucketToIdx, bk)) {
          addToBar(bucketToIdx[bk], f);
        }
      });
    }

    return Object.keys(byBarIdx)
      .map(function (k) { return byBarIdx[k]; })
      .sort(function (a, b) { return a.idx - b.idx; });
  }

  function orderKeyOf(o, idx) {
    if (!o) return "i_" + idx;
    var oid = Number(o.ib_order_id || 0);
    var pid = Number(o.perm_id || 0);
    if (o.draft_id && !o.manual) return "d_" + String(o.draft_id) + (oid > 0 ? ("_" + oid) : "");
    if (pid > 0) return "p_" + String(pid);
    if (oid > 0) return "o_" + String(oid);
    return "i_" + idx;
  }

  function extractStockOrders(symbol, source) {
    var target = normSym(symbol);
    if (!target || !source) return [];
    var raw = source.orders || source.open_orders || [];
    var out = [];
    (raw || []).forEach(function (o, idx) {
      if (!o || normSym(o.symbol) !== target) return;
      var sec = String(o.sec_type || "STK").trim().toUpperCase();
      if (sec !== "STK" || o.expiry || Number(o.strike || 0) > 0 || o.right) return;
      var st = String(o.status || "");
      if (st === "Cancelled" || st === "ApiCancelled" || st === "Filled" || st === "Inactive") return;
      var ot = String(o.order_type || "LMT").trim().toUpperCase();
      var lmt = Number(o.limit_price);
      var stp = Number(o.stop_price);
      var hasLmt = isFinite(lmt) && lmt > 0 && lmt < 1e9;
      var hasStp = isFinite(stp) && stp > 0 && stp < 1e9 && ot !== "MKT";
      var byStop = hasStp && (!hasLmt || ot.indexOf("STP") >= 0);  // 止损限价单画在触发价上，不画在限价上
      var px = byStop ? stp : (hasLmt ? lmt : NaN);
      if (!isFinite(px)) return;
      var priceField = byStop ? "stop" : "limit";
      var side = String(o.side || "").trim().toUpperCase();
      var isSell = side === "SELL" || side === "SLD";
      var isManual = !!o.manual;
      var allow = o.allowed_actions || {};
      var hasDraft = !!o.draft_id && !isManual;
      var isTwsZero = isManual && o.client_id != null && o.client_id !== "" && Number(o.client_id) === 0 && Number(o.perm_id || 0) > 0;
      var priceAmendable = !!AMENDABLE_TYPES[ot];
      var canCancel = isManual
        ? isTwsZero
        : (allow.can_cancel !== false && (hasDraft || Number(o.perm_id || 0) > 0 || Number(o.ib_order_id || 0) > 0));
      var canAmend = isManual
        ? (isTwsZero && priceAmendable)
        : (allow.can_amend !== false && priceAmendable && hasDraft);
      var totalQty = Number(o.qty || 0);
      var filledQty = Number(o.filled || 0);
      var remQty = Number(o.remaining || 0);
      if (!(totalQty > 0)) totalQty = filledQty + remQty;
      var prefix = ot.indexOf("STP") >= 0 ? "止损 " : (isSell ? "卖单 " : "买单 ");
      out.push({
        ordKey: orderKeyOf(o, idx),
        symbol: target,
        side: isSell ? "SELL" : "BUY",
        kind: isSell ? "sell" : "buy",
        price: px,
        priceField: priceField,
        limitPrice: hasLmt ? lmt : null,
        stopPrice: hasStp ? stp : null,
        orderType: ot,
        typeZh: typeZhShort(ot),
        tif: String(o.tif || "DAY").trim().toUpperCase(),
        outsideRth: !!o.outside_rth,
        qty: totalQty,
        filled: Math.max(0, filledQty),
        remaining: remQty > 0 ? remQty : Math.max(0, totalQty - filledQty),
        canAmend: canAmend,
        canCancel: canCancel,
        canAmendQty: o.can_amend_qty !== false,
        amendQtyBlockReason: String(o.amend_qty_block_reason || ""),
        ocaGroup: String(o.oca_group || ""),
        parentId: Number(o.parent_id || 0),
        legRole: String(o.leg_role || ""),
        childOrderIds: Array.isArray(o.child_order_ids) ? o.child_order_ids : [],
        isManual: isManual,
        draftId: hasDraft ? String(o.draft_id) : "",
        permId: Number(o.perm_id || 0),
        ibOrderId: Number(o.ib_order_id || 0),
        label: prefix + fmtPx(px),
        raw: o
      });
    });
    return out;
  }

  function ensureWrapChild(wrap, id, tag, cls) {
    if (!wrap || typeof document === "undefined") return null;
    var node = document.getElementById(id);
    if (!node) {
      node = document.createElement(tag || "div");
      node.id = id;
      if (cls) node.className = cls;
      wrap.appendChild(node);
    }
    return node;
  }

  function ensureLayers(el) {
    var wrap = (el && el.parentNode) || null;
    if (!wrap || typeof document === "undefined") return null;
    var ordLayer = ensureWrapChild(wrap, "c-ord-layer", "div", "c-ord-layer");
    var edgeTop = ensureWrapChild(wrap, "c-edge-top", "div", "c-edge-bar c-edge-top");
    var edgeBot = ensureWrapChild(wrap, "c-edge-bot", "div", "c-edge-bar c-edge-bot");
    var fillTip = ensureWrapChild(wrap, "c-fill-tip", "div", "c-fill-tip");
    if (fillTip && !fillTip._initHidden) { fillTip._initHidden = true; fillTip.hidden = true; }
    var dragWarn = ensureWrapChild(wrap, "c-drag-warn", "div", "c-drag-warn");
    if (dragWarn && !dragWarn._initHidden) { dragWarn._initHidden = true; dragWarn.hidden = true; }
    var autoYBtn = ensureWrapChild(wrap, "c-autoy-btn", "button", "c-autoy-btn");
    if (autoYBtn && !autoYBtn._initText) {
      autoYBtn._initText = true;
      autoYBtn.type = "button";
      autoYBtn.textContent = "自动纵轴 A";
      autoYBtn.title = "恢复纵轴自动适配 (或双击价格轴)";
      autoYBtn.hidden = true;
    }
    var xPlus = ensureWrapChild(wrap, "c-xhair-plus", "button", "c-xhair-plus");
    if (xPlus && !xPlus._initText) {
      xPlus._initText = true;
      xPlus.type = "button";
      xPlus.textContent = "+";
      xPlus.title = "在此价位新建限价委托";
      xPlus.hidden = true;
    }
    return {
      wrap: wrap,
      ordLayer: ordLayer,
      edgeTop: edgeTop,
      edgeBot: edgeBot,
      fillTip: fillTip,
      dragWarn: dragWarn,
      autoYBtn: autoYBtn,
      xPlus: xPlus
    };
  }

  function priceToCssY(price, m) {
    if (!m || !isFinite(price) || !isFinite(m.lo) || !isFinite(m.hi) || m.hi <= m.lo) return NaN;
    var sy = (root.StockDetail && root.StockDetail.priceToY)
      ? root.StockDetail.priceToY(price, m)
      : (m.topInset + Math.max(1, m.ph - m.topInset - m.botInset) * (1 - (price - m.lo) / (m.hi - m.lo)));
    return sy * m.scaleY;
  }

  function lastBarClose(el) {
    var arr = (el && el._fullBars && el._fullBars.length) ? el._fullBars : (el && el._bars);
    if (!arr || !arr.length) return NaN;
    for (var i = arr.length - 1; i >= 0; i--) {
      var c = Number(arr[i] && arr[i].close);
      if (isFinite(c) && c > 0) return c;
    }
    return NaN;
  }

  function crossingSpreadText(side, newPx, lastPx) {
    if (!isFinite(lastPx) || !(lastPx > 0) || !isFinite(newPx)) return "";
    if (side === "BUY" && newPx >= lastPx) {
      return "买单价格高于或等于现价 (" + fmtPx(lastPx) + ")，提交后可能立即穿盘口成交";
    }
    if (side === "SELL" && newPx <= lastPx) {
      return "卖单价格低于或等于现价 (" + fmtPx(lastPx) + ")，提交后可能立即穿盘口成交";
    }
    return "";
  }

  /* 同价同方向的合成一个标签，数量是现在生效的总数。能拖能撤的不合，免得分不清动的是哪张 */
  function mergeSamePrice(orders) {
    var groups = {}, out = [];
    shownOrders(orders).forEach(function (o) {
      var key = o.canAmend || o.canCancel ? o.ordKey : [o.side, o.orderType, fmtPx(o.price)].join("|");
      if (groups[key]) groups[key].push(o); else out.push(groups[key] = [o]);
    });
    return out.map(function (list) {
      if (list.length < 2) return list[0];
      var sum = function (k) { return list.reduce(function (n, o) { return n + o[k]; }, 0); };
      return Object.assign({}, list[0], { qty: sum("qty"), filled: sum("filled"), remaining: sum("remaining"), count: list.length, parentId: list.every(function (o) { return o.parentId; }) ? list[0].parentId : 0 });
    });
  }

  /* 等进场成交才生效的止盈止损不画，点中那张进场单（key）才露出来 */
  function parentOf(o, orders) {
    return o.parentId > 0 ? orders.filter(function (x) { return x.ibOrderId === o.parentId && !(x.filled > 0) && String(x.raw.client_id) === String(o.raw.client_id); })[0] : null;
  }
  function shownOrders(orders, key) {
    return orders.filter(function (o) { var p = parentOf(o, orders); return !p || p.ordKey === key; });
  }

  /* 图上的挂单线，和自动交易那张图同一种画法：标签靠右，止损灰、买绿、卖红 */
  function orderRefs(orders, key, drag) {
    var all = orders || [], out = [], open = shownOrders(all, key).filter(function (o) { return parentOf(o, all); });
    mergeSamePrice(all).concat(open).forEach(function (o) {
      var moving = drag && drag.active && drag.moved && drag.ordKey === o.ordKey, stop = o.orderType.indexOf("STP") >= 0 || o.orderType.indexOf("TRAIL") >= 0;
      var kind = stop ? "stop" : o.kind, name = stop ? "止损 " : (o.parentId ? "止盈 " : o.kind === "sell" ? "卖 " : "买 ") + fmtQty(o.qty) + " ";
      if (moving) out.push({ price: o.price, kind: kind, ghost: true });
      out.push({
        price: moving ? drag.previewPrice : o.price, kind: kind, label: name + fmtPx(o.price) + (moving ? " → " + fmtPx(drag.previewPrice) : ""),
        ordKey: o.ordKey, canAmend: o.canAmend, wait: open.indexOf(o) >= 0, on: o.ordKey === key
      });
    });
    return out.sort(function (a, b) { return b.price - a.price; });
  }

  /* 点中一张挂单后的小卡：什么单、多久有效、成交多少，改价和撤单都在这 */
  function orderCardHtml(o) {
    return "<span>" + esc(o.typeZh + " · " + o.tif + (o.outsideRth ? " 盘外" : "") + (o.count > 1 ? " · " + o.count + " 张" : "") + (o.filled > 0 ? " · 成交 " + fmtQty(o.filled) + "/" + fmtQty(o.qty) : "")) + "</span>" +
      (o.canAmend ? '<button type="button" data-ord-amend="' + esc(o.ordKey) + '">改</button>' : "") +
      (o.canCancel ? '<button type="button" data-ord-cancel="' + esc(o.ordKey) + '" aria-label="撤单">✕</button>' : "");
  }

  function renderOverlays(el, m, opts) {
    var layers = ensureLayers(el);
    if (!layers || !m) return;
    var showOrders = !!(opts && opts.showHoldings);
    var orders = showOrders && Array.isArray(el._stockOrders) ? mergeSamePrice(el._stockOrders) : [];

    if (layers.autoYBtn) {
      var manualY = !!(el._yRange || (typeof el._yScale === "number" && Math.abs(el._yScale - 1) > 0.005));
      layers.autoYBtn.hidden = !manualY;
    }

    if (!orders.length) {
      if (layers.ordLayer) layers.ordLayer.innerHTML = "";
      if (layers.edgeTop) layers.edgeTop.innerHTML = "";
      if (layers.edgeBot) layers.edgeBot.innerHTML = "";
      return;
    }

    var minY = m.topInset * m.scaleY;
    var maxY = Math.max(minY + 1, (m.ph - m.botInset) * m.scaleY);
    var topEdges = [], botEdges = [], sel = null, selY = 0;
    orders.forEach(function (o) {
      var cy = priceToCssY(o.price, m);
      if (!isFinite(cy)) return;
      if (o.price > m.hi || cy < minY) topEdges.push(o);
      else if (o.price < m.lo || cy > maxY) botEdges.push(o);
      else if (o.ordKey === el._ordSel) { sel = o; selY = cy; }
    });
    if (!sel && el._ordSel) {  // 点的是露出来的止盈止损
      sel = el._stockOrders.filter(function (o) { return o.ordKey === el._ordSel && parentOf(o, el._stockOrders); })[0] || null;
      selY = sel ? priceToCssY(sel.price, m) : 0;
    }
    if (layers.ordLayer) {
      var moving = el._ordDragState && el._ordDragState.active && el._ordDragState.moved;
      layers.ordLayer.innerHTML = !sel || moving || !(selY >= minY && selY <= maxY) ? "" :
        '<div class="c-ord-card" style="right:' + Math.max(0, Math.round(m.rect.width - (m.plotL + m.plotW) * m.scaleX) + 4) + "px;top:" + (selY + 42 > maxY ? selY - 40 : selY + 12).toFixed(1) + 'px">' + orderCardHtml(sel) + "</div>";
    }

    if (layers.edgeTop) {
      layers.edgeTop.innerHTML = topEdges.map(function (o) {
        return '<button type="button" class="c-edge-pill ' + (o.side === "SELL" ? "is-sell" : "is-buy") +
          '" data-edge-px="' + esc(String(o.price)) + '">▲ ' + esc((o.side === "SELL" ? "卖 " : "买 ") + fmtQty(o.qty) + " @ " + fmtPx(o.price)) + "</button>";
      }).join("");
    }

    if (layers.edgeBot) {
      layers.edgeBot.innerHTML = botEdges.map(function (o) {
        return '<button type="button" class="c-edge-pill ' + (o.side === "SELL" ? "is-sell" : "is-buy") +
          '" data-edge-px="' + esc(String(o.price)) + '">▼ ' + esc((o.side === "SELL" ? "卖 " : "买 ") + fmtQty(o.qty) + " @ " + fmtPx(o.price)) + "</button>";
      }).join("");
    }
  }

  function showFillTip(el, m, barIdx, sideTag, clientX, clientY) {
    var layers = ensureLayers(el);
    if (!layers || !layers.fillTip) return;
    var map = el._barFillMap;
    var entry = map && map[barIdx];
    if (!entry) { hideFillTip(el); return; }
    var bkt = sideTag === "SELL" ? entry.sell : (sideTag === "BUY" ? entry.buy : (entry.sell || entry.buy));
    if (!bkt) { hideFillTip(el); return; }
    var isSell = bkt.side === "SELL";
    var tip = layers.fillTip;
    tip.classList.toggle("is-sell", isSell);
    tip.classList.toggle("is-buy", !isSell);
    tip.innerHTML =
      '<div class="c-ft-hd">' +
        '<span class="c-ft-badge ' + (isSell ? "is-sell" : "is-buy") + '">' + (isSell ? "↓ 卖" : "↑ 买") + "</span>" +
        '<span class="c-ft-title">已成交' + (bkt.isExt ? " · 盘外" : "") + "</span>" +
      "</div>" +
      '<div class="c-ft-main num">数量 <b>' + esc(fmtQty(bkt.qty)) + '</b> · 均价 <b class="' + (isSell ? "down" : "up") + '">' + esc(fmtPx(bkt.avgPrice)) + "</b></div>" +
      '<div class="c-ft-sub num">' + esc(bkt.fillCount + " 笔 / " + bkt.orderCount + " 单" + (bkt.latestTime ? (" · 美东 " + bkt.latestTime) : "")) + "</div>";
    var mx = clientX - m.rect.left;
    var my = clientY - m.rect.top;
    var plotRight = (m.plotL + m.plotW) * m.scaleX;
    var plotLeft = m.plotL * m.scaleX;
    var maxY = Math.max(80, m.ph * m.scaleY);
    var left = Math.max(plotLeft + 8, Math.min(plotRight - 206, mx + 14));
    var top = my > 92 ? (my - 80) : (my + 16);
    tip.style.left = Math.round(left) + "px";
    tip.style.top = Math.round(Math.max(8, Math.min(maxY - 82, top))) + "px";
    tip.hidden = false;
  }

  function hideFillTip(el) {
    var tip = typeof document !== "undefined" ? document.getElementById("c-fill-tip") : null;
    if (tip) tip.hidden = true;
  }

  function barFillSummaryHtml(el, barIdx) {
    var entry = el && el._barFillMap && el._barFillMap[barIdx];
    if (!entry) return "";
    var chunks = [];
    ["buy", "sell"].forEach(function (k) {
      var b = entry[k];
      if (!b || !(b.qty > 0)) return;
      var cls = k === "sell" ? "down" : "up";
      var dir = k === "sell" ? "卖 " : "买 ";
      chunks.push('<span class="' + cls + '"><b>成交 ' + esc(dir + fmtQty(b.qty) + " @ 均 " + fmtPx(b.avgPrice)) +
        " (" + esc(b.fillCount + "笔/" + b.orderCount + "单") + ")</b></span>");
    });
    return chunks.join("");
  }

  function positionXhairPlus(el, m, my, cursorPx) {
    var layers = ensureLayers(el);
    if (!layers || !layers.xPlus) return;
    var btn = layers.xPlus;
    if (!m || !isFinite(my) || !isFinite(cursorPx) || !(cursorPx > 0)) {
      btn.hidden = true;
      return;
    }
    var plotRightPx = (m.plotL + m.plotW) * m.scaleX;
    btn.style.top = my.toFixed(1) + "px";
    btn.style.left = Math.max(2, Math.round(plotRightPx) - 24) + "px";
    btn.setAttribute("data-px", String(roundTick(cursorPx)));
    btn.hidden = false;
  }

  function hideXhairPlus() {
    var btn = typeof document !== "undefined" ? document.getElementById("c-xhair-plus") : null;
    if (btn) btn.hidden = true;
  }

  function dispatchOrderAmend(o, nextPrice) {
    if (!o || !root.OrderHub || !root.OrderHub.amendOrder) return;
    var hasDraft = !!o.draftId && !o.isManual;
    var payload = {
      draftId: hasDraft ? o.draftId : "",
      manual: !hasDraft,
      permId: Number(o.permId || o.ibOrderId || 0),
      symbol: o.symbol,
      side: o.side,
      qty: o.qty || o.remaining,
      totalQty: Number(o.qty || o.remaining || 0),
      filled: Number(o.filled || 0),
      remaining: Number(o.remaining || o.qty || 0),
      tif: o.tif || "",
      outsideRth: !!(o.outsideRth || o.outside_rth),
      canAmendQty: o.canAmendQty !== false && (!o.raw || o.raw.can_amend_qty !== false),
      amendQtyBlockReason: o.amendQtyBlockReason || (o.raw && o.raw.amend_qty_block_reason) || "",
      ocaGroup: o.ocaGroup || o.oca_group || (o.raw && o.raw.oca_group) || "",
      parentId: Number(o.parentId || o.parent_id || (o.raw && o.raw.parent_id) || 0),
      legRole: o.legRole || o.leg_role || (o.raw && o.raw.leg_role) || "",
      childOrderIds: o.childOrderIds || (o.raw && o.raw.child_order_ids) || [],
      orderType: o.orderType || "LMT",
      limitPrice: o.limitPrice,
      stopPrice: o.stopPrice,
      orderId: o.ibOrderId || "",
      secType: "STK",
      onDone: function () {
        if (root.OrderHub && root.OrderHub.refreshSnapshot) root.OrderHub.refreshSnapshot();
      }
    };
    if (nextPrice != null && isFinite(nextPrice) && nextPrice > 0) {
      if (o.priceField === "stop") payload.nextStopPrice = nextPrice;
      else payload.nextLimitPrice = nextPrice;
    }
    root.OrderHub.amendOrder(payload);
  }

  function dispatchOrderCancel(o) {
    if (!o || !root.OrderHub || !root.OrderHub.cancelOrder) return;
    var hasDraft = !!o.draftId && !o.isManual;
    root.OrderHub.cancelOrder({
      draftId: hasDraft ? o.draftId : "",
      manual: !hasDraft,
      permId: Number(o.permId || o.ibOrderId || 0),
      symbol: o.symbol,
      side: o.side,
      qty: o.qty || o.remaining,
      totalQty: Number(o.qty || o.remaining || 0),
      filled: Number(o.filled || 0),
      remaining: Number(o.remaining || o.qty || 0),
      tif: o.tif || "",
      outsideRth: !!(o.outsideRth || o.outside_rth),
      canAmendQty: o.canAmendQty !== false && (!o.raw || o.raw.can_amend_qty !== false),
      amendQtyBlockReason: o.amendQtyBlockReason || (o.raw && o.raw.amend_qty_block_reason) || "",
      ocaGroup: o.ocaGroup || o.oca_group || (o.raw && o.raw.oca_group) || "",
      parentId: Number(o.parentId || o.parent_id || (o.raw && o.raw.parent_id) || 0),
      legRole: o.legRole || o.leg_role || (o.raw && o.raw.leg_role) || "",
      childOrderIds: o.childOrderIds || (o.raw && o.raw.child_order_ids) || [],
      orderType: o.orderType || "LMT",
      limitPrice: o.limitPrice,
      orderId: o.ibOrderId || o.permId || "",
      onDone: function () {
        if (root.OrderHub && root.OrderHub.refreshSnapshot) root.OrderHub.refreshSnapshot();
      }
    });
  }

  function bindOverlayEvents(el, callbacks) {
    var layers = ensureLayers(el);
    if (!layers || layers.wrap._tradingBound) return;
    layers.wrap._tradingBound = true;

    function findLiveOrder(ordKey) {
      var list = el._stockOrders || [];
      for (var i = 0; i < list.length; i++) {
        if (list[i] && list[i].ordKey === ordKey) return list[i];
      }
      return null;
    }

    function cancelOrderDrag() {
      if (!el._ordDragState && !el._ordSel) return false;
      el._ordDragState = el._ordSel = null;
      if (layers.dragWarn) layers.dragWarn.hidden = true;
      if (callbacks && callbacks.redraw) callbacks.redraw();
      return true;
    }

    if (layers.autoYBtn) {
      layers.autoYBtn.addEventListener("click", function (ev) {
        if (ev.stopPropagation) ev.stopPropagation();
        if (callbacks && callbacks.resetY) callbacks.resetY();
      });
    }

    function onEdgeClick(ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest("[data-edge-px]") : null;
      if (!btn) return;
      if (ev.stopPropagation) ev.stopPropagation();
      var px = Number(btn.getAttribute("data-edge-px"));
      if (isFinite(px) && px > 0 && callbacks && callbacks.centerOnPrice) callbacks.centerOnPrice(px);
    }
    if (layers.edgeTop) layers.edgeTop.addEventListener("click", onEdgeClick);
    if (layers.edgeBot) layers.edgeBot.addEventListener("click", onEdgeClick);

    if (layers.xPlus) {
      layers.xPlus.addEventListener("mousedown", function (ev) {
        if (ev.stopPropagation) ev.stopPropagation();
      });
      layers.xPlus.addEventListener("click", function (ev) {
        if (ev.stopPropagation) ev.stopPropagation();
        var px = Number(layers.xPlus.getAttribute("data-px"));
        if (!(px > 0) || !el._symbol || !root.OrderHub || !root.OrderHub.openTicket) return;
        var lastPx = lastBarClose(el);
        var act = (isFinite(lastPx) && px >= lastPx) ? "sell" : "buy";
        root.OrderHub.openTicket({
          symbol: el._symbol,
          secType: "STK",
          action: act,
          limitPrice: roundTick(px)
        });
      });
    }

    if (layers.ordLayer) {
      var onDown = function (ev) {
        var cancelBtn = ev.target && ev.target.closest ? ev.target.closest("[data-ord-cancel]") : null;
        if (cancelBtn) {
          if (ev.stopPropagation) ev.stopPropagation();
          if (ev.preventDefault) ev.preventDefault();
          var cKey = cancelBtn.getAttribute("data-ord-cancel");
          var ordC = findLiveOrder(cKey);
          if (ordC && ordC.canCancel) dispatchOrderCancel(ordC);
          return;
        }
        var amendBtn = ev.target && ev.target.closest ? ev.target.closest("[data-ord-amend]") : null;
        if (amendBtn) {
          if (ev.stopPropagation) ev.stopPropagation();
          var ordA = findLiveOrder(amendBtn.getAttribute("data-ord-amend"));
          if (ordA && ordA.canAmend) dispatchOrderAmend(ordA, null);
          return;
        }
        var pill = ev.target && ev.target.closest ? ev.target.closest("[data-ord-key]") : null;
        if (!pill || (ev.button != null && ev.button !== 0)) return;
        if (ev.stopPropagation) ev.stopPropagation();
        if (ev.preventDefault) ev.preventDefault();
        var oKey = pill.getAttribute("data-ord-key");
        var ord = findLiveOrder(oKey);
        if (!ord) return;
        if (!ord.canAmend) { el._ordSel = el._ordSel === oKey ? null : oKey; if (callbacks && callbacks.redraw) callbacks.redraw(); return; }
        var m = callbacks && callbacks.readMetrics ? callbacks.readMetrics() : null;
        if (!m) return;
        el._ordDragState = {
          active: true,
          ordKey: oKey,
          symbol: el._symbol,
          order: ord,
          y0: ev.clientY,
          origPrice: ord.price,
          origCssY: priceToCssY(ord.price, m),
          previewPrice: ord.price,
          moved: false
        };
      };
      layers.ordLayer.addEventListener("mousedown", onDown);
      el.addEventListener("mousedown", function (ev) {  // 抢在平移前面：点标签是选单、拖标签是改价，点空白收起小卡
        if (ev.target && ev.target.closest && ev.target.closest("[data-ord-key]")) onDown(ev);
        else if (el._ordSel) { el._ordSel = null; if (callbacks && callbacks.redraw) callbacks.redraw(); }
      }, true);
    }

    if (typeof window !== "undefined" && window.addEventListener) {
      window.addEventListener("mousemove", function (ev) {
        var ds = el._ordDragState;
        if (!ds || !ds.active) return;
        var dy = ev.clientY - ds.y0;
        if (!ds.moved && Math.abs(dy) > 3) ds.moved = true;
        if (!ds.moved) return;
        var m = callbacks && callbacks.readMetrics ? callbacks.readMetrics() : null;
        if (!m) return;
        var minCssY = m.topInset * m.scaleY;
        var maxCssY = Math.max(minCssY + 1, (m.ph - m.botInset) * m.scaleY);
        // 严格从真实委托价对应的 Y 坐标 + 鼠标位移计算目标新价（不受视觉防重叠偏移影响）
        var nextCssY = Math.max(minCssY, Math.min(maxCssY, ds.origCssY + dy));
        var nextSy = nextCssY / Math.max(0.001, m.scaleY);
        var nextPx = roundTick(callbacks.svgToPrice(nextSy, m));
        if (!(nextPx > 0)) return;
        ds.previewPrice = nextPx;
        if (layers.dragWarn) {
          var warnTxt = crossingSpreadText(ds.order.side, nextPx, lastBarClose(el));
          if (warnTxt) {
            layers.dragWarn.textContent = "⚠ " + warnTxt;
            layers.dragWarn.hidden = false;
          } else {
            layers.dragWarn.hidden = true;
          }
        }
        if (callbacks && callbacks.scheduleRedraw) callbacks.scheduleRedraw();
      });

      window.addEventListener("mouseup", function () {
        var ds = el._ordDragState;
        if (!ds || !ds.active) return;
        el._ordDragState = null;
        if (layers.dragWarn) layers.dragWarn.hidden = true;
        // 安全校验：拖拽期间若标的切换或目标委托已撤/已成消失，丢弃预览且零改单请求
        var stillLive = ds.symbol === el._symbol ? findLiveOrder(ds.ordKey) : null;
        if (!ds.moved) el._ordSel = el._ordSel === ds.ordKey ? null : ds.ordKey;
        if (callbacks && callbacks.redraw) callbacks.redraw();
        if (ds.moved && stillLive && stillLive.canAmend) dispatchOrderAmend(stillLive, ds.previewPrice);
      });
    }

    el._cancelOrderDrag = cancelOrderDrag;
  }

  function maxRightPadFor(visSlots) {
    return Math.max(24, Math.round((visSlots || 0) * 0.65));
  }

  function computeShiftedYRange(lo0, hi0, dyPx, m) {
    var spanYPx = Math.max(1, (m.ph - m.topInset - m.botInset) * Math.max(0.001, m.scaleY));
    if (m.log && lo0 > 0 && hi0 > lo0) {
      var lLo0 = Math.log(lo0), lHi0 = Math.log(hi0);
      var lSpan = lHi0 - lLo0;
      var dLog = (dyPx / spanYPx) * lSpan;
      var nLLo = Math.max(Math.log(0.0001), Math.min(Math.log(1e9) - lSpan, lLo0 + dLog));
      return { lo: Math.exp(nLLo), hi: Math.exp(nLLo + lSpan) };
    }
    var dPrice = (dyPx / spanYPx) * (hi0 - lo0);
    var nextLo = lo0 + dPrice, nextHi = hi0 + dPrice;
    if (nextLo < 0.0001) { var sh = 0.0001 - nextLo; nextLo += sh; nextHi += sh; }
    return { lo: nextLo, hi: nextHi };
  }

  function clearOverlays() {
    if (typeof document === "undefined") return;
    ["c-ord-layer", "c-edge-top", "c-edge-bot"].forEach(function (id) {
      var n = document.getElementById(id);
      if (n) n.innerHTML = "";
    });
    ["c-autoy-btn", "c-drag-warn", "c-fill-tip", "c-xhair-plus"].forEach(function (id) {
      var n = document.getElementById(id);
      if (n) n.hidden = true;
    });
  }

  function scaleYRange(lo0, hi0, factor, useLog) {
    if (!isFinite(lo0) || !isFinite(hi0) || hi0 <= lo0 || !(factor > 0)) return null;
    if (useLog && lo0 > 0) {
      var lMid = (Math.log(lo0) + Math.log(hi0)) / 2;
      var lHalf = Math.max(0.002, Math.min(4, ((Math.log(hi0) - Math.log(lo0)) / 2) / factor));
      return { lo: Math.exp(lMid - lHalf), hi: Math.exp(lMid + lHalf) };
    }
    var mid = (lo0 + hi0) / 2;
    var half = Math.max(0.01, ((hi0 - lo0) / 2) / factor);
    return { lo: Math.max(0.0001, mid - half), hi: mid + half };
  }

  function centerYRange(m, targetPx) {
    if (!m || !isFinite(m.lo) || !isFinite(m.hi) || m.hi <= m.lo || !(targetPx > 0)) return null;
    if (m.log && m.lo > 0) {
      var lHalf = Math.max(0.01, (Math.log(m.hi) - Math.log(m.lo)) / 2);
      return { lo: Math.exp(Math.log(targetPx) - lHalf), hi: Math.exp(Math.log(targetPx) + lHalf) };
    }
    var half = Math.max(0.1, (m.hi - m.lo) / 2);
    return { lo: Math.max(0.0001, targetPx - half), hi: targetPx + half };
  }

  function renderBarFillsSvg(parts, barFills, bars, ctx) {
    if (!Array.isArray(barFills) || !barFills.length) return;
    var n = bars.length, ends = {}, picking = ctx.pick != null;  // 同一对的进和出（link 相同）连一条虚线，画在箭头下面，赚绿亏红
    var tone = function (on) { return !picking ? "" : on ? " is-on" : " is-dim"; };  // 点了哪一笔：那一对突出，其余变淡
    barFills.forEach(function (entry) {
      (entry.links || []).forEach(function (l) {
        var x = ctx.xAt(entry.idx), y = ctx.yPrice(l.price), from = ends[l.id];
        if (!isFinite(x) || !isFinite(y) || x < ctx.plotL || x > ctx.plotR) return;
        if (!from) ends[l.id] = [x, y];
        else parts.push('<line class="sd-fill-link' + (l.net > 0 ? " is-up" : l.net < 0 ? " is-down" : "") + tone(l.id === ctx.pick) + '" x1="' + from[0].toFixed(1) + '" y1="' + from[1].toFixed(1) + '" x2="' + x.toFixed(1) + '" y2="' + y.toFixed(1) + '"/>');
      });
    });
    barFills.forEach(function (entry) {
      if (!entry || entry.idx == null || entry.idx < 0 || entry.idx >= n) return;
      var barObj = bars[entry.idx];
      if (!barObj) return;
      var fx = ctx.xAt(entry.idx);
      if (!isFinite(fx) || fx < ctx.plotL + 4 || fx > ctx.plotR - 4) return;
      ["buy", "sell"].forEach(function (sideKey) {
        var bkt = entry[sideKey];
        if (!bkt || !(bkt.qty > 0)) return;
        var isSell = sideKey === "sell", lit = tone((bkt.links || []).indexOf(ctx.pick) >= 0);
        var bClose = Number(barObj.close);
        var bHigh = barObj.high != null && isFinite(Number(barObj.high)) ? Number(barObj.high) : bClose;
        var bLow = barObj.low != null && isFinite(Number(barObj.low)) ? Number(barObj.low) : bClose;
        var avgP = bkt.avgPrice != null && isFinite(Number(bkt.avgPrice)) ? Number(bkt.avgPrice) : bClose;
        if (!isFinite(avgP)) return;
        var extPx = isSell ? Math.max(bHigh, bClose, avgP) : Math.min(bLow, bClose, avgP);
        var extY = ctx.yPrice(extPx);
        var fillY = ctx.yPrice(avgP);
        if (!isFinite(extY) || extY < ctx.topInset - 20 || extY > ctx.PH - ctx.botInset + 20) return;
        var col = isSell ? "#DC2626" : "#059669";
        var sideTag = isSell ? "SELL" : "BUY";
        var dotSvg = (isFinite(fillY) && fillY >= ctx.topInset && fillY <= ctx.PH - ctx.botInset)
          ? '<circle class="sd-fill-dot" cx="' + fx.toFixed(1) + '" cy="' + fillY.toFixed(1) + '" r="3.4" fill="' + col + '" stroke="#FFFFFF" stroke-width="2"/>'
          : "";
        if (isSell) {
          var tipY = Math.max(ctx.topInset + 16, Math.min(ctx.PH - ctx.botInset - 8, extY - 10));
          var headY = tipY - 6.5, topY = headY - 6.5;
          var gSvg = (dotSvg && fillY - tipY > 3)
            ? '<line x1="' + fx.toFixed(1) + '" y1="' + (tipY + 1).toFixed(1) + '" x2="' + fx.toFixed(1) + '" y2="' + (fillY - 3).toFixed(1) + '" stroke="' + col + '" stroke-width="1" stroke-dasharray="2 2" opacity="0.65"/>' : "";
          var sPath = "M" + (fx - 1.9).toFixed(1) + " " + topY.toFixed(1) + " H" + (fx + 1.9).toFixed(1) + " V" + headY.toFixed(1) + " H" + (fx + 5.6).toFixed(1) + " L" + fx.toFixed(1) + " " + tipY.toFixed(1) + " L" + (fx - 5.6).toFixed(1) + " " + headY.toFixed(1) + " H" + (fx - 1.9).toFixed(1) + " Z";
          parts.push('<g class="sd-fill-mk sd-fill-sell' + lit + '" data-fill-bar="' + entry.idx + '" data-fill-side="' + sideTag + '">' + gSvg + dotSvg +
            '<path class="sd-fill-arrow" d="' + sPath + '" fill="' + col + '" stroke="#FFFFFF" stroke-width="2.5" stroke-linejoin="round" style="paint-order:stroke fill;"/>' +
            '<rect x="' + (fx - 11).toFixed(1) + '" y="' + (topY - 3).toFixed(1) + '" width="22" height="' + Math.max(24, (isFinite(fillY) ? (fillY - topY) + 8 : 24)).toFixed(1) + '" fill="transparent"/></g>');
        } else {
          var bTipY = Math.min(ctx.PH - ctx.botInset - 16, Math.max(ctx.topInset + 8, extY + 10));
          var bHeadY = bTipY + 6.5, bBotY = bHeadY + 6.5;
          var bgSvg = (dotSvg && bTipY - fillY > 3)
            ? '<line x1="' + fx.toFixed(1) + '" y1="' + (fillY + 3).toFixed(1) + '" x2="' + fx.toFixed(1) + '" y2="' + (bTipY - 1).toFixed(1) + '" stroke="' + col + '" stroke-width="1" stroke-dasharray="2 2" opacity="0.65"/>' : "";
          var bPath = "M" + (fx - 1.9).toFixed(1) + " " + bBotY.toFixed(1) + " H" + (fx + 1.9).toFixed(1) + " V" + bHeadY.toFixed(1) + " H" + (fx + 5.6).toFixed(1) + " L" + fx.toFixed(1) + " " + bTipY.toFixed(1) + " L" + (fx - 5.6).toFixed(1) + " " + bHeadY.toFixed(1) + " H" + (fx - 1.9).toFixed(1) + " Z";
          var hitT = Math.min(isFinite(fillY) ? fillY - 5 : bTipY - 3, bTipY - 3);
          parts.push('<g class="sd-fill-mk sd-fill-buy' + lit + '" data-fill-bar="' + entry.idx + '" data-fill-side="' + sideTag + '">' + bgSvg + dotSvg +
            '<path class="sd-fill-arrow" d="' + bPath + '" fill="' + col + '" stroke="#FFFFFF" stroke-width="2.5" stroke-linejoin="round" style="paint-order:stroke fill;"/>' +
            '<rect x="' + (fx - 11).toFixed(1) + '" y="' + hitT.toFixed(1) + '" width="22" height="' + Math.max(24, (bBotY - hitT) + 6).toFixed(1) + '" fill="transparent"/></g>');
        }
      });
    });
  }

  var ALERT_STORAGE_KEY = "desk.priceAlerts";

  function loadAllAlerts() {
    try {
      var raw = JSON.parse(localStorage.getItem(ALERT_STORAGE_KEY) || "{}");
      return raw && typeof raw === "object" ? raw : {};
    } catch (_e) { return {}; }
  }

  function saveAllAlerts(map) {
    try { localStorage.setItem(ALERT_STORAGE_KEY, JSON.stringify(map || {})); } catch (_e) {}
  }

  function getSymbolAlerts(symbol) {
    var sym = normSym(symbol);
    if (!sym) return [];
    var all = loadAllAlerts();
    return Array.isArray(all[sym]) ? all[sym].filter(function (a) { return a && isFinite(Number(a.price)) && Number(a.price) > 0; }) : [];
  }

  function addSymbolAlert(symbol, price, refLast) {
    var sym = normSym(symbol), px = Number(price);
    if (!sym || !isFinite(px) || px <= 0) return [];
    var all = loadAllAlerts(), list = Array.isArray(all[sym]) ? all[sym].slice() : [];
    var dir = isFinite(Number(refLast)) && Number(refLast) > 0 ? (px >= Number(refLast) ? "above" : "below") : "above";
    list.push({ id: "pa_" + Date.now() + "_" + Math.floor(Math.random() * 1000), price: Math.round(px * 100) / 100, dir: dir, armed: true });
    all[sym] = list.slice(-12);
    saveAllAlerts(all);
    return all[sym];
  }

  function removeSymbolAlert(symbol, alertId) {
    var sym = normSym(symbol);
    if (!sym) return [];
    var all = loadAllAlerts();
    var list = (Array.isArray(all[sym]) ? all[sym] : []).filter(function (a) { return a && a.id !== alertId; });
    if (list.length) all[sym] = list; else delete all[sym];
    saveAllAlerts(all);
    return list;
  }

  function checkPriceAlerts(quotesMap) {
    if (!quotesMap || typeof quotesMap !== "object") return 0;
    var all = loadAllAlerts(), changed = false, fired = 0;
    Object.keys(all).forEach(function (sym) {
      var q = quotesMap[sym], last = q && q.last != null ? Number(q.last) : NaN;
      if (!isFinite(last) || last <= 0 || !Array.isArray(all[sym])) return;
      all[sym].forEach(function (a) {
        if (!a || !a.armed) return;
        var target = Number(a.price);
        if (a.dir === "below" ? last <= target : last >= target) {
          a.armed = false; changed = true; fired += 1;
          if (root.DeskCore && root.DeskCore.toast) root.DeskCore.toast("价格预警触发：" + sym + " 触及 " + fmtPx(target) + "（现价 " + fmtPx(last) + "）", "info");
        }
      });
    });
    if (changed) saveAllAlerts(all);
    return fired;
  }

  function openAlertPopover(ctBtn, chartEl, sym, onRedraw) {
    var aSym = normSym(sym);
    if (!aSym || typeof document === "undefined") return null;
    var oldPop = document.getElementById("ch-alert-pop");
    if (oldPop) { oldPop.remove(); return null; }
    var lastBar = chartEl && chartEl._bars && chartEl._bars.length ? chartEl._bars[chartEl._bars.length - 1] : null;
    var curPx = lastBar && lastBar.close != null ? Number(lastBar.close) : 0;
    var pop = document.createElement("div");
    pop.id = "ch-alert-pop";
    pop.className = "ch-alert-pop";
    var paint = function () {
      var items = getSymbolAlerts(aSym);
      var rowsHtml = items.length
        ? items.map(function (it) { return '<div class="ch-alert-row"><span class="num">' + esc(fmtPx(it.price)) + (it.armed ? "" : "（已触发）") + '</span><button type="button" class="btn" data-alert-rm="' + esc(it.id) + '">删除</button></div>'; }).join("")
        : '<div class="ch-alert-row">暂无预警线</div>';
      pop.innerHTML = '<div class="ch-alert-form"><input type="number" step="0.01" data-alert-px value="' + (curPx > 0 ? esc(fmtPx(curPx)) : "") + '" placeholder="预警价"><button type="button" class="btn on" data-alert-add="1">添加</button></div>' + rowsHtml;
    };
    paint();
    var rect = ctBtn && ctBtn.getBoundingClientRect ? ctBtn.getBoundingClientRect() : { left: 100, bottom: 80 };
    pop.style.left = Math.max(8, Math.round(rect.left)) + "px";
    pop.style.top = Math.round(rect.bottom + 4) + "px";
    pop.addEventListener("click", function (pev) {
      pev.stopPropagation();
      if (pev.target && pev.target.closest && pev.target.closest("[data-alert-add]")) {
        var inp = pop.querySelector("[data-alert-px]"), pv = inp ? Number(inp.value) : NaN;
        if (isFinite(pv) && pv > 0) { addSymbolAlert(aSym, pv, curPx); paint(); if (onRedraw) onRedraw(); }
        return;
      }
      var rmBtn = pev.target && pev.target.closest ? pev.target.closest("[data-alert-rm]") : null;
      if (rmBtn) { removeSymbolAlert(aSym, rmBtn.getAttribute("data-alert-rm")); paint(); if (onRedraw) onRedraw(); }
    });
    document.body.appendChild(pop);
    return pop;
  }

  root.DeskChartTrading = {
    esc: esc,
    roundTick: roundTick,
    getSymbolAlerts: getSymbolAlerts,
    addSymbolAlert: addSymbolAlert,
    removeSymbolAlert: removeSymbolAlert,
    checkPriceAlerts: checkPriceAlerts,
    openAlertPopover: openAlertPopover,
    maxRightPadFor: maxRightPadFor,
    computeShiftedYRange: computeShiftedYRange,
    clearOverlays: clearOverlays,
    scaleYRange: scaleYRange,
    centerYRange: centerYRange,
    renderBarFillsSvg: renderBarFillsSvg,
    splitExecId: splitExecId,
    extractStockFills: extractStockFills,
    matchFillsToBars: matchFillsToBars,
    extractStockOrders: extractStockOrders,
    ensureLayers: ensureLayers,
    renderOverlays: renderOverlays,
    mergeSamePrice: mergeSamePrice,
    orderRefs: orderRefs,
    showFillTip: showFillTip,
    hideFillTip: hideFillTip,
    barFillSummaryHtml: barFillSummaryHtml,
    positionXhairPlus: positionXhairPlus,
    hideXhairPlus: hideXhairPlus,
    bindOverlayEvents: bindOverlayEvents
  };
})(typeof window !== "undefined" ? window : globalThis);
