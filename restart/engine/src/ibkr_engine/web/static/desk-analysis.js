/* 个股深度分析面板（今日/财务/估值/档案/简况）与底部交易/持仓/订单面板（window.DeskAnalysis）。 */
(function () {
  "use strict";

  var bottomCtrl = null;

  function $(id) { return document.getElementById(id); }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function fmtNum(value, digits) {
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    return Number(value).toFixed(digits == null ? 2 : digits);
  }

  function paneGrid(pairs, cls) {
    return '<div class="qg num' + (cls ? " " + cls : "") + '">' + pairs.map(function (pair) {
      var value = pair[1] == null || pair[1] === "" ? "--" : pair[1];
      return '<span class="k">' + esc(pair[0]) + '</span><span class="v">' + esc(value) + "</span>";
    }).join("") + "</div>";
  }

  function metricText(value, digits, suffix) {
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    return fmtNum(value, digits) + (suffix || "");
  }

  function fmtUsdBig(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    var n = Number(value);
    if (!isFinite(n)) return "--";
    var sign = n < 0 ? "-" : "";
    var abs = Math.abs(n);
    if (abs >= 1e8) return sign + (abs / 1e8).toFixed(2) + " 亿美元";
    if (abs >= 1e4) return sign + (abs / 1e4).toFixed(2) + " 万美元";
    return sign + abs.toFixed(2) + " 美元";
  }

  function signedPctText(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    var n = Number(value);
    if (!isFinite(n)) return "--";
    if (Math.abs(n) < 0.005) return "0.00%";
    return (n > 0 ? "+" : "-") + Math.abs(n).toFixed(2) + "%";
  }

  function analysisHeaderHtml(an) {
    if (!an || (!an.has_dossier && !an.archetype_zh)) return "";
    var parts = [];
    if (an.archetype_zh) parts.push('<span class="an-tag">' + esc(an.archetype_zh) + "</span>");
    if (an.last_filing && an.last_filing.form) {
      var fl = an.last_filing;
      var text = "最新披露：" + fl.form + (fl.filed ? "（" + fl.filed + "）" : "");
      if (fl.url && /^https?:\/\//.test(fl.url)) {
        parts.push('<a class="an-link" href="' + esc(fl.url) + '" target="_blank" rel="noopener noreferrer">' + esc(text) + " ↗</a>");
      } else {
        parts.push('<span class="an-meta">' + esc(text) + "</span>");
      }
    }
    if (an.updated_at) parts.push('<span class="an-meta">档案校准：' + esc(an.updated_at) + "</span>");
    return parts.length ? '<div class="an-bar">' + parts.join("") + "</div>" : "";
  }

  var NEWS_BULL_RE = /\b(beat|beats|surge|surges|surged|rally|rallies|jump|jumps|soar|soars|upgrade|upgraded|raises?\s+guidance|record\s+revenue|tops?\s+estimates|outperform|breakout|bullish|approv(?:al|ed)|partnership|deal|strong\s+demand|profit\s+jumps?|revenue\s+grows?)\b|利好|上调|超预期|大涨|飙升|创新高|获批|增长/i;
  var NEWS_BEAR_RE = /\b(miss|misses|missed|plunge|plunges|plunged|drop|drops|fall|falls|slump|slumps|downgrade|downgraded|cuts?\s+guidance|lawsuit|probe|investigation|scandal|recall|layoffs?|tariffs?|bankruptcy|bearish|selloff|decline|warning|warns?|loss\s+widens?|spying|spy)\b|利空|下调|不及预期|大跌|暴跌|裁员|起诉|调查|丑闻|警告|破产|衰退/i;

  function classifyNewsSentiment(it) {
    var an = it && it.analysis ? it.analysis : null;
    var rawStance = (an && (an.stance || an.stance_zh)) || it.sentiment_zh || it.sentiment || "";
    var s = String(rawStance).trim().toLowerCase();
    if (s === "bullish" || s === "利好" || /利好|bull|pos/.test(s)) {
      return { code: "bullish", label: "利好", icon: "▲", cls: "bull" };
    }
    if (s === "bearish" || s === "利空" || /利空|bear|neg/.test(s)) {
      return { code: "bearish", label: "利空", icon: "▼", cls: "bear" };
    }
    if (s === "neutral" || s === "中性") {
      return { code: "neutral", label: "中性", icon: "●", cls: "neut" };
    }
    var txt = [it.title, it.summary, it.title_zh, it.summary_zh].filter(Boolean).join(" ");
    var bull = NEWS_BULL_RE.test(txt);
    var bear = NEWS_BEAR_RE.test(txt);
    if (bull && !bear) return { code: "bullish", label: "利好", icon: "▲", cls: "bull" };
    if (bear && !bull) return { code: "bearish", label: "利空", icon: "▼", cls: "bear" };
    return { code: "neutral", label: "中性", icon: "●", cls: "neut" };
  }

  function escapeReg(str) {
    return String(str || "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function newsMatchesSymbol(it, sym, symName, symZh) {
    var upSym = String(sym || "").toUpperCase();
    var syms = it.symbols || [];
    if (syms.indexOf(upSym) >= 0) return true;
    var matches = it.matches || [];
    for (var i = 0; i < matches.length; i++) {
      if (matches[i] && String(matches[i].symbol || "").toUpperCase() === upSym) return true;
    }
    var rawText = String(it.title || "") + " " + String(it.summary || "");
    var zhText = String(it.title_zh || "") + " " + String(it.summary_zh || "");
    var symEsc = escapeReg(upSym);
    // 严格匹配：$ANT、(ANT)、NYSE:ANT 或原样全大写独立词 \bANT\b，绝不把英文 "want" 误匹配为 ANT
    if (new RegExp("(\\$|\\(|(?:NASDAQ|NYSE|AMEX)\\s*:\\s*)" + symEsc + "\\b").test(rawText)) return true;
    if (upSym.length >= 3 && new RegExp("(?<![A-Za-z])" + symEsc + "(?![A-Za-z])").test(rawText)) return true;
    if (symZh && symZh.length >= 2 && (zhText.indexOf(symZh) >= 0 || rawText.indexOf(symZh) >= 0)) return true;
    if (symName) {
      var firstWord = symName.split(/[\s,]+/)[0];
      if (firstWord && firstWord.length >= 5 && new RegExp("\\b" + escapeReg(firstWord) + "\\b", "i").test(rawText + " " + zhText)) {
        return true;
      }
    }
    return false;
  }

  function computeTodayScore(tl, stockNews, marketNews, urgentEvs) {
    var score = 50;
    var fMom = 0;
    var fMomNote = "待日 K / σ 数据";
    if (tl && tl.z_score != null && isFinite(Number(tl.z_score))) {
      var z = Math.max(-2, Math.min(2, Number(tl.z_score)));
      fMom = Math.round(z * 9);
      fMomNote = "现价 " + (z >= 0 ? "+" : "") + z.toFixed(2) + "σ";
    }
    var fSpace = 0;
    var fSpaceNote = "支撑/阻力待计算";
    var ladder = (tl && tl.ladder) || [];
    var nearRes = null;
    var nearSup = null;
    ladder.forEach(function (lv) {
      if (!lv || lv.dist_pct == null || !isFinite(Number(lv.dist_pct))) return;
      var d = Number(lv.dist_pct);
      if (lv.kind === "resistance" && d > 0 && (nearRes === null || d < nearRes)) nearRes = d;
      if (lv.kind === "support" && d < 0 && (nearSup === null || Math.abs(d) < nearSup)) nearSup = Math.abs(d);
    });
    if (nearRes != null && nearSup != null && (nearRes + nearSup) > 0.05) {
      var asym = (nearRes - nearSup) / (nearRes + nearSup);
      fSpace = Math.round(asym * 12);
      fSpaceNote = "上阻 +" + nearRes.toFixed(1) + "% / 下撑 -" + nearSup.toFixed(1) + "%";
    }
    var newsRaw = 0;
    var newsWeight = 0;
    (stockNews || []).forEach(function (it) {
      var c = classifyNewsSentiment(it).code;
      newsWeight += 3;
      if (c === "bullish") newsRaw += 3;
      else if (c === "bearish") newsRaw -= 3;
    });
    (marketNews || []).forEach(function (it) {
      var c = classifyNewsSentiment(it).code;
      newsWeight += 1;
      if (c === "bullish") newsRaw += 1;
      else if (c === "bearish") newsRaw -= 1;
    });
    var fNews = newsWeight > 0 ? Math.max(-15, Math.min(15, Math.round((newsRaw / Math.max(4, newsWeight)) * 24))) : 0;
    var fNewsNote = "净情绪 " + (newsRaw >= 0 ? "+" : "") + newsRaw;
    var evCount = (urgentEvs || []).length;
    var fEv = evCount > 0 ? -Math.min(15, evCount * 10) : 0;
    var fEvNote = evCount > 0 ? evCount + " 项近期排雷事件" : "14 日内无高危事件";
    score = Math.max(5, Math.min(95, 50 + fMom + fSpace + fNews + fEv));
    var cls = score >= 55 ? "v-bull" : (score <= 45 ? "v-bear" : "v-neut");
    var icon = score >= 55 ? "▲" : (score <= 45 ? "▼" : "●");
    var label = score >= 65 ? "整体偏利好" : (score >= 55 ? "轻微偏多" : (score <= 35 ? "整体偏利空" : (score <= 45 ? "轻微偏空" : "多空均衡 · 中性")));
    return {
      score: score,
      cls: cls,
      icon: icon,
      label: label,
      factors: [
        { k: "日内动量(35%)", v: fMom, note: fMomNote },
        { k: "支撑阻力空间比(25%)", v: fSpace, note: fSpaceNote },
        { k: "消息面情绪(25%)", v: fNews, note: fNewsNote },
        { k: "事件排雷(15%)", v: fEv, note: fEvNote }
      ]
    };
  }

  function renderNewsListHtml(items, emptyText) {
    if (!items || !items.length) return '<div class="an-empty">' + esc(emptyText) + "</div>";
    return '<div class="td-nlist">' + items.map(function (it) {
      var hasZh = !!(it.title_zh && String(it.title_zh).trim() && String(it.title_zh).trim() !== String(it.title || "").trim());
      var title = hasZh ? it.title_zh : (it.title || "--");
      var origTitle = hasZh ? (it.title || "") : "";
      var summary = it.summary_zh || it.summary || "";
      var when = it.published_at ? String(it.published_at).replace("T", " ").slice(0, 16) : "";
      var src = it.source || "";
      var st = classifyNewsSentiment(it);
      var badge = '<span class="td-sent td-sent-' + st.cls + '"><span class="td-sico">' + st.icon + "</span>" + esc(st.label) + "</span>";
      var href = it.url && /^https?:\/\//.test(String(it.url)) ? String(it.url) : "";
      var link = href ? '<a class="an-link" href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">' + esc(title) + " ↗</a>" : esc(title);
      return '<div class="td-nitem td-nitem-' + st.cls + '"><div class="td-nt">' + badge + link + "</div>" +
        (origTitle ? '<div class="td-norig">' + esc(origTitle) + "</div>" : "") +
        '<div class="td-nm num">' + esc([src, when].filter(Boolean).join(" · ")) + "</div>" +
        (summary ? '<div class="td-ns">' + esc(summary.slice(0, 140)) + "</div>" : "") + "</div>";
    }).join("") + "</div>";
  }

  function fillStockPane(sym, ctx) {
    var info = $("s-info");
    if (!info) return;
    ctx = ctx || {};
    var m = (ctx.metrics && ctx.metrics[sym]) || {};
    var detail = (ctx.stockDetails && ctx.stockDetails[sym]) || {};
    var rows = ctx.rows || [];
    var todayNewsFeed = ctx.todayNewsFeed || null;
    var todayNewsLoading = !!ctx.todayNewsLoading;
    var todayNewsFilter = ctx.todayNewsFilter || "all";
    var an = detail.analysis || {};
    var periods = an.periods || [];
    var latestP = periods[0] || {};
    var val = an.valuation || {};
    var perf = an.performance || {};

    if (window._sTab === "期权链" && window.DeskOptions && DeskOptions.renderInto) {
      DeskOptions.renderInto(info, sym);
      return;
    }

    if (window._sTab === "今日") {
      var tl = an.today_levels || {};
      var bands = tl.sigma_bands || [];
      var ladder = tl.ladder || [];
      var urgentEvs = (an.events || []).filter(function (ev) { return ev && ev.urgent; });
      var allItems = (todayNewsFeed && todayNewsFeed.items) ? todayNewsFeed.items : [];
      var rowObj = rows.filter(function (r) { return r.symbol === sym; })[0] || {};
      var symName = String(rowObj.name || (detail.header && detail.header.name_en) || "").replace(/（.*?）/g, "").trim();
      var symZh = (detail.header && detail.header.name_zh) || "";
      if (!symZh) {
        var zhMatch = String(rowObj.name || "").match(/（([^）]+)）/);
        if (zhMatch) symZh = zhMatch[1];
      }
      var rawStockNews = allItems.filter(function (it) { return newsMatchesSymbol(it, sym, symName, symZh); });
      var stockSet = {};
      rawStockNews.forEach(function (it) { stockSet[it.url || it.title || ""] = true; });
      var rawMarketNews = allItems.filter(function (it) { return !stockSet[it.url || it.title || ""]; }).slice(0, 16);

      var verdict = computeTodayScore(tl, rawStockNews, rawMarketNews, urgentEvs);
      var tHtml = analysisHeaderHtml(an);
      tHtml += '<div class="td-verdict ' + verdict.cls + '">' +
        '<div class="td-vtop"><div class="td-vmain">' +
        '<span class="td-vbadge ' + verdict.cls + '">' + verdict.icon + " " + esc(verdict.label) + "</span>" +
        '<span class="td-vscore ' + verdict.cls + '">' + verdict.score + '<span class="an-meta"> / 100</span></span>' +
        '</div><span class="an-meta">多因子今日综合评估（50 为多空分界，仅供信息核对）</span></div>' +
        '<div class="td-vbar"><span class="td-vdot" style="left:' + verdict.score + '%"></span></div>' +
        '<div class="td-vfactors">' + verdict.factors.map(function (f) {
          var vCls = f.v > 0 ? "up" : (f.v < 0 ? "down" : "");
          var vTxt = (f.v > 0 ? "+" : "") + f.v;
          return '<span class="td-vf" title="' + esc(f.note) + '">' + esc(f.k) + ' <b class="' + vCls + '">' + vTxt + "</b> · " + esc(f.note) + "</span>";
        }).join("") + "</div></div>";

      urgentEvs.forEach(function (ev) {
        tHtml += '<div class="an-warn">近期事件排雷：' + esc(ev.date + " · " + ev.title + (ev.badge_zh ? "（" + ev.badge_zh + "）" : "")) + " — " + esc(ev.impact_zh || "") + "</div>";
      });
      var sigSummary = tl.sigma != null
        ? "日 σ = " + fmtNum(tl.sigma, 2) + (tl.sigma_pct != null ? " (±" + fmtNum(tl.sigma_pct, 2) + "%)" : "") +
          (tl.annual_vol_pct != null ? " · 年化波动率 " + fmtNum(tl.annual_vol_pct, 1) + "%" : "") +
          (tl.sigma_source_zh ? " · 口径：" + tl.sigma_source_zh : "")
        : "暂无足够波动率或日 K 数据计算今日 σ 区间";
      tHtml += '<div class="td-hero"><div class="td-zone">' + esc(tl.zone_zh || "等待行情与日 K 载入") + '</div><div class="td-sub num">' + esc(sigSummary) + "</div>";
      if (tl.z_score != null) {
        var clamped = Math.max(-2, Math.min(2, Number(tl.z_score)));
        var pctPos = ((clamped + 2) / 4 * 100).toFixed(1);
        tHtml += '<div class="td-gauge"><div class="td-gtrack"><span class="td-gmid"></span><span class="td-gdot" style="left:' + pctPos + '%"></span></div>' +
          '<div class="td-glabels num"><span>-2σ</span><span>-1σ</span><span>昨收 0σ</span><span>+1σ</span><span>+2σ</span></div></div>';
      }
      tHtml += "</div>";

      tHtml += '<div class="td-grid">';
      tHtml += '<div class="td-col"><div class="an-h">今日预期波动带（σ 支撑阻力）</div>';
      if (bands.length) {
        tHtml += '<table class="an-tbl num"><thead><tr><th>档位</th><th>参考价位</th><th>距现价</th></tr></thead><tbody>' +
          bands.map(function (b) {
            var cls = b.kind === "resistance" ? "down" : (b.kind === "support" ? "up" : "");
            return '<tr class="' + (b.mult === 0 ? "an-self" : "") + '"><td>' + esc(b.label) + '</td><td class="' + cls + '"><b>' +
              esc(fmtNum(b.price, 2)) + "</b></td><td>" + esc(signedPctText(b.dist_pct)) + "</td></tr>";
          }).join("") + "</tbody></table>";
      } else {
        tHtml += '<div class="an-empty">暂无 σ 波动带数据（需昨收及期权 IV 或至少 5 日历史 K 线）</div>';
      }
      tHtml += "</div>";

      tHtml += '<div class="td-col"><div class="an-h">多重支撑阻力位阶梯（枢轴 + σ + 均线）</div>';
      if (ladder.length) {
        tHtml += '<table class="an-tbl num"><thead><tr><th>标识</th><th>价位说明</th><th>来源</th><th>价格</th><th>距现价</th></tr></thead><tbody>' +
          ladder.map(function (lv) {
            var rCls = lv.kind === "current" ? "td-cur" : "";
            var pCls = lv.kind === "resistance" ? "down" : (lv.kind === "support" ? "up" : "");
            return '<tr class="' + rCls + '"><td><span class="an-tag">' + esc(lv.tag) + "</span></td><td>" + esc(lv.label) +
              "</td><td>" + esc(lv.source) + '</td><td class="' + pCls + '"><b>' + esc(fmtNum(lv.price, 2)) + "</b></td><td>" +
              esc(lv.kind === "current" ? "当前" : signedPctText(lv.dist_pct)) + "</td></tr>";
          }).join("") + "</tbody></table>";
      } else {
        tHtml += '<div class="an-empty">暂无支撑阻力位数据</div>';
      }
      tHtml += "</div></div>";

      var combined = rawStockNews.concat(rawMarketNews);
      var counts = { all: combined.length, bullish: 0, bearish: 0, neutral: 0 };
      combined.forEach(function (it) {
        var c = classifyNewsSentiment(it).code;
        counts[c] = (counts[c] || 0) + 1;
      });
      var filterFn = function (it) {
        return todayNewsFilter === "all" || classifyNewsSentiment(it).code === todayNewsFilter;
      };
      var stockNews = rawStockNews.filter(filterFn);
      var marketNews = rawMarketNews.filter(filterFn);

      var fetchedStamp = todayNewsFeed && todayNewsFeed.fetched_at ? "更新：" + String(todayNewsFeed.fetched_at).replace("T", " ").slice(0, 16) : (todayNewsLoading ? "正在拉取新闻..." : "");
      var totalMood = Math.max(1, counts.all);
      var bullPct = (counts.bullish / totalMood * 100).toFixed(1);
      var neutPct = (counts.neutral / totalMood * 100).toFixed(1);
      var bearPct = (counts.bearish / totalMood * 100).toFixed(1);

      tHtml += '<div class="an-sec"><div class="td-nhead"><div class="an-h">当日新闻全景（中文翻译 + 利好/利空/中性分类）</div><div class="td-nact"><span class="an-meta">' +
        esc(fetchedStamp) + '</span><button type="button" class="b-btn" data-refresh-news>刷新新闻</button></div></div>';
      tHtml += '<div class="td-sbar">' +
        '<div class="td-sfilters">' +
        '<button type="button" class="td-sf' + (todayNewsFilter === "all" ? " on" : "") + '" data-news-filter="all">全部 (' + counts.all + ")</button>" +
        '<button type="button" class="td-sf td-sf-bull' + (todayNewsFilter === "bullish" ? " on" : "") + '" data-news-filter="bullish">▲ 利好 (' + counts.bullish + ")</button>" +
        '<button type="button" class="td-sf td-sf-bear' + (todayNewsFilter === "bearish" ? " on" : "") + '" data-news-filter="bearish">▼ 利空 (' + counts.bearish + ")</button>" +
        '<button type="button" class="td-sf td-sf-neut' + (todayNewsFilter === "neutral" ? " on" : "") + '" data-news-filter="neutral">● 中性 (' + counts.neutral + ")</button>" +
        "</div>" +
        '<div class="td-smeter" title="利好 ' + counts.bullish + " / 中性 " + counts.neutral + " / 利空 " + counts.bearish + '">' +
        '<span class="td-sm-bull" style="width:' + bullPct + '%"></span>' +
        '<span class="td-sm-neut" style="width:' + neutPct + '%"></span>' +
        '<span class="td-sm-bear" style="width:' + bearPct + '%"></span>' +
        "</div></div>";
      tHtml += '<div class="td-grid">';
      tHtml += '<div class="td-col"><div class="td-subh">' + esc(sym) + " 相关新闻（" + stockNews.length + "）</div>" +
        renderNewsListHtml(stockNews.slice(0, 10), todayNewsFeed ? "当前公开 RSS 源暂未命中 " + sym + " 今日新闻（可配置 Finnhub Key 提升单股新闻覆盖）" : "正在加载当日新闻...") + "</div>";
      tHtml += '<div class="td-col"><div class="td-subh">整体市场与行业要闻（' + marketNews.length + "）</div>" +
        renderNewsListHtml(marketNews, todayNewsFeed ? "当前筛选条件下暂无市场要闻" : "正在加载全市场新闻...") + "</div>";
      tHtml += "</div></div>";

      info.innerHTML = tHtml;
      if (!todayNewsFeed && !todayNewsLoading && typeof ctx.loadTodayNews === "function") ctx.loadTodayNews(sym, false);
      return;
    }

    if (window._sTab === "财务") {
      var revText = latestP.revenue_usd != null ? fmtUsdBig(latestP.revenue_usd) + (latestP.period ? "（" + latestP.period + "）" : "") : "--";
      var niText = latestP.net_income_usd != null ? fmtUsdBig(latestP.net_income_usd) + (latestP.period ? "（" + latestP.period + "）" : "") : "--";
      var gmText = latestP.gross_margin_pct != null ? metricText(latestP.gross_margin_pct, 2, "%") : "--";
      var html = analysisHeaderHtml(an);
      html += paneGrid([
        ["营业收入", revText],
        ["净利润", niText],
        ["每股收益", metricText(val.eps_ttm != null ? val.eps_ttm : m.eps, 2, "")],
        ["每股净资产", metricText(val.bps != null ? val.bps : m.bps, 2, "")],
        ["毛利率", gmText],
        ["净利率", "--"],
        ["净资产收益率", "--"]
      ]);
      if (periods.length) {
        html += '<div class="an-sec"><div class="an-h">多期财务与会计质量还原</div><table class="an-tbl num"><thead><tr><th>报告期</th><th>表单</th><th>营业收入</th><th>营收同比</th><th>GAAP 净利润</th><th>财务质量与口径批注</th></tr></thead><tbody>';
        html += periods.map(function (p) {
          return "<tr><td>" + esc(p.period || "--") + "</td><td>" + esc(p.form || "--") + "</td><td>" +
            esc(fmtUsdBig(p.revenue_usd)) + "</td><td>" + esc(signedPctText(p.revenue_yoy_pct)) + "</td><td>" +
            esc(fmtUsdBig(p.net_income_usd)) + '</td><td class="an-note">' + esc(p.quality_note_zh || "--") + "</td></tr>";
        }).join("") + "</tbody></table></div>";
      }
      var segs = an.segments || [];
      if (segs.length) {
        html += '<div class="an-sec"><div class="an-h">业务分部拆解</div><table class="an-tbl num"><thead><tr><th>报告分部</th><th>期间</th><th>分部收入</th><th>占比</th><th>商业定位</th></tr></thead><tbody>';
        html += segs.map(function (s) {
          return "<tr><td><b>" + esc(s.name || "--") + "</b></td><td>" + esc(s.period || "--") + "</td><td>" +
            esc(fmtUsdBig(s.revenue_usd)) + "</td><td>" + esc(s.share_pct != null ? fmtNum(s.share_pct, 1) + "%" : "--") +
            '</td><td class="an-note">' + esc(s.note_zh || "--") + "</td></tr>";
        }).join("") + "</tbody></table></div>";
      }
      var caps = an.capital_and_commitments || [];
      if (caps.length) {
        html += '<div class="an-sec"><div class="an-h">资本配置与表外承诺</div><div class="an-cards">' + caps.map(function (c) {
          return '<div class="an-card"><div class="an-ck">' + esc(c.label || "") + '</div><div class="an-cv num">' +
            esc(c.value_zh || "--") + '</div><div class="an-cn">' + esc(c.note_zh || "") + "</div></div>";
        }).join("") + "</div></div>";
      }
      info.innerHTML = html;
      return;
    }

    if (window._sTab === "估值") {
      var peRaw = val.pe_ttm != null ? val.pe_ttm : m.pe;
      var epsRaw = val.eps_ttm != null ? val.eps_ttm : m.eps;
      var pe = "--";
      if (peRaw != null && peRaw !== "" && !isNaN(Number(peRaw))) pe = Number(peRaw) < 0 ? "亏损" : fmtNum(peRaw, 2);
      else if (epsRaw != null && !isNaN(Number(epsRaw)) && Number(epsRaw) < 0) pe = "亏损";
      var pbRaw = val.pb != null ? val.pb : m.pb;
      var dyRaw = val.dy_ttm != null ? val.dy_ttm : m.dy;
      var mcapRaw = val.mcap != null ? val.mcap : m.mcap;
      var psRaw = val.ps_annualized;

      var vHtml = analysisHeaderHtml(an);
      if (an.divergence_warn_zh) vHtml += '<div class="an-warn">' + esc(an.divergence_warn_zh) + "</div>";
      if (an.split_note_zh) vHtml += '<div class="an-warn an-info">股本校准：' + esc(an.split_note_zh) + "</div>";
      vHtml += paneGrid([
        ["总市值", fmtUsdBig(mcapRaw)],
        ["市销率(年化)", psRaw != null && psRaw > 0 ? fmtNum(psRaw, 2) + "x" : "--"],
        ["市盈率(TTM)", pe],
        ["市盈率(动)", "--"],
        ["市盈率(静)", "--"],
        ["市净率", pbRaw == null || pbRaw === "" || isNaN(Number(pbRaw)) || Number(pbRaw) <= 0 ? "--" : fmtNum(pbRaw, 2)],
        ["股息率(TTM)", dyRaw == null || dyRaw === "" || isNaN(Number(dyRaw)) || Number(dyRaw) < 0 ? "--" : fmtNum(dyRaw, 2) + "%"],
        ["股息(TTM)", "--"]
      ]);
      if (val.ps_basis_zh) {
        vHtml += '<div class="an-sub">营收年化口径：' + esc(val.ps_basis_zh) + "</div>";
      }
      var perfRows = [
        ["5 日涨幅", signedPctText(perf.r5 != null ? perf.r5 : m.r5)],
        ["10 日涨幅", signedPctText(perf.r10 != null ? perf.r10 : m.r10)],
        ["近半年", signedPctText(perf.r6m != null ? perf.r6m : m.r6m)],
        ["年初至今", signedPctText(perf.ytd != null ? perf.ytd : m.ytd)]
      ];
      if (perf.ipo_price != null && perf.ipo_price > 0) {
        perfRows.unshift(["较发行价($" + fmtNum(perf.ipo_price, 2) + ")", signedPctText(perf.vs_ipo_pct)]);
        if (perf.listing_days != null) perfRows.push(["上市自然日", String(perf.listing_days) + " 天"]);
      }
      vHtml += '<div class="an-sec"><div class="an-h">自适应区间表现</div>' + paneGrid(perfRows) + "</div>";

      var peers = an.peers || [];
      if (peers.length) {
        vHtml += '<div class="an-sec"><div class="an-h">同板块同行横向对比</div><table class="an-tbl num"><thead><tr><th>代码</th><th>名称</th><th>板块</th><th>最新价</th><th>今日涨跌</th><th>总市值</th><th>市盈率</th><th>市净率</th><th>5日涨幅</th><th>年初至今</th></tr></thead><tbody>';
        vHtml += peers.map(function (p) {
          var pPe = p.pe != null && p.pe > 0 ? fmtNum(p.pe, 2) : "--";
          var pPb = p.pb != null && p.pb > 0 ? fmtNum(p.pb, 2) : "--";
          return '<tr data-symbol="' + esc(p.symbol) + '" class="' + (p.is_self ? "an-self" : "") + '"><td><a href="#stock/' + esc(p.symbol) + '">' + esc(p.symbol) + "</a></td><td>" +
            esc(p.name_zh || "--") + "</td><td>" + esc(p.segment_zh || "--") + "</td><td>" +
            esc(p.last != null ? fmtNum(p.last, 2) : "--") + "</td><td>" + esc(signedPctText(p.pct)) + "</td><td>" +
            esc(fmtUsdBig(p.mcap)) + "</td><td>" + esc(pPe) + "</td><td>" + esc(pPb) + "</td><td>" +
            esc(signedPctText(p.r5)) + "</td><td>" + esc(signedPctText(p.ytd)) + "</td></tr>";
        }).join("") + "</tbody></table></div>";
      }
      info.innerHTML = vHtml;
      return;
    }

    if (window._sTab === "档案") {
      var dHtml = analysisHeaderHtml(an);
      if (!an.has_dossier) {
        dHtml += '<div class="an-empty">该标的暂未建立 SEC 深度人工校准档案，当前自动展示「财务」与「估值」页签的定量底座数据。</div>';
        info.innerHTML = dHtml;
        return;
      }
      var evs = an.events || [];
      if (evs.length) {
        dHtml += '<div class="an-sec"><div class="an-h">关键事件与排雷日历</div><div class="an-evs">' + evs.map(function (ev) {
          var badge = ev.badge_zh ? '<span class="an-evb' + (ev.urgent ? " hot" : "") + '">' + esc(ev.badge_zh) + "</span>" : "";
          return '<div class="an-ev' + (ev.urgent ? " hot" : "") + '"><div class="an-evd num">' + esc(ev.date || "--") + badge +
            '</div><div class="an-evt"><b>' + esc(ev.title || "") + '</b><div class="an-evn">' + esc(ev.impact_zh || "") + "</div></div></div>";
        }).join("") + "</div></div>";
      }
      var watches = an.watch_metrics || [];
      if (watches.length) {
        dHtml += '<div class="an-sec"><div class="an-h">核心胜负观察指标</div><div class="an-cards">' + watches.map(function (w) {
          return '<div class="an-card"><div class="an-ck">' + esc(w.metric || "") + '</div><div class="an-cv">' +
            esc(w.current_zh || "--") + '</div><div class="an-cn">' + esc(w.why_zh || "") + "</div></div>";
        }).join("") + "</div></div>";
      }
      var bulls = an.bull_facts || [];
      var bears = an.bear_facts || [];
      if (bulls.length || bears.length) {
        dHtml += '<div class="an-sec"><div class="an-h">多空客观事实对照卡（只列核实事实，不含买卖建议）</div><div class="an-dual">';
        dHtml += '<div class="an-box an-bull"><div class="an-bh">多头支撑事实</div><ul>' + bulls.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul></div>";
        dHtml += '<div class="an-box an-bear"><div class="an-bh">空头与结构风险事实</div><ul>' + bears.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul></div>";
        dHtml += "</div></div>";
      }
      info.innerHTML = dHtml;
      return;
    }

    var compRows = ((detail.company || {}).rows || []);
    var basePairs = [
      ["行业", m.industry || "--"],
      ["板块", m.grp || "--"],
      ["总部", m.hq || "--"],
      ["CEO", m.ceo || "--"]
    ];
    if (an.share_structure_zh) basePairs.push(["股本与治理结构", an.share_structure_zh]);
    var pHtml = analysisHeaderHtml(an) + paneGrid(basePairs, "qg-prof");
    var longDesc = compRows.filter(function (r) { return r && (r.label === "公司介绍" || r.label === "介绍来源") && !r.empty; });
    if (longDesc.length) {
      pHtml += '<div class="an-sec"><div class="an-h">SEC 原文公司简介</div>';
      longDesc.forEach(function (r) {
        if (r.href) pHtml += '<div class="an-sub"><a class="an-link" href="' + esc(r.href) + '" target="_blank" rel="noopener noreferrer">' + esc(r.label + "：" + r.value) + " ↗</a></div>";
        else pHtml += '<div class="an-desc">' + esc(r.value) + "</div>";
      });
      pHtml += "</div>";
    }
    var pickRows = ((detail.picks || {}).rows || []).filter(function (r) { return r && !r.empty; });
    if (pickRows.length) {
      pHtml += '<div class="an-sec"><div class="an-h">选股池评分与入选理由</div>' + paneGrid(pickRows.map(function (r) { return [r.label, r.value]; }), "qg-prof") + "</div>";
    }
    info.innerHTML = pHtml;
  }

  function abortBottomFetch() {
    if (!bottomCtrl) return;
    try { bottomCtrl.abort(); } catch (err) {}
    bottomCtrl = null;
  }

  function paintHoldings(sym, ctx) {
    var panel = $("b-panel");
    var bTab = ctx && ctx.getBTab ? ctx.getBTab() : "";
    if (!panel || bTab !== "持仓") return;
    var quotes = (ctx && ctx.quotes) || {};
    var rows = [];
    if (window.DeskBooks && DeskBooks.positions) {
      rows = (DeskBooks.positions() || []).filter(function (row) {
        return row && row.symbol === sym && !row.is_total;
      });
    }
    var html = "";
    if (rows.length && window.DeskBooks && DeskBooks.holdingsHtml) {
      html = DeskBooks.holdingsHtml(rows, function (row) {
        if (String((row && row.sec_type) || "").toUpperCase() === "OPT") return null;
        return quotes[row.symbol] || null;
      });
    }
    panel.innerHTML = html || bottomPlaceholder();
    panel.classList.add("on");
  }

  function bottomPlaceholder() {
    return '<div class="bempty">--</div>';
  }

  function bToast(text) {
    if (!text) return;
    var node = $("otToast");
    if (!node) {
      node = document.createElement("div");
      node.id = "otToast";
      node.className = "ottoast";
      document.body.appendChild(node);
    }
    node.textContent = text;
    node.classList.add("on");
    clearTimeout(bToast._h);
    bToast._h = setTimeout(function () { node.classList.toggle("on", false); }, 2800);
  }

  function openBottomConfirmModal(cfg, ctx) {
    var m = $("bActMask");
    if (!m) {
      m = document.createElement("div");
      m.id = "bActMask";
      m.className = "otmask";
      document.body.appendChild(m);
    }
    var rows = (cfg.rows || []).map(function (pair) {
      return "<div><span>" + esc(pair[0]) + '</span><span class="num">' + esc(pair[1]) + "</span></div>";
    }).join("");
    var inputHtml = cfg.amendPrice != null
      ? '<div class="b-amend-row"><span>新限价</span><input id="bAmendPx" class="num b-amend-in" value="' + esc(fmtNum(cfg.amendPrice, 2)) + '" inputmode="decimal" autocomplete="off"></div>'
      : "";
    m.innerHTML = '<div class="otdlg" role="dialog"><div class="otdh">' + esc(cfg.title) + '</div><div class="otdb">' +
      rows + inputHtml + '</div><div class="otdf"><button type="button" class="otcancel" data-bm="no">取消</button>' +
      '<button type="button" class="otok ' + (cfg.danger ? "tsell" : "tbuy") + '" data-bm="ok">' + esc(cfg.okText || "确认") + "</button></div></div>";
    m.classList.add("on");
    m.onclick = function (ev) {
      var btn = ev.target.closest ? ev.target.closest("[data-bm]") : null;
      if (ev.target === m || (btn && btn.getAttribute("data-bm") === "no")) {
        m.classList.toggle("on", false);
        return;
      }
      if (!btn || btn.getAttribute("data-bm") !== "ok" || m._busy) return;
      var newPx = null;
      if (cfg.amendPrice != null) {
        var inp = $("bAmendPx");
        newPx = inp ? parseFloat(inp.value) : NaN;
        if (isNaN(newPx) || newPx <= 0) { bToast("请输入有效的新限价"); return; }
      }
      m._busy = true;
      var tokenUrl = "/actions/confirm-token/" + encodeURIComponent(cfg.draftId) + "?action=" + encodeURIComponent(cfg.tokenAction) +
        (newPx != null ? "&limit_price=" + encodeURIComponent(String(newPx)) : "");
      fetch(tokenUrl, { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (tok) {
        if (!tok || !tok.ok || !tok.token) {
          bToast((tok && tok.error) || "无法签发一次性确认令牌");
          m._busy = false;
          return null;
        }
        var body = { confirmed: true, confirm_token: tok.token };
        if (newPx != null) body.limit_price = newPx;
        if (cfg.orderId) body.order_id = cfg.orderId;
        var hdrs = { "Content-Type": "application/json" };
        var meta = document.querySelector ? document.querySelector('meta[name="ibkr-csrf"]') : null;
        var csrf = meta && meta.getAttribute ? String(meta.getAttribute("content") || "").trim() : "";
        if (csrf) hdrs["X-CSRF-Token"] = csrf;
        return fetch(cfg.postUrl, {
          method: "POST",
          headers: hdrs,
          credentials: "same-origin",
          body: JSON.stringify(body)
        }).then(function (r2) { return r2.json(); });
      }).then(function (out) {
        m._busy = false;
        if (!out) return;
        m.classList.toggle("on", false);
        bToast(out.message || (out.ok ? "操作成功" : "操作未成功"));
        var curSym = ctx && ctx.stockSymbol ? ctx.stockSymbol() : "";
        if (curSym) paintBottom(curSym, ctx);
      }).catch(function () {
        m._busy = false;
        bToast("请求失败");
      });
    };
  }

  function handleBottomAction(btn, ctx) {
    var act = btn.getAttribute("data-bact") || "";
    var draftId = btn.getAttribute("data-did") || "";
    var sym = btn.getAttribute("data-sym") || (ctx && ctx.stockSymbol ? ctx.stockSymbol() : "");
    var side = btn.getAttribute("data-side-v") || "";
    var qty = btn.getAttribute("data-qty") || "";
    var otype = btn.getAttribute("data-otype") || "";
    var px = btn.getAttribute("data-px") || "";
    var oid = btn.getAttribute("data-oid") || "";
    if (!draftId) return;
    if (act === "veto-draft") {
      var vHdrs = { "Content-Type": "application/json" };
      var vMeta = document.querySelector ? document.querySelector('meta[name="ibkr-csrf"]') : null;
      var vCsrf = vMeta && vMeta.getAttribute ? String(vMeta.getAttribute("content") || "").trim() : "";
      if (vCsrf) vHdrs["X-CSRF-Token"] = vCsrf;
      fetch("/api/order-ticket/draft/" + encodeURIComponent(draftId) + "/veto", {
        method: "POST",
        headers: vHdrs,
        credentials: "same-origin"
      }).then(function (r) { return r.json(); }).then(function (out) {
        bToast((out && out.message) || "已撤销草稿");
        if (sym) paintBottom(sym, ctx);
      }).catch(function () { bToast("撤销草稿失败"); });
      return;
    }
    if (act === "confirm-draft") {
      openBottomConfirmModal({
        title: "确认提交待确认草稿",
        draftId: draftId,
        tokenAction: "submit",
        postUrl: "/api/order-ticket/draft/" + encodeURIComponent(draftId) + "/confirm",
        okText: "确认下单",
        danger: side === "SELL",
        rows: [
          ["标的", sym],
          ["方向", side],
          ["数量", qty + " 股"],
          ["类型", otype || "LMT"],
          ["价格", px || "--"]
        ]
      }, ctx);
      return;
    }
    if (act === "cancel-order") {
      openBottomConfirmModal({
        title: "确认撤销挂单",
        draftId: draftId,
        orderId: oid,
        tokenAction: "cancel",
        postUrl: "/api/order-ticket/order/" + encodeURIComponent(draftId) + "/cancel",
        okText: "确认撤单",
        danger: true,
        rows: [
          ["标的", sym],
          ["方向", side],
          ["数量", qty + " 股"],
          ["当前限价", px || "--"]
        ]
      }, ctx);
      return;
    }
    if (act === "amend-order") {
      openBottomConfirmModal({
        title: "修改挂单限价",
        draftId: draftId,
        orderId: oid,
        tokenAction: "amend",
        postUrl: "/api/order-ticket/order/" + encodeURIComponent(draftId) + "/amend",
        okText: "确认改价",
        danger: false,
        amendPrice: px && !isNaN(Number(px)) ? Number(px) : 0,
        rows: [
          ["标的", sym],
          ["方向", side],
          ["数量", qty + " 股"],
          ["原限价", px || "--"]
        ]
      }, ctx);
    }
  }

  function orderActionCell(row) {
    if (row.manual) return '<span class="b-tag">手动单(只读)</span>';
    if (!row.draft_id) return '<span class="b-tag">--</span>';
    var otype = String(row.order_type || "LMT").toUpperCase();
    var canAmend = otype === "LMT" || otype === "STP LMT" || otype === "LOC";
    var attrs = ' data-did="' + esc(row.draft_id) + '" data-sym="' + esc(row.symbol || "") + '" data-side-v="' + esc(row.side || "") +
      '" data-qty="' + esc(row.qty || "") + '" data-otype="' + esc(otype) + '" data-px="' + esc(row.limit_price == null ? "" : row.limit_price) +
      '" data-oid="' + esc(row.ib_order_id || "") + '"';
    var html = "";
    if (canAmend) html += '<button type="button" class="b-btn" data-bact="amend-order"' + attrs + ">改价</button>";
    html += '<button type="button" class="b-btn danger" data-bact="cancel-order"' + attrs + ">撤单</button>";
    return html;
  }

  function paintBottom(sym, ctx) {
    var tabs = $("b-tabs");
    var panel = $("b-panel");
    if (!tabs || !panel) return;
    var getBTab = ctx && ctx.getBTab ? ctx.getBTab : function () { return ""; };
    var bTab = getBTab();
    var names = ["交易", "当日订单", "历史订单", "持仓"];
    tabs.innerHTML = names.map(function (name) {
      return '<button type="button" class="bt' + (name === bTab ? " on" : "") + '" data-b="' + name + '">' + name + "</button>";
    }).join("");
    if (!bTab) { panel.innerHTML = bottomPlaceholder(); panel.classList.add("on"); return; }
    if (bTab === "持仓") { abortBottomFetch(); paintHoldings(sym, ctx); return; }
    panel.classList.add("on");
    abortBottomFetch();
    bottomCtrl = window.AbortController ? new AbortController() : null;
    var opts = { credentials: "same-origin" };
    if (bottomCtrl) opts.signal = bottomCtrl.signal;
    fetch("/api/snapshot", opts).then(function (res) { return res.ok ? res.json() : null; }).then(function (snap) {
      var curTab = getBTab();
      if (!snap || curTab === "" || curTab === "持仓") return;
      var rowsHtml = "";
      if (curTab === "交易") {
        var drafts = (snap.drafts_pending || []).filter(function (d) { return d && d.symbol === sym; });
        var opens = (snap.open_orders || []).filter(function (row) { return row && row.symbol === sym; });
        var parts = [];
        if (drafts.length) {
          var dRows = drafts.map(function (d) {
            var px = d.limit_price && Number(d.limit_price) > 0 ? fmtNum(d.limit_price, 2) : (d.order_type || "市价");
            var attrs = ' data-did="' + esc(d.id || "") + '" data-sym="' + esc(d.symbol || "") + '" data-side-v="' + esc(d.side || "") +
              '" data-qty="' + esc(d.qty || "") + '" data-otype="' + esc(d.order_type || "LMT") + '" data-px="' + esc(px) + '"';
            return '<tr data-symbol="' + esc(d.symbol || "") + '"><td>草稿 ' + esc(d.short_id || (d.id || "").slice(0, 6)) + "</td><td>" + esc(d.side || "") + "</td><td>" +
              esc(d.qty) + "</td><td>" + esc(d.order_type || "LMT") + "</td><td>" + esc(px) +
              '</td><td>待确认</td><td class="b-acts"><button type="button" class="b-btn primary" data-bact="confirm-draft"' + attrs +
              '>确认提交</button><button type="button" class="b-btn" data-bact="veto-draft"' + attrs + ">撤销草稿</button></td></tr>";
          }).join("");
          parts.push('<table class="b-tbl num"><tr><th>编号</th><th>方向</th><th>数量</th><th>类型</th><th>价格</th><th>状态</th><th>操作</th></tr>' + dRows + "</table>");
        }
        if (opens.length) {
          var oRows = opens.map(function (row) {
            var oPx = row.limit_price == null || row.limit_price === "" || Number(row.limit_price) <= 0 ? (row.order_type || "--") : fmtNum(row.limit_price, 2);
            return '<tr data-symbol="' + esc(row.symbol || "") + '"><td>' + esc(row.symbol) + "</td><td>" + esc(row.side) + "</td><td>" + esc(row.qty) + "</td><td>" +
              esc(row.order_type || "LMT") + "</td><td>" + esc(oPx) + "</td><td>" + esc(row.status) + '</td><td class="b-acts">' + orderActionCell(row) + "</td></tr>";
          }).join("");
          parts.push('<table class="b-tbl num"><tr><th>代码</th><th>方向</th><th>数量</th><th>类型</th><th>价格</th><th>状态</th><th>操作</th></tr>' + oRows + "</table>");
        }
        panel.innerHTML = parts.length ? parts.join("") : bottomPlaceholder();
      } else if (curTab === "当日订单") {
        rowsHtml = (snap.open_orders || []).filter(function (row) { return row.symbol === sym; }).map(function (row) {
          var oPx = row.limit_price == null || row.limit_price === "" || Number(row.limit_price) <= 0 ? (row.order_type || "--") : fmtNum(row.limit_price, 2);
          return '<tr data-symbol="' + esc(row.symbol || "") + '"><td>' + esc(row.symbol) + "</td><td>" + esc(row.side) + "</td><td>" + esc(row.qty) + "</td><td>" +
            esc(row.order_type || "LMT") + "</td><td>" + esc(oPx) + "</td><td>" + esc(row.status) + '</td><td class="b-acts">' + orderActionCell(row) + "</td></tr>";
        }).join("");
        panel.innerHTML = rowsHtml ? '<table class="b-tbl num"><tr><th>代码</th><th>方向</th><th>数量</th><th>类型</th><th>价格</th><th>状态</th><th>操作</th></tr>' + rowsHtml + "</table>" : bottomPlaceholder();
      } else {
        rowsHtml = (snap.executions_today || []).filter(function (row) { return row.symbol === sym; }).map(function (row) {
          return '<tr data-symbol="' + esc(row.symbol || "") + '"><td>' + esc(row.time || "--") + "</td><td>" + esc(row.symbol) + "</td><td>" + esc(row.side) + "</td><td>" + esc(row.qty) + "</td><td>" + esc(row.price == null || row.price === "" ? "--" : row.price) + "</td></tr>";
        }).join("");
        panel.innerHTML = rowsHtml ? "<table><tr><th>时间</th><th>代码</th><th>方向</th><th>数量</th><th>成交价</th></tr>" + rowsHtml + "</table>" : bottomPlaceholder();
      }
      panel.classList.add("on");
    }).catch(function (err) {
      if (err && err.name === "AbortError") return;
      var curTab = getBTab();
      if (curTab === "" || curTab === "持仓") return;
      panel.innerHTML = bottomPlaceholder();
      panel.classList.add("on");
    });
  }

  window.DeskAnalysis = {
    paneGrid: paneGrid,
    fillStockPane: fillStockPane,
    abortBottomFetch: abortBottomFetch,
    paintHoldings: paintHoldings,
    bottomPlaceholder: bottomPlaceholder,
    handleBottomAction: handleBottomAction,
    paintBottom: paintBottom,
    classifyNewsSentiment: classifyNewsSentiment,
    newsMatchesSymbol: newsMatchesSymbol,
    signedPctText: signedPctText
  };
})();
