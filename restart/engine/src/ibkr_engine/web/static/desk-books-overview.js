/* 持仓页顶部「组合概览 + 仓位分布条」（从 desk-books-orders.js 抽离，挂于 window.DeskBooksOverview）。 */
(function () {
  "use strict";

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) {
      return window.DeskCore.esc(value);
    }
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  var ALLOC_COLORS = ["#2563eb", "#0891b2", "#7c3aed", "#d97706", "#059669", "#64748b", "#94a3b8"];

  function ovMoneyHtml(v, isSigned) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtTruncMoneyHtml) {
      return window.DeskCore.fmtTruncMoneyHtml(v, { trunc: true, signed: !!isSigned, currency: "$", minusChar: "−", tipPrefix: "精确值 " });
    }
    if (v == null || v === "" || !isFinite(Number(v))) return "--";
    var clean = Math.round(Number(v) * 1e8) / 1e8;
    if (Math.abs(clean - Math.round(clean)) < 1e-6) clean = Math.round(clean);
    var absE = Math.abs(clean).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    var exact = clean < 0 ? "−$" + absE : (isSigned && clean > 0 ? "+$" + absE : "$" + absE);
    var t = clean < 0 ? Math.ceil(clean) : Math.floor(clean);
    var shown = t === 0 ? "$0" : (t < 0 ? "−$" : (isSigned && t > 0 ? "+$" : "$")) + Math.abs(t).toLocaleString("en-US");
    return Math.abs(clean - t) >= 1e-6 ? '<span class="trunc-num" data-tip="精确值 ' + esc(exact) + '">' + esc(shown) + "</span>" : esc(shown);
  }

  function ovFmtPct(v) {
    if (v == null || v === "" || !isFinite(Number(v))) return "--";
    var n = Number(v) * 100;
    return (n > 0 ? "+" : (n < 0 ? "−" : "")) + Math.abs(n).toFixed(2) + "%";
  }

  function ovCls(v) {
    if (v == null || v === "" || !isFinite(Number(v))) return "";
    var n = Number(v);
    if (Math.abs(n) < 1e-9) return "";
    return n > 0 ? "up" : "down";
  }

  function renderAllocPie(rows, nlv, cleanSymbolFn) {
    var nav = Number(nlv);
    if (!isFinite(nav) || nav <= 0) return "";
    var bySym = {};
    (rows || []).forEach(function (r) {
      if (!r || r.is_total) return;
      var mv = Math.abs(Number(r.market_value) || 0);
      if (mv <= 0) return;
      var sym = (cleanSymbolFn && cleanSymbolFn(r.symbol)) || r.symbol || "其他";
      bySym[sym] = (bySym[sym] || 0) + mv;
    });
    var items = Object.keys(bySym).map(function (sym) {
      return { label: sym, pct: (bySym[sym] / nav) * 100 };
    }).sort(function (a, b) { return b.pct - a.pct; });
    if (!items.length) return "";

    var top = items.slice(0, 5);
    var restPct = items.slice(5).reduce(function (acc, it) { return acc + it.pct; }, 0);
    if (restPct > 0.05) top.push({ label: "其他持仓", pct: restPct });
    var totalPosPct = top.reduce(function (acc, it) { return acc + it.pct; }, 0);
    if (totalPosPct < 99.5) top.push({ label: "现金/余量", pct: Math.max(0, 100 - totalPosPct), cash: true });
    var norm = top.reduce(function (acc, it) { return acc + it.pct; }, 0) || 100;

    if (!window.DeskUI || !window.DeskUI.pie) return "";
    return '<div class="pos-ov-pie">' + window.DeskUI.pie(top.map(function (it, idx) {
      return { label: it.label, pct: (it.pct / norm) * 100, text: it.pct.toFixed(1) + "%", color: it.cash ? "var(--c-head-line)" : ALLOC_COLORS[idx % (ALLOC_COLORS.length - 1)] };
    })) + "</div>";
  }

  /* 每日净值，半小时取一次，取到再重画 */
  var navDays = [], navFlows = [], navAt = 0;
  function loadNav(onReady) {
    if (typeof fetch !== "function" || Date.now() - navAt < 1800000) return;
    navAt = Date.now();
    fetch("/api/nav-history", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (d) {
      navDays = (d && d.days) || [];
      navFlows = (d && d.flows) || [];
      if (navDays.length && onReady) onReady();
    }).catch(function () {});
  }

  function navSpark(nowNav) {
    var now = Number(nowNav);
    if (!navDays.length || !(now > 0) || !window.DeskUI || !window.DeskUI.spark) return "";
    var vals = navDays.map(function (d) { return Number(d[1]); }).concat(now);
    var money = function (v) { return "$" + Math.round(v).toLocaleString("en-US"); };
    return window.DeskUI.spark(vals, "净值走势，" + navDays[0][0] + " 到现在；最低 " + money(Math.min.apply(null, vals)) + "，最高 " + money(Math.max.apply(null, vals)) +
      navFlows.map(function (f) { return "；" + f[0].slice(5) + (f[1] > 0 ? " 入金 " : " 出金 ") + money(Math.abs(f[1])); }).join(""),
      navFlows.map(function (f) { var i = navDays.findIndex(function (d) { return d[0] >= f[0]; }); return i < 0 ? navDays.length : i; }));
  }

  function renderOverview(ctx) {
    var box = ctx && ctx.box;
    if (!box) return;
    if (ctx.openId !== "positions") {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    if (!ctx.ovCollapsed) loadNav(ctx.onNav);
    var p = ctx.pnl || {};
    var rawPos = ctx.rawPos || [];
    var hideLocked = ctx.hideLocked !== false;
    var isLocked = ctx.isLockedStock || function () { return false; };
    var cleanSym = ctx.cleanSymbol || function (s) { return String(s || ""); };
    var gT = ctx.gT || function (_k, fb) { return fb; };
    var lockedRows = hideLocked ? rawPos.filter(function (r) { return isLocked(r); }) : [];
    var allPos = rawPos.filter(function (r) { return r && !r.is_total && !(hideLocked && isLocked(r)); });
    var posCount = allPos.length;
    var usd = ctx.usdAmount || function (_r, v) { return v; };
    var priced = allPos.filter(function (r) { return r.market_value != null && isFinite(Number(r.market_value)) && usd(r, 1) != null; });
    // 卖空记负数，和表里「合计」的市值一致；有一笔没价格就不给总数
    var posVal = priced.length === posCount ? ovMoneyHtml(priced.reduce(function (acc, r) { return acc + usd(r, Number(r.market_value)); }, 0), false) : "--";
    var lockedUnreal = lockedRows.reduce(function (acc, r) { return acc + (usd(r, Number(r.unrealized_pnl) || 0) || 0); }, 0);
    var adjUnreal = (p.unrealized != null && isFinite(Number(p.unrealized))) ? (Number(p.unrealized) - lockedUnreal) : p.unrealized;
    var nav = ovMoneyHtml(p.net_liquidation, false);
    var daily = ovMoneyHtml(p.daily, true);
    var dpct = ovFmtPct(p.daily_pct);
    var dCls = ovCls(p.daily);
    var unreal = ovMoneyHtml(adjUnreal, true);
    var uCls = ovCls(adjUnreal);
    var countTip = lockedRows.length ? ' title="已隐藏未解禁：' + esc(lockedRows.map(function (r) { return cleanSym(r.symbol); }).join("、")) + '"' : "";
    var real = ovMoneyHtml(p.realized, true);
    var rCls = ovCls(p.realized);
    var liq = ovMoneyHtml(p.excess_liquidity, false);
    var initM = ovMoneyHtml(p.init_margin, false);
    var maintM = ovMoneyHtml(p.maint_margin, false);
    var cush = (p.cushion != null && isFinite(Number(p.cushion))) ? (Number(p.cushion) * 100).toFixed(0) + "%" : "--";
    var warn = ctx.cushionWarn > 0 ? ctx.cushionWarn * 100 : 5;
    var cushBar = cush !== "--" && window.DeskUI && window.DeskUI.levelBar ? window.DeskUI.levelBar(Number(p.cushion) * 100, warn, "低于 " + warn + "% 会提醒，到 0 被强制平仓") : "";
    var asof = p.account_asof ? "更新 " + esc(p.account_asof) : "";

    var nextHtml;
    if (ctx.ovCollapsed) {
      box.classList.add("is-collapsed");
      nextHtml =
        '<div class="pos-ov-mini num">' +
          '<span class="pos-ov-mitem"><span class="pos-ov-k">净值</span><b>' + nav + "</b></span>" +
          '<span class="pos-ov-sep">·</span>' +
          '<span class="pos-ov-mitem"><span class="pos-ov-k">持仓市值</span><b>' + posVal + "</b></span>" +
          '<span class="pos-ov-sep">·</span>' +
          '<span class="pos-ov-mitem" data-ov-k="daily"><span class="pos-ov-k">当日盈亏</span><b class="' + dCls + '">' + daily + " (" + esc(dpct) + ")</b></span>" +
          '<span class="pos-ov-sep">·</span>' +
          '<span class="pos-ov-mitem"><span class="pos-ov-k">未实现</span><b class="' + uCls + '">' + unreal + "</b></span>" +
          '<span class="pos-ov-sep">·</span>' +
          '<span class="pos-ov-mitem"><span class="pos-ov-k">已实现</span><b class="' + rCls + '">' + real + "</b></span>" +
          '<span class="pos-ov-sep">·</span>' +
          '<span class="pos-ov-mitem"><span class="pos-ov-k" data-tip="账户里比维持保证金多出来的钱，盈透叫超额流动性；到 0 会被强制平仓">' + esc(gT("account.excess_liquidity", "距强平", true)) + "</span><b>" + liq + " (" + esc(cush) + ")</b></span>" +
          '<button type="button" class="pos-ov-tgl" data-pos-ov-toggle>展开 ▾</button>' +
        "</div>";
    } else {
      box.classList.remove("is-collapsed");
      nextHtml =
        '<div class="pos-ov-head">' +
          '<span class="pos-ov-ttl">组合概览</span>' +
          '<span class="pos-ov-hr">' +
            (asof ? '<span class="pos-ov-asof num">' + asof + "</span>" : "") +
            '<button type="button" class="pos-ov-tgl" data-pos-ov-toggle>收起 ▴</button>' +
          "</span>" +
        "</div>" +
        '<div class="pos-ov-grid num">' +
          '<div class="pos-ov-hero">' +
            '<div class="pos-ov-k">净值</div>' +
            '<div class="pos-ov-nav">' + nav + "</div>" +
            '<div class="pos-ov-day">当日盈亏 <b class="' + dCls + '">' + daily + " (" + esc(dpct) + ")</b></div>" +
            navSpark(p.net_liquidation) +
          "</div>" +
          '<div class="pos-ov-metrics">' +
            '<div class="pos-ov-pair">' +
              '<div class="pos-ov-cell"><span class="pos-ov-k" data-tip="全部持仓的市值相加，卖空记负数">持仓市值</span><b class="pos-ov-v"' + countTip + ">" + posVal + "</b></div>" +
              '<div class="pos-ov-cell"><span class="pos-ov-k">初始 / 维持</span><b class="pos-ov-v">' + initM + ' <span class="pos-ov-dim">/ ' + maintM + "</span></b></div>" +
            "</div>" +
            '<div class="pos-ov-pair">' +
              '<div class="pos-ov-cell"><span class="pos-ov-k">未实现</span><b class="pos-ov-v ' + uCls + '">' + unreal + "</b></div>" +
              '<div class="pos-ov-cell"><span class="pos-ov-k">已实现</span><b class="pos-ov-v ' + rCls + '">' + real + "</b></div>" +
            "</div>" +
            '<div class="pos-ov-pair">' +
              '<div class="pos-ov-cell"><span class="pos-ov-k" data-tip="账户里比维持保证金多出来的钱，盈透叫超额流动性；到 0 会被强制平仓">' + esc(gT("account.excess_liquidity", "距强平", true)) + '</span><b class="pos-ov-v">' + liq + "</b></div>" +
              '<div class="pos-ov-cell"><span class="pos-ov-k" data-tip="距强平占净值的比例">' + esc(gT("account.cushion", "缓冲", true)) + '</span><b class="pos-ov-v">' + esc(cush) + cushBar + "</b></div>" +
            "</div>" +
          "</div>" +
          renderAllocPie(allPos, p.net_liquidation, cleanSym) +
        "</div>";
    }
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.patchHtmlIfChanged) {
      if (window.DeskCore.bindTableInteraction) window.DeskCore.bindTableInteraction(box);
      window.DeskCore.patchHtmlIfChanged(box, nextHtml, { deferWhilePressed: true });
    } else if (box.innerHTML !== nextHtml) {
      box.innerHTML = nextHtml;
    }
  }

  window.DeskBooksOverview = {
    renderOverview: renderOverview,
    renderAllocPie: renderAllocPie
  };
})();
