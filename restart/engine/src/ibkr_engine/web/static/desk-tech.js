/* 状态自适应技术分析与涨跌评估前端渲染器（window.DeskTech）。
 * 覆盖：个股「今日」页独立技术评估卡、右侧 380px 检视栏精简技术卡、持仓/选股统一列表技术列格式化。
 * 严格只读，零常驻帮助散文（口径放 title 悬停提示），100% 复用 desk-tokens.css 变量。
 */
(function () {
  "use strict";

  var MISSING = "--";
  var TECH_FIELDS = ["tech_score", "tech_rating", "tech_rating_code", "tech_regime", "tech_regime_zh", "rsi14", "boll_pb", "boll_bw", "boll_bw_rank", "tech_defense_px", "tech_basis"];
  var techBySym = {};
  var techLoaded = false;
  var techLoading = false;

  function normSym(raw) {
    var s = String(raw || "").trim().toUpperCase().replace(/ /g, ".");
    return /^[A-Z][A-Z0-9.]{0,14}$/.test(s) ? s : "";
  }

  function ingestRows(rows) {
    if (!Array.isArray(rows)) return;
    rows.forEach(function (r) {
      if (!r || !r.symbol) return;
      var sym = normSym(r.symbol);
      if (!sym) return;
      var item = techBySym[sym] || {};
      var hit = false;
      TECH_FIELDS.forEach(function (k) {
        if (r[k] !== undefined) {
          item[k] = r[k];
          hit = true;
        }
      });
      if (hit) techBySym[sym] = item;
    });
    if (rows.length) techLoaded = true;
  }

  function ingestSingle(sym, dailyTa) {
    var clean = normSym(sym);
    if (!clean || !dailyTa || typeof dailyTa !== "object") return;
    techBySym[clean] = {
      tech_score: dailyTa.score != null ? dailyTa.score : null,
      tech_rating: dailyTa.rating || null,
      tech_rating_code: dailyTa.rating_code || null,
      tech_regime: dailyTa.regime || null,
      tech_regime_zh: dailyTa.regime_zh || null,
      rsi14: dailyTa.rsi14 != null ? dailyTa.rsi14 : null,
      boll_pb: dailyTa.boll_pb != null ? dailyTa.boll_pb : null,
      boll_bw: dailyTa.boll_bw != null ? dailyTa.boll_bw : null,
      boll_bw_rank: dailyTa.boll_bw_rank != null ? dailyTa.boll_bw_rank : null,
      tech_defense_px: dailyTa.defense_level && dailyTa.defense_level.price != null ? dailyTa.defense_level.price : null,
      tech_basis: dailyTa.inputs_basis || null
    };
  }

  function mergedMetric(sym, baseM) {
    var m = baseM && typeof baseM === "object" ? baseM : {};
    if (m.tech_regime !== undefined || m.tech_score !== undefined) return m;
    var clean = normSym(sym);
    var cached = clean ? techBySym[clean] : null;
    return cached ? Object.assign({}, m, cached) : m;
  }

  function ensureTechLoaded() {
    if (techLoaded || techLoading) return;
    if (typeof window === "undefined" || typeof window.fetch !== "function") return;
    techLoading = true;
    window.fetch("/api/picks/metrics", { credentials: "same-origin" }).then(function (res) {
      return res && res.ok ? res.json() : null;
    }).then(function (body) {
      techLoading = false;
      if (!body || !Array.isArray(body.rows)) return;
      ingestRows(body.rows);
      if (window.DeskTable && window.DeskTable.ingestMetrics) window.DeskTable.ingestMetrics(body.rows);
      if (window.DeskPanel && typeof window.DeskPanel.syncProfile === "function") window.DeskPanel.syncProfile();
    }).catch(function () { techLoading = false; });
  }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) {
      return window.DeskCore.esc(value);
    }
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function num(val) {
    if (val == null || val === "" || typeof val === "boolean") return null;
    var n = Number(val);
    return isFinite(n) ? n : null;
  }

  function fmtNum(val, digits) {
    var n = num(val);
    if (n == null) return MISSING;
    return n.toFixed(digits == null ? 2 : digits);
  }

  function fmtSignedPct(val) {
    var n = num(val);
    if (n == null) return MISSING;
    if (Math.abs(n) < 0.005) return "0.00%";
    return (n > 0 ? "+" : "-") + Math.abs(n).toFixed(2) + "%";
  }

  function toneOfScore(score) {
    var s = num(score);
    if (s == null) return "neut";
    if (s >= 58) return "bull";
    if (s <= 42) return "bear";
    return "neut";
  }

  function regimeCls(regime) {
    var r = String(regime || "");
    if (r === "squeeze" || r === "squeeze_breakout_up" || r === "squeeze_breakout_down") return "is-warn";
    if (r === "trend_up") return "is-bull";
    if (r === "trend_down") return "is-bear";
    return "is-neut";
  }

  function basisLabel(basis) {
    if (basis === "rth_live") return "RTH 实时合成";
    if (basis === "completed_daily") return "已完成日 K";
    if (basis === "rth_bars" || basis === "cached_rth_bars") return "RTH 周期 K";
    return basis || "日 K";
  }

  function evalSharedTechCell(sym, key, m) {
    m = mergedMetric(sym, m);
    if (key === "tech_rating") {
      var sc = num(m.tech_score);
      var lbl = m.tech_rating || "";
      if (sc == null && !lbl) return { text: MISSING, cls: "", sortVal: null };
      var txt = (lbl ? lbl + " " : "") + (sc != null ? String(Math.round(sc)) : "");
      var cls = sc != null ? (sc >= 58 ? "up" : (sc <= 42 ? "down" : "")) : "";
      return { text: txt.trim() || MISSING, cls: cls, sortVal: sc };
    }
    if (key === "tech_regime") {
      var rz = m.tech_regime_zh || "";
      if (!rz) return { text: MISSING, cls: "", sortVal: "" };
      var rg = String(m.tech_regime || "");
      var rcls = (rg === "trend_up" || rg === "squeeze_breakout_up") ? "up" : ((rg === "trend_down" || rg === "squeeze_breakout_down") ? "down" : "");
      return { text: rz, cls: rcls, sortVal: rz };
    }
    if (key === "rsi14") {
      var r14 = num(m.rsi14);
      return { text: r14 == null ? MISSING : r14.toFixed(1), cls: "", sortVal: r14 };
    }
    if (key === "boll_pb") {
      var pb = num(m.boll_pb);
      var pcls = pb != null ? (pb > 1 ? "up" : (pb < 0 ? "down" : "")) : "";
      return { text: pb == null ? MISSING : pb.toFixed(2), cls: pcls, sortVal: pb };
    }
    if (key === "boll_bw_rank") {
      var bwr = num(m.boll_bw_rank);
      return { text: bwr == null ? MISSING : Math.round(bwr) + "%", cls: "", sortVal: bwr };
    }
    return { text: MISSING, cls: "", sortVal: null };
  }

  function renderTodayTechCard(an) {
    var tech = an && an.technical ? an.technical : null;
    var d = tech && tech.daily ? tech.daily : null;
    if (!d) return "";
    if (!d.ok || d.score == null) {
      return '<div class="ta-card ta-neut"><div class="ta-head"><span class="ta-ttl">技术面涨跌评估</span>' +
        '<span class="ta-meta">' + esc(d.rsi_state_zh || "历史 K 线不足 20 根，暂不评级") + "</span></div></div>";
    }
    var tone = toneOfScore(d.score);
    var vCls = tone === "bull" ? "v-bull" : (tone === "bear" ? "v-bear" : "v-neut");
    var pb = num(d.boll_pb);
    var pbLeft = pb == null ? "50.0" : (((Math.max(-0.15, Math.min(1.15, pb)) + 0.15) / 1.30) * 100).toFixed(1);
    var bwTxt = d.boll_bw != null ? fmtNum(d.boll_bw, 1) + "%" : MISSING;
    var bwRkTxt = d.boll_bw_rank != null ? " · 分位 " + fmtNum(d.boll_bw_rank, 0) + "%" : "";

    var resHtml = "";
    var tf = tech.active_timeframe;
    var res = tech.resonance;
    if (tf && tf.ok && tf.score != null && res) {
      var tfTone = toneOfScore(tf.score);
      var tfCls = tfTone === "bull" ? "up" : (tfTone === "bear" ? "down" : "");
      var tfExtra = [];
      if (tf.rsi14 != null || tf.rsi6 != null) {
        if (MINUTE_TF_SET[String(tf.timeframe || "").toLowerCase()] && tf.rsi6 != null) {
          tfExtra.push("RSI6/14 " + fmtNum(tf.rsi6, 1) + "/" + fmtNum(tf.rsi14, 1));
        } else if (tf.rsi14 != null) {
          tfExtra.push("RSI " + fmtNum(tf.rsi14, 1));
        }
      }
      if (tf.boll_pb != null) tfExtra.push("%B " + fmtNum(tf.boll_pb, 2));
      if (tf.defense_level && tf.defense_level.price != null) tfExtra.push("防守 " + fmtNum(tf.defense_level.price, 2));
      resHtml = '<div class="ta-res num"><span class="ta-res-k">多周期共振</span>' +
        '<span class="ta-pill ' + (res.code === "aligned_bull" ? "is-bull" : (res.code === "aligned_bear" ? "is-bear" : "is-warn")) + '">' + esc(res.label_zh) + "</span>" +
        '<span>' + esc(tf.timeframe_zh || tf.timeframe) + ' <b class="' + tfCls + '">' + esc(String(tf.score)) + "分 · " + esc(tf.rating || "") + "</b></span>" +
        (tfExtra.length ? '<span class="ta-meta">' + esc(tfExtra.join(" · ")) + "</span>" : "") +
        '<span class="ta-meta">' + esc(res.summary_zh || "") + "</span></div>";
    }

    var factors = Array.isArray(d.factors) ? d.factors : [];
    var facHtml = factors.map(function (f) {
      var fv = num(f.v);
      var fCls = fv != null ? (fv > 0 ? "up" : (fv < 0 ? "down" : "")) : "";
      var fTxt = fv == null ? MISSING : ((fv > 0 ? "+" : "") + Math.round(fv));
      return '<div class="ta-fitem"><span>' + esc(f.k) + '</span><b class="num ' + fCls + '">' + esc(fTxt) + "</b></div>";
    }).join("");

    var def = d.defense_level || null;
    var upp = d.upper_level || null;
    var defCls = def && def.kind === "support" ? "up" : (def && def.kind === "resistance" ? "down" : "");
    var uppCls = upp && upp.kind === "resistance" ? "down" : (upp && upp.kind === "support" ? "up" : "");

    return '<div class="ta-card ' + vCls + '" data-ta-card="1">' +
      '<div class="ta-head">' +
        '<div class="ta-head-l">' +
          '<span class="ta-ttl" title="状态自适应四维模型：均线趋势35% + 布林通道25% + RSI动量25% + MACD/量能15%">技术面涨跌评估</span>' +
          '<span class="td-vbadge ' + vCls + '">' + esc(d.rating || MISSING) + "</span>" +
          '<span class="ta-score num ' + vCls + '">' + esc(String(d.score)) + '<span class="an-meta"> / 100</span></span>' +
          '<span class="ta-pill ' + regimeCls(d.regime) + '" title="先判定趋势/收口/震荡状态，再自适应解读布林带与RSI">' + esc(d.regime_zh || "") + "</span>" +
        "</div>" +
        '<span class="ta-basis num" title="仅美东常规盘新鲜实时价才动态合成当日K线，其余一律使用已完成日K">' +
          esc(basisLabel(d.inputs_basis) + (d.as_of ? " · " + d.as_of : "")) + "</span>" +
      "</div>" +
      resHtml +
      '<div class="ta-grid">' +
        '<div class="ta-box">' +
          '<div class="ta-box-h"><span title="BOLL(20,2.0)，%B=(现价-下轨)/(上轨-下轨)">布林带通道 (%B)</span>' +
            '<span class="num"><b>%B ' + esc(pb == null ? MISSING : pb.toFixed(2)) + "</b> · 带宽 " + esc(bwTxt + bwRkTxt) + "</span></div>" +
          '<div class="ta-btrack"><span class="ta-bmid"></span><span class="ta-bdot" style="left:' + pbLeft + '%"></span></div>' +
          '<div class="ta-blbls num"><span>下轨 ' + esc(fmtNum(d.boll_dn, 2)) + "</span><span>中轨 " + esc(fmtNum(d.boll_mid, 2)) + "</span><span>上轨 " + esc(fmtNum(d.boll_up, 2)) + "</span></div>" +
        "</div>" +
        '<div class="ta-box">' +
          '<div class="ta-box-h"><span>四维定量拆分</span><span class="num">rVol ' + esc(d.rvol == null ? MISSING : fmtNum(d.rvol, 2) + "x") + "</span></div>" +
          '<div class="ta-fgrid">' + facHtml + "</div>" +
        "</div>" +
      "</div>" +
      '<div class="ta-grid">' +
        '<div class="ta-kv num">' +
          '<span class="k" title="Wilder RSI(14) 与短敏 RSI(6)">RSI(14) / (6)</span><span class="v">' + esc(fmtNum(d.rsi14, 1) + " / " + fmtNum(d.rsi6, 1)) + ' <em class="ta-sub">' + esc(d.rsi_state_zh || "") + "</em></span>" +
          '<span class="k" title="基于已收盘K线局部拐点检测，盘中不闪烁">顶/底背离</span><span class="v">' + esc(d.divergence_zh || "无") + "</span>" +
          '<span class="k">均线 · MACD</span><span class="v">' + esc([d.ma_summary_zh, d.macd_summary_zh].filter(Boolean).join(" · ") || MISSING) + "</span>" +
        "</div>" +
        '<div class="ta-kv num">' +
          '<span class="k">' + esc(def ? def.label : "关键防守位") + '</span><span class="v ' + defCls + '">' +
            (def ? ("<b>" + esc(fmtNum(def.price, 2)) + "</b> (" + esc(fmtSignedPct(def.dist_pct)) + ') <em class="ta-sub">' + esc(def.desc || "") + "</em>") : MISSING) + "</span>" +
          '<span class="k">' + esc(upp ? upp.label : "通道参考位") + '</span><span class="v ' + uppCls + '">' +
            (upp ? ("<b>" + esc(fmtNum(upp.price, 2)) + "</b> (" + esc(fmtSignedPct(upp.dist_pct)) + ') <em class="ta-sub">' + esc(upp.desc || "") + "</em>") : MISSING) + "</span>" +
          '<span class="k">风控边界</span><span class="v ta-sub">纯只读评估，绝不自动报单</span>' +
        "</div>" +
      "</div>" +
    "</div>";
  }

  var MINUTE_TF_SET = {
    intraday: 1, d5: 1,
    "1min": 1, "2min": 1, "3min": 1, "5min": 1,
    "10min": 1, "15min": 1, "30min": 1, "60min": 1
  };
  var TF_LABELS = {
    day: "日K", week: "周 K", month: "月 K",
    intraday: "分时", d5: "五日",
    "1min": "1 分", "2min": "2 分", "3min": "3 分",
    "5min": "5 分", "10min": "10 分", "15min": "15 分",
    "30min": "30 分", "60min": "1 小时"
  };

  function resolveTargetPeriod(ctx, tf) {
    if (ctx && ctx.chartPeriod) return String(ctx.chartPeriod).toLowerCase();
    if (typeof window !== "undefined" && window.DeskChartConfig && typeof window.DeskChartConfig.getPeriod === "function") {
      return String(window.DeskChartConfig.getPeriod() || "day").toLowerCase();
    }
    if (tf && tf.timeframe) return String(tf.timeframe).toLowerCase();
    return "day";
  }

  function renderInspectorTechStrip(ctx) {
    ctx = ctx || {};
    var detail = ctx.stockDetail || null;
    var tech = detail && detail.analysis && detail.analysis.technical ? detail.analysis.technical : null;
    var d = tech && tech.daily ? tech.daily : null;
    var tf = tech && tech.active_timeframe && tech.active_timeframe.ok && tech.active_timeframe.score != null ? tech.active_timeframe : null;
    var res = tech && tech.resonance ? tech.resonance : null;
    var onChartView = ctx.followActiveTf === true ||
      (ctx.followActiveTf !== false && typeof window !== "undefined" && window.location && /^#stock\//i.test(String(window.location.hash || "")));
    var wantP = onChartView ? resolveTargetPeriod(ctx, tf) : "day";
    var wantNonDay = !!(onChartView && wantP !== "day" && TF_LABELS[wantP]);
    var tfMatched = !!(wantNonDay && tf && String(tf.timeframe || "").toLowerCase() === wantP);
    if (wantNonDay && !tfMatched) {
      var wantLbl = TF_LABELS[wantP];
      var chartObj = detail && detail.chart && String(detail.chart.view || "").toLowerCase() === wantP ? detail.chart : null;
      var chartMatchedOk = !!(chartObj && chartObj.status === "ok");
      var staleAt = chartMatchedOk ? String(chartObj.stale_until || "") : "";
      var waitBadge = staleAt ? "数据已旧" : chartMatchedOk ? "数据不足" : "加载中";
      var waitMsg = staleAt ? "停在 " + staleAt + "，不评分" : chartMatchedOk ? "RTH K 线不足 20 根" : "正在同步周期 K 线";
      var dayAnchor = (d && d.ok && d.score != null) ? ("日K " + Math.round(num(d.score)) + "分") : "";
      var waitTip = "跟随当前图表周期：" + wantLbl + "（" + waitBadge + "）";
      var waitRsiLbl = MINUTE_TF_SET[wantP] ? "RSI(6)/14" : "RSI(14)";
      return '<div class="lb-sec lb-sec-row"><span class="ta-insp-ttl" title="' + esc(waitTip) + '">技术面涨跌评估<span class="ta-tf-pill">' + esc(wantLbl) + "</span></span>" +
        '<span class="ta-insp-badges"><span class="ta-pill ' + (staleAt ? "is-warn" : "is-neut") + '">' + esc(waitBadge) + "</span></span></div>" +
        '<div class="ta-insp-box num">' +
          '<div class="ta-insp-cells">' +
            '<div class="ta-insp-c"><span class="k">' + waitRsiLbl + "</span><b>" + MISSING + "</b></div>" +
            '<div class="ta-insp-c"><span class="k">布林%B</span><b>' + MISSING + "</b></div>" +
            '<div class="ta-insp-c"><span class="k">防守位</span><b>' + MISSING + "</b></div>" +
          "</div>" +
          '<div class="ta-insp-meta"><span>' + esc(waitMsg) + "</span><span>" + esc(dayAnchor) + "</span></div>" +
          '<div class="ta-btrack ta-btrack-sm"><span class="ta-bmid"></span><span class="ta-bdot" style="left:50.0%"></span></div>' +
        "</div>";
    }
    var useTf = tfMatched;
    var active = useTf ? tf : d;
    var m = useTf ? {} : mergedMetric(ctx.symbol, ctx.metrics || {});
    var tfTag = useTf ? (tf.timeframe_zh || TF_LABELS[wantP] || tf.timeframe || "") : (onChartView ? "日K" : "");
    var isMinDual = !!(useTf && MINUTE_TF_SET[wantP]);
    var tipParts = [];
    if (useTf) {
      tipParts.push("跟随当前图表周期：" + tfTag + (MINUTE_TF_SET[wantP] ? "（技术评估仅统计 RTH 常规盘 K 线）" : ""));
      if (isMinDual) tipParts.push("盘中双轨：RSI(6)主导70% + RSI(14)压舱30%");
      if (active && active.rsi_state_zh) tipParts.push(active.rsi_state_zh);
      if (tf.as_of) tipParts.push("截止 " + tf.as_of);
      if (res && res.summary_zh) tipParts.push(res.summary_zh);
    } else if (d && d.as_of) {
      tipParts.push("日 K 基准（RSI14主导 · RSI6辅助）· " + d.as_of);
    }
    var head = '<div class="lb-sec lb-sec-row"><span class="ta-insp-ttl"' +
      (tipParts.length ? (' title="' + esc(tipParts.join(" · ")) + '"') : "") +
      '>技术面涨跌评估' + (tfTag ? '<span class="ta-tf-pill">' + esc(tfTag) + "</span>" : "") + "</span>";
    var score = active ? num(active.score) : num(m.tech_score);
    var rating = (active && active.rating) || m.tech_rating || "";
    var regime = (active && active.regime) || m.tech_regime || "";
    var regimeZh = (active && active.regime_zh) || m.tech_regime_zh || "";
    var rsi14 = active ? num(active.rsi14) : num(m.rsi14);
    var rsi6 = active ? num(active.rsi6) : null;
    var pb = active ? num(active.boll_pb) : num(m.boll_pb);
    var bwRk = active ? num(active.boll_bw_rank) : num(m.boll_bw_rank);
    var defPx = (active && active.defense_level && num(active.defense_level.price) != null)
      ? num(active.defense_level.price)
      : num(m.tech_defense_px);
    if (score == null && !rating) {
      return head + '<span class="lb-sub">--</span></div>';
    }
    var tone = toneOfScore(score);
    var badgeCls = tone === "bull" ? "is-bull" : (tone === "bear" ? "is-bear" : "is-neut");
    var pbPct = pb == null ? 50 : Math.max(0, Math.min(100, pb * 100));
    var maTxt = (active && active.ma_summary_zh) ? active.ma_summary_zh : (regimeZh || "--");
    var rightMeta = "";
    if (useTf && d && d.ok && d.score != null) {
      rightMeta = "日K " + Math.round(num(d.score)) + "分" + (res && res.label_zh ? " · " + res.label_zh : "");
    } else if (bwRk != null) {
      rightMeta = "带宽分位 " + Math.round(bwRk) + "%";
    }
    var rsiCellLbl = isMinDual && rsi6 != null ? "RSI(6)/14" : (rsi6 != null ? "RSI(14)/6" : "RSI(14)");
    var rsiCellVal = isMinDual && rsi6 != null
      ? ("<b>" + esc(rsi6.toFixed(1)) + '</b><span class="ta-rsi-pair">/' + esc(rsi14 == null ? MISSING : rsi14.toFixed(1)) + "</span>")
      : ("<b>" + esc(rsi14 == null ? MISSING : rsi14.toFixed(1)) + "</b>" +
        (rsi6 != null ? '<span class="ta-rsi-pair">/' + esc(rsi6.toFixed(1)) + "</span>" : ""));
    var rsiCellTip = active && active.rsi_state_zh ? (' title="' + esc(active.rsi_state_zh) + '"') : "";
    return head +
      '<span class="ta-insp-badges">' +
        (regimeZh ? '<span class="ta-pill ' + regimeCls(regime) + '">' + esc(regimeZh) + "</span>" : "") +
        '<span class="ta-pill ' + badgeCls + ' num">' + esc((rating ? rating + " " : "") + (score != null ? String(Math.round(score)) : "")) + "</span>" +
      "</span></div>" +
      '<div class="ta-insp-box num">' +
        '<div class="ta-insp-cells">' +
          '<div class="ta-insp-c"' + rsiCellTip + '><span class="k">' + rsiCellLbl + "</span><span>" + rsiCellVal + "</span></div>" +
          '<div class="ta-insp-c"><span class="k">布林%B</span><b class="' + (pb != null ? (pb > 1 ? "up" : (pb < 0 ? "down" : "")) : "") + '">' + esc(pb == null ? MISSING : pb.toFixed(2)) + "</b></div>" +
          '<div class="ta-insp-c"><span class="k">防守位</span><b>' + esc(defPx == null ? MISSING : defPx.toFixed(2)) + "</b></div>" +
        "</div>" +
        '<div class="ta-insp-meta"><span>' + esc(maTxt) + "</span><span>" + esc(rightMeta) + "</span></div>" +
        '<div class="ta-btrack ta-btrack-sm"><span class="ta-bmid"></span><span class="ta-bdot" style="left:' + pbPct.toFixed(1) + '%"></span></div>' +
      "</div>";
  }

  window.DeskTech = {
    ingestRows: ingestRows,
    ingestSingle: ingestSingle,
    mergedMetric: mergedMetric,
    ensureTechLoaded: ensureTechLoaded,
    evalSharedTechCell: evalSharedTechCell,
    renderTodayTechCard: renderTodayTechCard,
    renderInspectorTechStrip: renderInspectorTechStrip
  };
})();
