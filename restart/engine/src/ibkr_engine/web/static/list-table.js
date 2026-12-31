/* 统一列表：排序（含绝对值）、各页分开的排序状态、搜索、盈亏筛选、导出 CSV、分组、合计行、千分位、数量 / 成本金额 / 市值 / 未实现盈亏截断小数（被截断的加灰蓝虚线，悬停看精确值）。
   列定义来自页面里的 #list-columns（Python 生成），这里不另写一套列名。绝对值排序只在列配置 abs_sort 的表头上开。 */
(function (root) {
  "use strict";

  var memory = {};
  var openGroups = {};
  var STALE_HINT = "超过 5 分钟或未收到每秒盈亏";
  var CLOSED_HINT = "休市，数值停在收盘，灰色显示";
  var sessionClosed = false;
  var lastPositions = null;

  function storageGet(key) {
    try {
      if (root.localStorage) return root.localStorage.getItem(key);
    } catch (err) {
      /* 隐私模式写不进时用内存 */
    }
    return Object.prototype.hasOwnProperty.call(memory, key) ? memory[key] : null;
  }

  function storageSet(key, value) {
    memory[key] = value;
    try {
      if (root.localStorage) root.localStorage.setItem(key, value);
    } catch (err) {
      /* 只留内存 */
    }
  }

  function sortStorageKey(pageId) {
    return "ibkr-list-sort:" + pageId;
  }

  function viewStorageKey(pageId) {
    return "ibkr-list-view:" + pageId;
  }

  function pnlStorageKey(pageId) {
    return "ibkr-list-pnl:" + pageId;
  }

  var PAGE_TITLES = {
    positions: "持仓",
    options: "期权",
    orders: "挂单",
    executions: "成交",
    drafts_done: "已处理草稿",
    picks: "选股",
    names: "名称对照",
  };

  function isEmpty(value) {
    if (value === null || value === undefined) return true;
    var text = String(value).trim();
    return text === "" || text === "—" || text === "-";
  }

  function compareValues(a, b, type) {
    if (type === "num") {
      var na = Number(a);
      var nb = Number(b);
      if (!isFinite(na) && !isFinite(nb)) return 0;
      if (!isFinite(na)) return 1;
      if (!isFinite(nb)) return -1;
      return na - nb;
    }
    return String(a).localeCompare(String(b), "zh-CN");
  }

  function sortRows(rows, key, dir, type) {
    var data = [];
    var totals = [];
    (rows || []).forEach(function (row) {
      if (row && row.is_total) totals.push(row);
      else data.push(row);
    });
    var absMode = dir === "abs";
    var sign = dir === "desc" ? -1 : 1;
    data.sort(function (left, right) {
      var a = left ? left[key] : null;
      var b = right ? right[key] : null;
      var aEmpty = isEmpty(a);
      var bEmpty = isEmpty(b);
      if (aEmpty && bEmpty) return 0;
      if (aEmpty) return 1;
      if (bEmpty) return -1;
      if (absMode && (type || "text") === "num") {
        var na = Math.abs(Number(a));
        var nb = Math.abs(Number(b));
        if (!isFinite(na) && !isFinite(nb)) return 0;
        if (!isFinite(na)) return 1;
        if (!isFinite(nb)) return -1;
        if (na === nb) return 0;
        return nb - na;
      }
      return sign * compareValues(a, b, type || "text");
    });
    return data.concat(totals);
  }

  function withCommas(text) {
    var neg = text.charAt(0) === "-";
    var body = neg ? text.slice(1) : text;
    var bits = body.split(".");
    bits[0] = bits[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
    return (neg ? "-" : "") + bits.join(".");
  }

  function formatQtyDisplay(qty) {
    var n = Number(qty);
    if (!isFinite(n)) return "—";
    return withCommas(String(Math.trunc(n)));
  }

  function formatQtyFull(qty) {
    var n = Number(qty);
    if (!isFinite(n)) return "";
    var text = n.toFixed(8).replace(/0+$/, "").replace(/\.$/, "");
    return text || "0";
  }

  // #46 第 1–5 条：数量、成本金额、市值、未实现盈亏截断小数，不四舍五入。
  // 先 toFixed(8) 理掉浮点尾巴（121.8 × 100 = 12180.000000000002 算精确），和 listfmt.trunc_parts 同一口径。
  // 返回 { shown: "3,023", exact: "3023.909", cut: true }；-0.4 显示 "0"，虚线悬停仍给精确值。
  function truncParts(value) {
    if (value === null || value === undefined || value === "") return { shown: "—", exact: "", cut: false };
    var n = Number(value);
    if (!isFinite(n)) return { shown: "—", exact: "", cut: false };
    var fixed = n.toFixed(8);
    var clean = Number(fixed);
    var whole = Math.trunc(clean);
    var exact = fixed.replace(/0+$/, "").replace(/\.$/, "");
    if (exact === "" || exact === "-0") exact = "0";
    return {
      shown: whole === 0 ? "0" : (clean < 0 ? "-" : "") + withCommas(String(Math.abs(whole))),
      exact: exact,
      cut: clean !== whole,
    };
  }

  // 只有真的截掉了小数才加灰蓝虚线（.trunc）和悬停精确值；精确数字原样显示。文字颜色由单元格决定。
  function truncHtml(value, stale, hint) {
    var parts = truncParts(value);
    var inner = esc(parts.shown);
    var tipName = hint || (sessionClosed ? CLOSED_HINT : STALE_HINT);
    if (parts.cut) {
      var tip = parts.exact + (stale ? "（" + tipName + "）" : "");
      inner = '<span class="trunc" title="' + esc(tip) + '">' + esc(parts.shown) + "</span>";
    }
    if (stale) return '<span class="stale" title="' + esc(tipName) + '">' + inner + "</span>";
    return inner;
  }

  function formatMoney(value) {
    if (value === null || value === undefined || value === "") return "—";
    var n = Number(value);
    if (!isFinite(n)) return "—";
    var neg = n < 0;
    var abs = Math.abs(n).toFixed(2);
    return withCommas((neg ? "-" : "") + abs);
  }

  function formatPct(fraction, digits) {
    if (fraction === null || fraction === undefined || fraction === "") return "—";
    var n = Number(fraction);
    if (!isFinite(n)) return "—";
    return (n * 100).toFixed(digits == null ? 2 : digits) + "%";
  }

  function pnlClass(value) {
    var n = Number(value);
    if (!isFinite(n) || n === 0) return "";
    return n > 0 ? "pnl-up" : "pnl-down";
  }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function nextSortDir(current, key, absEnabled) {
    if (!current || current.key !== key) return "asc";
    if (current.dir === "asc") return "desc";
    if (current.dir === "desc" && absEnabled) return "abs";
    return "asc";
  }

  function sortSuffix(dir) {
    if (dir === "abs") return " ▼|x|";
    if (dir === "desc") return " ▼";
    return " ▲";
  }

  function ariaSort(dir) {
    if (dir === "abs") return "other";
    if (dir === "desc") return "descending";
    return "ascending";
  }

  function readSort(pageId) {
    var raw = storageGet(sortStorageKey(pageId));
    if (!raw) return null;
    try {
      var parsed = JSON.parse(raw);
      if (parsed && parsed.key) return parsed;
    } catch (err) {
      return null;
    }
    return null;
  }

  function writeSort(pageId, state) {
    storageSet(sortStorageKey(pageId), JSON.stringify(state));
  }

  function readView(pageId) {
    return storageGet(viewStorageKey(pageId)) || "flat";
  }

  function writeView(pageId, mode) {
    storageSet(viewStorageKey(pageId), mode === "underlying" ? "underlying" : "flat");
  }

  function segmentStorageKey() {
    return "ibkr-list-seg:positions";
  }

  function readSegment() {
    var value = storageGet(segmentStorageKey());
    if (value === "stock" || value === "option") return value;
    return "all";
  }

  function writeSegment(mode) {
    storageSet(segmentStorageKey(), mode === "stock" || mode === "option" ? mode : "all");
  }

  function rowsForSegment(rows, segment) {
    return (rows || []).filter(function (row) {
      if (!row || row.is_total) return false;
      if (segment === "stock") return !isOptionRow(row);
      if (segment === "option") return isOptionRow(row);
      return true;
    });
  }

  function readPnl(pageId) {
    var value = storageGet(pnlStorageKey(pageId));
    if (value === "profit" || value === "loss") return value;
    return "all";
  }

  function writePnl(pageId, mode) {
    storageSet(pnlStorageKey(pageId), mode === "profit" || mode === "loss" ? mode : "all");
  }

  function rowText(row) {
    var keys = [
      "symbol",
      "display_name",
      "name",
      "name_zh",
      "name_en",
      "long_name",
      "zh",
      "en",
      "contract",
      "contract_label",
      "local_symbol",
      "side",
      "status",
      "match_zh",
      "source_zh",
      "reason",
      "state_zh",
      "side_qty",
      "qty",
      "bucket",
      "headquarters",
      "ceo",
      "industry",
      "exec_id",
      "time",
      "right",
      "expiry",
    ];
    var text = keys
      .map(function (key) {
        return row && row[key] != null ? String(row[key]) : "";
      })
      .join("\n");
    if (isOptionRow(row)) text += "\n" + optionLabel(row);
    return text.toLowerCase();
  }

  function filterActive(filter) {
    if (!filter) return false;
    if (filter.q) return true;
    if (filter.symbol) return true;
    return !!(filter.pnl && filter.pnl !== "all");
  }

  function filterRows(rows, filter) {
    filter = filter || {};
    var q = String(filter.q || "").trim().toLowerCase();
    var pnl = filter.pnl || "all";
    var symbol = filter.symbol || "";
    return (rows || []).filter(function (row) {
      if (!row || row.is_total || row.kind === "group") return false;
      if (symbol && String(row.symbol || "") !== symbol) return false;
      if (pnl === "profit" || pnl === "loss") {
        if (isEmpty(row.unrealized_pnl)) return false;
        var n = Number(row.unrealized_pnl);
        if (!isFinite(n) || n === 0) return false;
        if (pnl === "profit" && n <= 0) return false;
        if (pnl === "loss" && n >= 0) return false;
      }
      if (q && rowText(row).indexOf(q) < 0) return false;
      return true;
    });
  }

  function viewRows(rows, filter, sort) {
    var list = filterRows(rows || [], filter || {});
    if (sort && sort.key) list = sortRows(list, sort.key, sort.dir, sort.type || "text");
    return { rows: list, total: totalsOf(list) };
  }

  function currentFilter(pageId) {
    var q = "";
    if (root.document) {
      var input = root.document.querySelector('[data-list-search="' + pageId + '"]');
      if (input) q = String(input.value || "").trim().toLowerCase();
    }
    var symbol = "";
    if (pageId === "options") {
      try {
        symbol = root.sessionStorage ? root.sessionStorage.getItem("ibkr-list-filter:options") || "" : "";
      } catch (err) {
        symbol = "";
      }
    }
    return { q: q, pnl: readPnl(pageId), symbol: symbol };
  }

  function csvEscape(value) {
    var text = value == null ? "" : String(value);
    if (/[",\r\n]/.test(text)) return '"' + text.replace(/"/g, '""') + '"';
    return text;
  }

  // 防表格公式注入：= + - @ 以及制表符、回车开头的文字，前面加单引号，Excel / Numbers 不会当公式执行。
  // 数字列里真正的数字（含负数）不改。
  var CSV_NUMBER = /^-?\d+(\.\d+)?$/;

  function csvSafeText(value) {
    var text = value == null ? "" : String(value);
    if (/^[=+\-@\t\r]/.test(text)) return "'" + text;
    return text;
  }

  function plainNumber(value) {
    if (value == null) return "";
    var raw = String(value).trim();
    if (raw === "" || raw === "—" || raw === "-") return "";
    var normalized = raw.replace(/,/g, "");
    if (!/^-?\d/.test(normalized)) return raw;
    var n = Number(normalized);
    if (!isFinite(n)) return raw;
    var text = String(n);
    if (/e/i.test(text) || (text.indexOf(".") >= 0 && text.length > 12)) {
      text = n.toFixed(10).replace(/0+$/, "").replace(/\.$/, "");
    }
    return text;
  }

  function hktParts(now) {
    var date = now || new Date();
    var fmt = new Intl.DateTimeFormat("sv-SE", {
      timeZone: "Asia/Hong_Kong",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    });
    var parts = {};
    fmt.formatToParts(date).forEach(function (part) {
      parts[part.type] = part.value;
    });
    return {
      date: parts.year + "-" + parts.month + "-" + parts.day,
      time: String(parts.hour || "00").padStart(2, "0") + String(parts.minute || "00").padStart(2, "0") + String(parts.second || "00").padStart(2, "0"),
    };
  }

  function csvFilename(title, now) {
    var parts = hktParts(now);
    return String(title || "列表") + "_" + parts.date + "_" + parts.time + "_HKT.csv";
  }

  function buildCsv(spec) {
    spec = spec || {};
    var headers = spec.headers || [];
    var numeric = spec.numeric || [];
    var lines = [
      headers
        .map(function (h) {
          return csvEscape(csvSafeText(h));
        })
        .join(","),
    ];
    (spec.rows || []).forEach(function (row) {
      var cells = [];
      for (var i = 0; i < headers.length; i++) {
        var value = row[i];
        if (numeric[i]) value = plainNumber(value);
        var text = value == null ? "" : String(value);
        if (!(numeric[i] && CSV_NUMBER.test(text))) text = csvSafeText(text);
        cells.push(csvEscape(text));
      }
      lines.push(cells.join(","));
    });
    return { filename: csvFilename(spec.title || "列表", spec.now), text: "\uFEFF" + lines.join("\r\n") };
  }

  var MONEY_KEYS = ["market_value", "cost_amount", "unrealized_pnl", "daily_pnl"];

  // 外币行换成美元再加总；有一行没有汇率，金额合计就不给
  function usdRows(rows) {
    return rows.map(function (row) {
      if (!row || !("fx_to_usd" in row)) return row;
      var out = Object.assign({}, row, { cost_amount: rowCost(row) });
      MONEY_KEYS.forEach(function (k) {
        out[k] = row.fx_to_usd && !isEmpty(out[k]) ? Number(out[k]) * row.fx_to_usd : null;
      });
      return out;
    });
  }

  function hideWithoutRate(total, rows) {
    if (rows.some(function (row) { return row && "fx_to_usd" in row && !row.fx_to_usd; })) {
      MONEY_KEYS.concat("unrealized_pnl_pct").forEach(function (k) { total[k] = null; });
    }
    return total;
  }

  function sumKey(rows, key) {
    var total = 0;
    rows.forEach(function (row) {
      var n = Number(row ? row[key] : NaN);
      if (isFinite(n)) total += n;
    });
    return total;
  }

  function sumOptional(rows, key) {
    var seen = false;
    var total = 0;
    rows.forEach(function (row) {
      if (!row || isEmpty(row[key])) return;
      var n = Number(row[key]);
      if (!isFinite(n)) return;
      seen = true;
      total += n;
    });
    return seen ? total : null;
  }

  function rangeSource(children) {
    var stock = null;
    var any = null;
    (children || []).forEach(function (child) {
      if (!child) return;
      if (!any) any = child;
      if (!stock && child.sec_type !== "OPT") stock = child;
    });
    return stock || any || {};
  }

  function groupByUnderlying(rows) {
    var buckets = {};
    var order = [];
    (rows || []).forEach(function (row) {
      if (!row || row.is_total) return;
      var symbol = String(row.symbol || "");
      if (!buckets[symbol]) {
        buckets[symbol] = [];
        order.push(symbol);
      }
      buckets[symbol].push(row);
    });
    return order.map(function (symbol) {
      var children = buckets[symbol];
      var name = "";
      children.forEach(function (child) {
        if (!name && child.sec_type !== "OPT" && child.display_name) name = child.display_name;
      });
      if (!name) {
        children.forEach(function (child) {
          if (!name && child.display_name) name = child.display_name;
        });
      }
      var groupCost = 0;
      var groupBase = 0;
      var usd = usdRows(children);
      usd.forEach(function (child) {
        var c = rowCost(child);
        if (c != null) {
          groupCost += c;
          groupBase += Math.abs(c);
        }
      });
      var groupUnreal = sumKey(usd, "unrealized_pnl");
      return hideWithoutRate({
        kind: "group",
        is_total: false,
        symbol: symbol,
        display_name: name,
        market_value: sumKey(usd, "market_value"),
        cost_amount: groupCost,
        unrealized_pnl: groupUnreal,
        unrealized_pnl_pct: groupBase > 1e-9 ? groupUnreal / groupBase : null,
        daily_pnl: sumOptional(usd, "daily_pnl"),
        weight_pct: sumOptional(children, "weight_pct"),
        market_value_stale: children.some(function (child) {
          return !!child.market_value_stale;
        }),
        daily_pnl_stale: children.some(function (child) {
          return !!child.daily_pnl_stale;
        }),
        day_range: rangeSource(children).day_range,
        day_range_high: rangeSource(children).day_range_high,
        day_range_title: rangeSource(children).day_range_title,
        day_range_zone: rangeSource(children).day_range_zone,
        children: children,
      }, usd);
    });
  }

  // 成本金额（带符号，#118）= |averageCost × 数量|，空头为负，使 市值 − 总成本 = 盈亏。期权 averageCost 已含乘数，不再乘。
  // 不管快照里的 cost_amount 是正是负，一律按数量的正负定符号。
  function rowCost(row) {
    if (!row) return null;
    var c = null;
    if (!isEmpty(row.cost_amount)) {
      c = Math.abs(Number(row.cost_amount));
    } else {
      var a = Number(row.avg_cost);
      var q = Number(row.qty);
      if (isFinite(a) && isFinite(q) && !isEmpty(row.avg_cost) && !isEmpty(row.qty)) c = Math.abs(a * q);
    }
    if (c == null || !isFinite(c)) return null;
    return Number(row.qty) < 0 ? -c : c;
  }

  // |成本|：盈亏百分比的分母，和改符号之前一样。
  function rowCostAbs(row) {
    var c = rowCost(row);
    return c == null ? null : Math.abs(c);
  }

  // labelOptions：表里不列期权行（持仓平铺），但合计含期权时标签写明。
  function totalsOf(rows, labelOptions) {
    var data = usdRows((rows || []).filter(function (row) {
      return row && !row.is_total && row.kind !== "group";
    }));
    var daily = sumOptional(data, "daily_pnl");
    var cost = 0;
    var costBase = 0;
    data.forEach(function (row) {
      var c = rowCost(row);
      if (c != null) {
        cost += c;
        costBase += Math.abs(c);
      }
    });
    var unreal = sumKey(data, "unrealized_pnl");
    var hasOption = data.some(function (row) {
      return row.sec_type === "OPT";
    });
    return hideWithoutRate({
      is_total: true,
      symbol: "合计",
      label: labelOptions && hasOption ? "合计（含期权）" : "合计",
      has_option: hasOption,
      market_value: sumKey(data, "market_value"),
      cost_amount: cost,
      unrealized_pnl: unreal,
      unrealized_pnl_pct: costBase > 1e-9 ? unreal / costBase : null,
      daily_pnl: daily,
      weight_pct: sumOptional(data, "weight_pct"),
      market_value_stale: data.some(function (row) {
        return !!row.market_value_stale;
      }),
      daily_pnl_stale:
        daily == null ||
        data.some(function (row) {
          return !!row.daily_pnl_stale;
        }),
    }, data);
  }

  function columnSpec() {
    if (!root.document) return {};
    var el = root.document.getElementById("list-columns");
    if (!el) return {};
    try {
      return JSON.parse(el.textContent || "{}");
    } catch (err) {
      return {};
    }
  }

  function embeddedRows() {
    if (!root.document) return [];
    var el = root.document.getElementById("list-rows-positions");
    if (!el) return [];
    try {
      return JSON.parse(el.textContent || "[]");
    } catch (err) {
      return [];
    }
  }

  function positionSource(snap) {
    if (snap && snap.positions) return snap.positions;
    if (root.PanelRender && root.PanelRender.lastSnap && root.PanelRender.lastSnap.positions) {
      return root.PanelRender.lastSnap.positions;
    }
    if (lastPositions) return lastPositions;
    return embeddedRows();
  }

  function withBadges(rows) {
    var opt = {};
    rows.forEach(function (row) {
      if (row && row.sec_type === "OPT") opt[row.symbol] = true;
    });
    return rows.map(function (row) {
      var copy = {};
      Object.keys(row || {}).forEach(function (key) {
        copy[key] = row[key];
      });
      copy.has_option = !!(row && row.sec_type !== "OPT" && opt[row.symbol]);
      copy.is_total = false;
      // #118 空头总成本为负
      if (!isEmpty(copy.cost_amount)) {
        var signed = rowCost(copy);
        if (signed != null) copy.cost_amount = signed;
      }
      return copy;
    });
  }

  function sortState(pageId, spec) {
    var saved = readSort(pageId);
    if (saved && saved.key) return saved;
    if (spec && spec.default_sort && spec.default_sort.key) {
      var key = spec.default_sort.key;
      return { key: key, dir: spec.default_sort.dir || "desc", type: typeFor(spec.columns, key) };
    }
    return null;
  }

  function typeFor(columns, key) {
    for (var i = 0; i < columns.length; i++) {
      var col = columns[i];
      if ((col.sort_key || col.key) === key) return col.sort_type || "text";
    }
    return "text";
  }

  function staleHint(row) {
    if (row && row.stale_hint) return row.stale_hint;
    if (sessionClosed) return CLOSED_HINT;
    return STALE_HINT;
  }

  function staleWrap(shown, stale, hint) {
    if (!stale) return esc(shown);
    return '<span class="stale" title="' + esc(hint || STALE_HINT) + '">' + esc(shown) + "</span>";
  }

  // 周末 / Gateway 断开时，列表空着要说明原因（#52 第一版顺带）。
  var DOWN_TEXT = "未连接 IB Gateway（周末或断开），暂无数据";
  var GATEWAY_PAGES = { positions: true, options: true, orders: true };
  var gatewayDown = false;

  // 个股详情页链接（#52）：#stock/代码，期权行带 ?s=options 定位到持仓里的期权部分。
  function stockHref(symbol, section) {
    var sym = String(symbol || "").trim().toUpperCase().replace(/ /g, ".");
    if (!sym) return "";
    return "#stock/" + encodeURIComponent(sym) + (section ? "?s=" + encodeURIComponent(section) : "");
  }

  function stockLink(symbol, inner, section, title) {
    var href = stockHref(symbol, section);
    if (!href) return inner;
    return (
      '<a class="stock-link" href="' +
      esc(href) +
      '" title="' +
      esc(title || "打开 " + String(symbol || "").trim() + " 详情页") +
      '">' +
      inner +
      "</a>"
    );
  }

  function isOptionRow(row) {
    return String((row && row.sec_type) || "").toUpperCase() === "OPT";
  }

  // 美东日历日，YYYY-MM-DD。夏令时按 America/New_York 切换。
  function easternDateString(now) {
    var date = now instanceof Date ? now : new Date(now || Date.now());
    if (!isFinite(date.getTime())) return "";
    try {
      return new Intl.DateTimeFormat("en-CA", {
        timeZone: "America/New_York",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
      }).format(date);
    } catch (err) {
      return "";
    }
  }

  function ymdParts(iso) {
    var matched = String(iso || "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (!matched) return null;
    var year = Number(matched[1]);
    var month = Number(matched[2]);
    var day = Number(matched[3]);
    if (month < 1 || month > 12 || day < 1 || day > 31) return null;
    var utc = Date.UTC(year, month - 1, day);
    var check = new Date(utc);
    if (check.getUTCFullYear() !== year || check.getUTCMonth() !== month - 1 || check.getUTCDate() !== day) return null;
    return { y: year, m: month, d: day, utc: utc };
  }

  function parseExpiry(value) {
    var text = String(value || "").trim();
    var iso = text.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (iso) return iso[1] + "-" + iso[2] + "-" + iso[3];
    var compact = text.match(/^(\d{4})(\d{2})(\d{2})/);
    if (compact) return compact[1] + "-" + compact[2] + "-" + compact[3];
    return "";
  }

  // 到期日减美东今天。today 是 YYYY-MM-DD；不传就用现在的美东日期。到期当天是 0。
  function daysToExpiry(expiry, today) {
    var exp = ymdParts(parseExpiry(expiry));
    if (!exp) return null;
    var base = ymdParts(today || easternDateString(new Date()));
    if (!base) return null;
    return Math.round((exp.utc - base.utc) / 86400000);
  }

  function strikeText(strike) {
    var n = Number(strike);
    if (!isFinite(n) || n === 0) return "";
    var text = String(n);
    if (text.indexOf("e") >= 0 || text.indexOf("E") >= 0) {
      text = n.toFixed(8).replace(/0+$/, "").replace(/\.$/, "");
    }
    return text;
  }

  function rightLetter(right) {
    var value = String(right || "").trim().toUpperCase();
    if (value === "C" || value === "CALL") return "C";
    if (value === "P" || value === "PUT") return "P";
    return "";
  }

  // #118 峰哥 2026-10-05 定：OCC 风格短写，不带中文，如 NOK 10-9 11C、AAPL 10-16 182.5P。
  // 月、日不补 0；行权价去掉末尾 .0；C = 看涨，P = 看跌。到期年不是美东今年时前面加两位年份：TSLA 27-1-15 400C。
  function optionLabel(row, today) {
    if (!isOptionRow(row)) return "";
    var symbol = String(row.symbol || "").trim();
    var exp = ymdParts(parseExpiry(row.expiry));
    var base = ymdParts(today || easternDateString(new Date()));
    var dateText = "";
    if (exp) {
      var yy = ("0" + (exp.y % 100)).slice(-2);
      dateText = (base && exp.y !== base.y ? yy + "-" : "") + exp.m + "-" + exp.d;
    }
    return [symbol, dateText, strikeText(row.strike) + rightLetter(row.right)].filter(Boolean).join(" ");
  }

  function rawOptionCode(row) {
    return String((row && (row.local_symbol || row.contract_label)) || "").trim();
  }

  function multiplierOf(row) {
    var n = Number(row && row.multiplier);
    if (!isFinite(n) || n <= 0) return null;
    return n;
  }

  function formatMultiplier(value) {
    var n = Number(value);
    if (!isFinite(n) || n <= 0) return "";
    if (Math.abs(n - Math.round(n)) < 1e-9) return String(Math.round(n));
    var text = String(n);
    if (text.indexOf("e") >= 0 || text.indexOf("E") >= 0) text = n.toFixed(8).replace(/0+$/, "").replace(/\.$/, "");
    return text;
  }

  // 期权均价按每股。乘数缺失时返回 null，调用方不要自己除。
  function perShareAvg(row) {
    if (!isOptionRow(row)) return null;
    var cost = Number(row.avg_cost);
    var mult = multiplierOf(row);
    if (!isFinite(cost) || mult == null) return null;
    return cost / mult;
  }

  function optionAvgHtml(row) {
    var cost = row.avg_cost;
    if (cost == null || cost === "") return "—";
    var per = perShareAvg(row);
    if (per == null) {
      return '<span class="hover-tip" title="乘数未确认，显示的是每张成本">' + esc(formatMoney(cost)) + "</span>";
    }
    var tip = "每张成本 " + formatMoney(cost) + "，乘数 " + formatMultiplier(row.multiplier);
    return '<span class="hover-tip" title="' + esc(tip) + '">' + esc(formatMoney(per)) + "</span>";
  }

  var DTE_SOON_DAYS = 3;

  function greekHtml(row, key) {
    if (!isOptionRow(row)) return "—";
    var value = row[key];
    if (value == null || value === "") return "—";
    var n = Number(value);
    if (!isFinite(n)) return "—";
    var text = n.toFixed(4).replace(/0+$/, "").replace(/\.$/, "");
    if (text === "" || text === "-0") text = "0";
    return esc(text);
  }

  function optionOnlyHtml(row, key, type) {
    if (!isOptionRow(row)) return "—";
    if (type === "contract") {
      var text = contractText(row);
      return esc(text || "—");
    }
    var shown = formatMultiplier(row[key]);
    return esc(shown || "—");
  }

  function dteHtml(row) {
    if (!isOptionRow(row)) return "—";
    var days = daysToExpiry(row.expiry);
    if (days == null) return "—";
    var tip = days === 0 ? "到期日当天（美东）" : days < 0 ? "已过到期日（美东）" : "按美东日期计算";
    return '<span title="' + esc(tip) + '">' + esc(String(days)) + "</span>";
  }

  function dteClass(row) {
    if (!isOptionRow(row)) return "";
    var days = daysToExpiry(row.expiry);
    if (days == null) return "";
    if (days < 0) return " dte-past";
    if (days <= DTE_SOON_DAYS) return " dte-soon";
    return "";
  }

  function productHtml(row, badge, option, child) {
    var opt = !!(option || isOptionRow(row));
    var raw = opt ? rawOptionCode(row) : "";
    var code = opt ? optionLabel(row) || row.symbol || "" : row.symbol || "";
    var name = String(row.display_name || "").trim() || "—";
    var extra = "";
    if (badge && row.has_option) {
      extra = '<a class="opt-badge" href="#positions" data-option-symbol="' + esc(row.symbol) + '">期</a>';
    }
    // 「期」只打在按标的的期权子行上。平铺的期权行靠可读产品名区分。
    var mark = child && opt ? '<span class="opt-mark">期</span>' : "";
    var symbolInner =
      '<span class="product-symbol"' + (raw ? ' title="' + esc(raw) + '"' : "") + ">" + esc(code) + "</span>";
    return (
      mark +
      stockLink(row.symbol, symbolInner, opt ? "options" : "", raw) +
      stockLink(
        row.symbol,
        '<span class="product-name" title="' + esc(name) + '">' + esc(name) + "</span>",
        opt ? "options" : "",
        name
      ) +
      extra
    );
  }

  function orderActionsHtml(row) {
    if (!row || row.manual || !row.can_act || !row.draft_id) return "";
    var common =
      ' data-confirm-for="' +
      esc(row.draft_id) +
      '" data-symbol="' +
      esc(row.symbol) +
      '" data-side="' +
      esc(row.side) +
      '" data-qty="' +
      esc(row.qty) +
      '" data-type="' +
      esc(row.order_type || "LMT") +
      '" data-price="' +
      esc(row.limit_price) +
      '" data-stop-price="' +
      esc(row.stop_price || "") +
      '" data-sec-type="' +
      esc(row.sec_type || "STK") +
      '" data-expiry="' +
      esc(row.expiry || "") +
      '" data-strike="' +
      esc(row.strike || "") +
      '" data-right="' +
      esc(row.right || "") +
      '" data-tif="' +
      esc(row.tif || "DAY") +
      '" data-notional="' +
      esc(row.notional_usd) +
      '" data-order-id="' +
      esc(row.ib_order_id || "") +
      '" data-children="' +
      esc((row.child_order_ids || []).join("、")) +
      '"';
    var amend =
      row.draft_state === "FILLED"
        ? ""
        : '<button type="button" class="btn"' + common + ' data-action="amend">确认改价</button>';
    return (
      '<button type="button" class="btn danger"' +
      common +
      ' data-action="cancel">确认撤单</button>' +
      amend
    );
  }

  function cellHtml(col, row, badge, child) {
    var key = col.key;
    var type = col.type;
    if (type === "product") return productHtml(row, badge, false, child);
    if (type === "product_opt") return productHtml(row, false, true, false);
    var trunc = col.trunc === "1";
    if (type === "dte") return dteHtml(row);
    if (type === "greek") return greekHtml(row, key);
    if (type === "contract" || type === "multiplier") return optionOnlyHtml(row, key, type);
    if (type === "qty") return trunc ? truncHtml(row.qty, false) : esc(formatQtyFull(row.qty) || "—");
    if (type === "money" && key === "avg_cost" && isOptionRow(row)) return optionAvgHtml(row);
    if (type === "money") return trunc ? truncHtml(row[key], false) : esc(formatMoney(row[key]));
    if (type === "money_stale") {
      if (trunc) return truncHtml(row[key], !!row.market_value_stale, staleHint(row));
      return staleWrap(formatMoney(row[key]), !!row.market_value_stale, staleHint(row));
    }
    if (type === "pnl") return trunc ? truncHtml(row[key], false) : esc(formatMoney(row[key]));
    if (type === "pnl_stale") {
      if (row[key] == null || row[key] === "") return staleWrap("—", true, staleHint(row));
      return staleWrap(formatMoney(row[key]), !!row.daily_pnl_stale, staleHint(row));
    }
    if (type === "pct1") return esc(formatPct(row[key], 1));
    if (type === "pct1_stale") {
      if (row[key] == null || row[key] === "") return staleWrap("—", true, staleHint(row));
      return staleWrap(formatPct(row[key], 1), !!row.daily_pnl_stale, staleHint(row));
    }
    if (type === "pct2") return esc(formatPct(row[key], 2));
    if (type === "price") {
      var delayed = row.delayed ? ' <span class="pill warn">延时</span>' : "";
      return esc(formatMoney(row[key])) + delayed;
    }
    if (type === "day_range") return esc(row.day_range || "—");
    if (type === "num") {
      if (row[key] == null || row[key] === "") return "—";
      var n = Number(row[key]);
      if (!isFinite(n)) return esc(row[key]);
      if (Math.abs(n - Math.round(n)) < 1e-9) return esc(withCommas(String(Math.round(n))));
      return esc(withCommas(String(Math.round(n * 10000) / 10000)));
    }
    if (type === "order_actions") return orderActionsHtml(row);
    var text = row[key];
    if (text == null || text === "") text = "—";
    if (key === "symbol" && text !== "—" && !row.is_total) return stockLink(text, esc(text), "");
    return esc(text);
  }

  function cellClass(col, row) {
    var type = col.type;
    if (type === "pnl" || type === "pnl_stale") {
      var tone = col.trunc === "1" && truncParts(row[col.key]).shown === "0" ? "" : pnlClass(row[col.key]);
      return "num mono pnl-amt " + tone;
    }
    if (type === "pct1" || type === "pct1_stale") return "num mono pnl-pct " + pnlClass(row[col.key]);
    if (type === "dte") return "num mono" + dteClass(row);
    if (type === "greek" || type === "multiplier") return "num mono";
    if (type === "day_range") {
      var zone = row.day_range_zone || "";
      return "num mono" + (zone && zone !== "inside" ? " range-" + zone.replace(/_/g, "-") : "");
    }
    if (col.align === "num" || type === "money" || type === "money_stale" || type === "price" || type === "qty" || type === "num" || type === "pct2") {
      return "num mono";
    }
    return "";
  }

  function dataV(col, row) {
    if (col.type === "dte") {
      if (!isOptionRow(row)) return "";
      var days = daysToExpiry(row.expiry);
      return days == null ? "" : String(days);
    }
    if (col.type === "greek" || col.type === "multiplier") {
      if (!isOptionRow(row)) return "";
    }
    if (col.type === "contract") {
      if (!isOptionRow(row)) return "";
      return contractText(row);
    }
    var key = col.sort_key || col.key;
    if (col.type === "product" || col.type === "product_opt") key = "symbol";
    if (key === "avg_cost" && isOptionRow(row)) {
      var per = perShareAvg(row);
      if (per != null) return String(per);
    }
    var raw = row[key];
    if (col.sort_type === "num") {
      if (raw == null || raw === "") return "";
      var n = Number(raw);
      return isFinite(n) ? String(n) : "";
    }
    return raw == null ? "" : String(raw);
  }

  function renderCells(columns, row, badge, child) {
    return columns
      .map(function (col) {
        var cls = cellClass(col, row);
        var sortKey = col.type === "product" || col.type === "product_opt" ? "symbol" : col.sort_key || col.key;
        var sortType = col.sort_type || "text";
        var title = "";
        if (col.type === "day_range") title = ' title="' + esc(row.day_range_title || "") + '"';
        return (
          "<td" +
          (cls ? ' class="' + cls + '"' : "") +
          title +
          ' data-k="' +
          esc(sortKey) +
          '" data-type="' +
          esc(sortType) +
          '" data-v="' +
          esc(dataV(col, row)) +
          '">' +
          cellHtml(col, row, badge, child) +
          "</td>"
        );
      })
      .join("");
  }

  function renderRow(columns, row, badge, extra) {
    var key = rowFlashKey(row);
    var flash = flashDecor(key);
    var execAttr = row && row.exec_id ? ' data-exec="' + esc(row.exec_id) + '"' : "";
    var child = !!(extra && String(extra).indexOf("list-child") >= 0);
    var cls = "list-row" + (isOptionRow(row) ? " is-option" : "") + (extra ? " " + extra : "") + flash.cls;
    return (
      '<tr class="' +
      cls +
      '" data-symbol="' +
      esc(row.symbol || "") +
      '"' +
      (key ? ' data-key="' + esc(key) + '"' : "") +
      flash.style +
      execAttr +
      ">" +
      renderCells(columns, row, badge, child) +
      "</tr>"
    );
  }

  var TOTAL_PNL_LABEL_HTML = '<span class="total-pnl-label">未实现盈亏</span> ';

  function totalCells(columns, total) {
    return columns
      .map(function (col) {
        var key = col.key;
        var sortKey = col.sort_key || key;
        if (key === "product" || col.type === "product" || col.type === "product_opt") {
          var label = total.label || "合计";
          return '<td data-k="symbol" data-type="text" data-v="' + esc(label) + '" class="list-total-label">' + esc(label) + "</td>";
        }
        if (key === "cost_amount") {
          return (
            '<td class="num mono" data-k="cost_amount" data-type="num" data-v="' +
            esc(total.cost_amount == null ? "" : total.cost_amount) +
            '">' +
            (col.trunc === "1" ? truncHtml(total.cost_amount, false) : esc(formatMoney(total.cost_amount))) +
            "</td>"
          );
        }
        if (key === "unrealized_pnl_pct") {
          return (
            '<td class="num mono pnl-pct ' +
            pnlClass(total.unrealized_pnl_pct) +
            '" data-k="unrealized_pnl_pct" data-type="num" data-v="' +
            esc(total.unrealized_pnl_pct == null ? "" : total.unrealized_pnl_pct) +
            '">' +
            esc(formatPct(total.unrealized_pnl_pct, 1)) +
            "</td>"
          );
        }
        if (key === "market_value") {
          return (
            '<td class="num mono" data-k="market_value" data-type="num" data-v="' +
            esc(total.market_value == null ? "" : total.market_value) +
            '">' +
            (col.trunc === "1"
              ? truncHtml(total.market_value, !!total.market_value_stale, staleHint(total))
              : staleWrap(formatMoney(total.market_value), !!total.market_value_stale, staleHint(total))) +
            "</td>"
          );
        }
        if (key === "unrealized_pnl") {
          var unrealTone = col.trunc === "1" && truncParts(total.unrealized_pnl).shown === "0" ? "" : pnlClass(total.unrealized_pnl);
          // #118：合计行的未实现盈亏放大加粗，前面写「未实现盈亏」；涨绿跌红。
          return (
            '<td class="num mono pnl-amt total-pnl ' +
            unrealTone +
            '" data-k="unrealized_pnl" data-type="num" data-v="' +
            esc(total.unrealized_pnl == null ? "" : total.unrealized_pnl) +
            '">' +
            TOTAL_PNL_LABEL_HTML +
            '<span class="total-pnl-num">' +
            (col.trunc === "1" ? truncHtml(total.unrealized_pnl, false) : esc(formatMoney(total.unrealized_pnl))) +
            "</span></td>"
          );
        }
        if (key === "daily_pnl") {
          var shown = total.daily_pnl == null ? "—" : formatMoney(total.daily_pnl);
          return (
            '<td class="num mono pnl-amt ' +
            pnlClass(total.daily_pnl) +
            '" data-k="daily_pnl" data-type="num" data-v="' +
            esc(total.daily_pnl == null ? "" : total.daily_pnl) +
            '">' +
            staleWrap(shown, total.daily_pnl == null || !!total.daily_pnl_stale, staleHint(total)) +
            "</td>"
          );
        }
        if (key === "weight_pct") {
          return (
            '<td class="num mono" data-k="weight_pct" data-type="num" data-v="' +
            esc(total.weight_pct == null ? "" : total.weight_pct) +
            '">' +
            esc(formatPct(total.weight_pct, 2)) +
            "</td>"
          );
        }
        return "<td></td>";
      })
      .join("");
  }

  function renderTotal(columns, total) {
    return '<tr class="list-total" data-total="1">' + totalCells(columns, total) + "</tr>";
  }

  function contractText(row) {
    var bits = [];
    if (row.expiry) bits.push(row.expiry);
    if (row.strike) bits.push(String(row.strike).replace(/\.0$/, ""));
    if (row.right) bits.push(row.right);
    return bits.join(" ");
  }

  function decorate(pageId, rows) {
    return rows.map(function (row) {
      var copy = {};
      Object.keys(row).forEach(function (key) {
        copy[key] = row[key];
      });
      if (pageId === "options") copy.contract = contractText(copy);
      return copy;
    });
  }

  function applySpec(pageId, rows, bodyId) {
    if (!root.document) return;
    var all = columnSpec();
    var spec = all[pageId];
    var body = root.document.getElementById(bodyId);
    if (!spec || !body) return;
    var state = sortState(pageId, spec);
    var filter = currentFilter(pageId);
    var rawCount = (rows || []).length;
    var viewed = viewRows(decorate(pageId, rows || []), filter, state ? { key: state.key, dir: state.dir, type: typeFor(spec.columns, state.key) } : null);
    var list = viewed.rows;
    var html = "";
    var emptyText = {
      orders: "没有观察到未成交单",
      executions: fillsEmptyText(),
      drafts_done: "今天还没有已处理的草稿",
      options: "暂无期权持仓快照",
      names: "对照表是空的",
    };
    var noMatch = filterActive(filter) && rawCount > 0;
    if (gatewayDown && GATEWAY_PAGES[pageId]) emptyText[pageId] = DOWN_TEXT;
    if (!list.length) {
      html =
        '<tr class="empty-row"><td colspan="' +
        spec.columns.length +
        '" class="muted">' +
        esc(noMatch ? "没有匹配的行" : emptyText[pageId] || "暂无数据") +
        "</td></tr>";
      if (spec.totals && noMatch) html += renderTotal(spec.columns, viewed.total);
    } else {
      html = list
        .map(function (row) {
          return renderRow(spec.columns, row, false, "");
        })
        .join("");
      if (spec.totals) html += renderTotal(spec.columns, viewed.total);
    }
    body.innerHTML = html;
    markHeaders(root.document.getElementById(bodyId) && root.document.getElementById(bodyId).closest("table"), pageId);
    paintFilterChrome(pageId, filter, list.length);
  }

  function isProductCol(col) {
    return col.key === "product" || col.type === "product" || col.type === "product_opt";
  }

  function groupProbe(group) {
    return {
      market_value: group.market_value,
      cost_amount: group.cost_amount,
      unrealized_pnl: group.unrealized_pnl,
      unrealized_pnl_pct: group.unrealized_pnl_pct,
      daily_pnl: group.daily_pnl,
      daily_pnl_pct: null,
      weight_pct: group.weight_pct,
      market_value_stale: group.market_value_stale,
      daily_pnl_stale: group.daily_pnl_stale,
    };
  }

  function groupAggregateKeys(col) {
    return (
      col.key === "market_value" ||
      col.key === "cost_amount" ||
      col.key === "unrealized_pnl" ||
      col.key === "unrealized_pnl_pct" ||
      col.key === "daily_pnl" ||
      col.key === "weight_pct"
    );
  }

  // 组行跟当前可见列对齐。产品列放代码和展开按钮；产品列被藏起时，放在第一列。
  function buildGroupRow(columns, group, collapsed) {
    var probe = groupProbe(group);
    var hasProduct = false;
    for (var i = 0; i < columns.length; i++) {
      if (isProductCol(columns[i])) hasProduct = true;
    }
    var labelUsed = false;
    var cells = columns.map(function (col, index) {
      var useLabel = isProductCol(col) || (!hasProduct && index === 0);
      if (useLabel && !labelUsed) {
        labelUsed = true;
        return (
          '<td data-k="symbol" data-type="text" data-v="' +
          esc(group.symbol) +
          '"><button type="button" class="list-toggle" data-group="' +
          esc(group.symbol) +
          '" aria-expanded="' +
          (collapsed ? "false" : "true") +
          '">' +
          (collapsed ? "▸" : "▾") +
          "</button> " +
          stockLink(group.symbol, '<span class="product-symbol">' + esc(group.symbol) + "</span>", "") +
          " " +
          stockLink(group.symbol, '<span class="product-name">' + esc(group.display_name || "—") + "</span>", "") +
          "</td>"
        );
      }
      if (col.type === "day_range") {
        var src = {
          day_range: group.day_range,
          day_range_high: group.day_range_high,
          day_range_title: group.day_range_title,
          day_range_zone: group.day_range_zone,
        };
        var gcls = cellClass(col, src);
        return (
          "<td" +
          (gcls ? ' class="' + gcls + '"' : "") +
          ' title="' +
          esc(src.day_range_title || "") +
          '" data-k="' +
          esc(col.sort_key || col.key) +
          '" data-type="' +
          esc(col.sort_type || "text") +
          '" data-v="' +
          esc(dataV(col, src)) +
          '">' +
          cellHtml(col, src, false) +
          "</td>"
        );
      }
      var show = groupAggregateKeys(col);
      return (
        "<td" +
        (cellClass(col, probe) ? ' class="' + cellClass(col, probe) + '"' : "") +
        ' data-k="' +
        esc(col.sort_key || col.key) +
        '" data-type="' +
        esc(col.sort_type || "text") +
        '" data-v="' +
        esc(show ? dataV(col, probe) : "") +
        '">' +
        (show ? cellHtml(col, probe, false) : "") +
        "</td>"
      );
    });
    var gkey = "g:" + (group.symbol || "");
    var flash = flashDecor(gkey);
    return (
      '<tr class="list-group' +
      flash.cls +
      '" data-group="' +
      esc(group.symbol) +
      '" data-symbol="' +
      esc(group.symbol) +
      '" data-key="' +
      esc(gkey) +
      '"' +
      flash.style +
      ">" +
      cells.join("") +
      "</tr>"
    );
  }

  function renderPositionsBody(rows) {
    var all = columnSpec();
    var spec = all.positions;
    if (!spec) return;
    var body = root.document.getElementById("positions-body");
    if (!body) return;
    var source = withBadges(rows || []);
    var filter = currentFilter("positions");
    var segment = readSegment();
    var scoped = rowsForSegment(source, segment);
    var prepared = filterRows(scoped, filter);
    var state = sortState("positions", spec);
    var view = readView("positions");
    var filtering = filterActive(filter);
    var emptyLabel = segment === "option" ? "暂无期权持仓" : segment === "stock" ? "暂无正股持仓" : gatewayDown ? DOWN_TEXT : "暂无持仓快照";
    var html = "";
    var listedCount = 0;
    if (view === "underlying") {
      var groups = groupByUnderlying(prepared);
      if (state) groups = sortRows(groups, state.key, state.dir, typeFor(spec.columns, state.key));
      if (!groups.length) {
        html =
          '<tr class="empty-row"><td colspan="' +
          spec.columns.length +
          '" class="muted">' +
          (filtering && scoped.length ? "没有匹配的行" : emptyLabel) +
          "</td></tr>";
        if (filtering && scoped.length) html += renderTotal(spec.columns, totalsOf(prepared));
      } else {
        groups.forEach(function (group) {
          var collapsed = !openGroups[group.symbol];
          html += buildGroupRow(spec.columns, group, collapsed);
          (group.children || []).forEach(function (child) {
            listedCount += 1;
            var childCls = "list-child" + (isOptionRow(child) ? " list-child-opt" : "") + (collapsed ? " is-collapsed" : "");
            html += renderRow(spec.columns, child, false, childCls);
          });
        });
        html += renderTotal(spec.columns, totalsOf(prepared));
      }
    } else {
      var listed = prepared.slice();
      if (state) listed = sortRows(listed, state.key, state.dir, typeFor(spec.columns, state.key));
      listedCount = listed.length;
      if (!listed.length) {
        html =
          '<tr class="empty-row"><td colspan="' +
          spec.columns.length +
          '" class="muted">' +
          (filtering && scoped.length ? "没有匹配的行" : emptyLabel) +
          "</td></tr>";
      } else {
        html = listed
          .map(function (row) {
            return renderRow(spec.columns, row, !isOptionRow(row), "");
          })
          .join("");
        html += renderTotal(spec.columns, totalsOf(prepared));
      }
    }
    body.innerHTML = html;
    var table = root.document.getElementById("positions-table");
    markHeaders(table, "positions");
    paintViewToggle();
    paintSegmentToggle();
    paintGreeksPanel();
    var collapsedRows = body.querySelectorAll(".is-collapsed");
    for (var i = 0; i < collapsedRows.length; i++) collapsedRows[i].hidden = true;
    paintFilterChrome("positions", filter, listedCount);
    if (root.WatchlistPage && root.WatchlistPage.paintStars) root.WatchlistPage.paintStars();
  }

  function markHeaders(table, pageId) {
    if (!table) return;
    var spec = columnSpec()[pageId] || {};
    var state = readSort(pageId);
    if (!state && spec.default_sort) state = { key: spec.default_sort.key, dir: spec.default_sort.dir || "desc" };
    var buttons = table.querySelectorAll(".sort-btn");
    for (var i = 0; i < buttons.length; i++) {
      var btn = buttons[i];
      var label = btn.getAttribute("data-label") || btn.textContent.replace(/\s*[▲▼](?:\|x\|)?\s*$/, "");
      btn.setAttribute("data-label", label);
      if (state && btn.getAttribute("data-sort") === state.key) {
        var dir = state.dir === "abs" && btn.getAttribute("data-abs") === "1" ? "abs" : state.dir === "desc" ? "desc" : "asc";
        if (state.dir === "abs" && btn.getAttribute("data-abs") !== "1") dir = "desc";
        btn.textContent = label + sortSuffix(dir);
        btn.setAttribute("aria-sort", ariaSort(dir));
      } else {
        btn.textContent = label;
        btn.removeAttribute("aria-sort");
      }
    }
  }

  function paintViewToggle() {
    if (!root.document) return;
    var mode = readView("positions");
    var buttons = root.document.querySelectorAll("#positions-view-toggle [data-view]");
    for (var i = 0; i < buttons.length; i++) {
      var on = buttons[i].getAttribute("data-view") === mode;
      buttons[i].setAttribute("aria-pressed", on ? "true" : "false");
    }
  }

  function paintSegmentToggle() {
    if (!root.document) return;
    var mode = readSegment();
    var buttons = root.document.querySelectorAll("#positions-segment-toggle [data-segment]");
    for (var i = 0; i < buttons.length; i++) {
      var on = buttons[i].getAttribute("data-segment") === mode;
      buttons[i].setAttribute("aria-pressed", on ? "true" : "false");
    }
  }

  // #118：Greeks 汇总在工具栏里，不再折叠；正股分段藏起来。
  function paintGreeksPanel() {
    if (!root.document) return;
    var panel = root.document.getElementById("positions-greeks");
    if (!panel) return;
    panel.hidden = readSegment() === "stock";
  }

  function setSegment(mode) {
    writeSegment(mode);
    paintSegmentToggle();
    paintGreeksPanel();
    renderPositionsBody(positionSource(null));
  }

  function sortDom(table, state) {
    if (!table || !table.tBodies.length || !state) return;
    var body = table.tBodies[0];
    var items = [];
    var total = null;
    var rows = [];
    for (var i = 0; i < body.rows.length; i++) rows.push(body.rows[i]);
    for (var r = 0; r < rows.length; r++) {
      var row = rows[r];
      if (row.classList.contains("list-total")) {
        total = row;
        continue;
      }
      if (row.classList.contains("empty-row")) continue;
      if (row.classList.contains("picks-detail") || row.classList.contains("list-detail") || row.classList.contains("list-child")) {
        continue;
      }
      var detail = row.nextElementSibling;
      if (!detail || (!detail.classList.contains("picks-detail") && !detail.classList.contains("list-detail"))) detail = null;
      var cell = row.querySelector('[data-k="' + state.key + '"]');
      items.push({
        row: row,
        detail: detail,
        v: cell ? cell.getAttribute("data-v") : "",
        type: (cell && cell.getAttribute("data-type")) || state.type || "text",
      });
    }
    var sorted = sortRows(
      items.map(function (item, index) {
        return { i: index, v: item.v, is_total: false };
      }),
      "v",
      state.dir,
      state.type || (items[0] && items[0].type) || "text"
    );
    sorted.forEach(function (item) {
      var src = items[item.i];
      body.appendChild(src.row);
      if (src.detail) body.appendChild(src.detail);
    });
    if (total) body.appendChild(total);
    markHeaders(table, table.getAttribute("data-list"));
  }

  function normalizeSymbol(raw) {
    var text = String(raw == null ? "" : raw).trim().toUpperCase().replace(/ /g, ".");
    if (!/^[A-Z0-9][A-Z0-9.\-]{0,11}$/.test(text)) return "";
    return text;
  }

  function formatShares(qty) {
    var n = Number(qty);
    if (!isFinite(n)) return "0";
    if (Math.abs(n - Math.round(n)) < 1e-9) return String(Math.round(n));
    return (Math.round(n * 10000) / 10000).toFixed(4).replace(/0+$/, "").replace(/\.$/, "");
  }

  function holdingBook(positions) {
    var shares = {};
    var contracts = {};
    var hasStock = {};
    var hasOptions = {};
    (positions || []).forEach(function (row) {
      if (!row || row.is_total) return;
      var sym = normalizeSymbol(row.symbol);
      if (!sym) return;
      var qty = Number(row.qty);
      if (!isFinite(qty) || Math.abs(qty) < 1e-9) return;
      if (String(row.sec_type || "STK").toUpperCase() === "OPT") {
        contracts[sym] = (contracts[sym] || 0) + qty;
        hasOptions[sym] = true;
      } else {
        shares[sym] = (shares[sym] || 0) + qty;
        hasStock[sym] = true;
      }
    });
    var book = {};
    var seen = {};
    Object.keys(hasStock).forEach(function (sym) { seen[sym] = true; });
    Object.keys(hasOptions).forEach(function (sym) { seen[sym] = true; });
    Object.keys(seen).forEach(function (sym) {
      book[sym] = {
        shares: hasStock[sym] ? shares[sym] || 0 : 0,
        contracts: hasOptions[sym] ? contracts[sym] || 0 : 0,
        hasStock: !!hasStock[sym],
        hasOptions: !!hasOptions[sym],
      };
    });
    return book;
  }

  function heldSummary(info) {
    if (!info) return "";
    var lines = [];
    if (info.hasStock) lines.push("正股 " + formatShares(info.shares) + " 股");
    if (info.hasOptions) lines.push("期权 " + formatShares(info.contracts) + " 张");
    return lines.join("\n");
  }

  function isHoldingsTip(text) {
    if (!text) return false;
    var lines = String(text).split("\n");
    if (!lines.length) return false;
    for (var i = 0; i < lines.length; i++) {
      if (lines[i].indexOf("正股 ") !== 0 && lines[i].indexOf("期权 ") !== 0) return false;
    }
    return true;
  }

  function paintHeldMarks(rows) {
    if (!root.document || !root.document.getElementById) return;
    var book = holdingBook(rows || positionSource(null));
    ["picks-table", "watch-table", "names-table"].forEach(function (id) {
      var table = root.document.getElementById(id);
      if (!table || !table.querySelectorAll) return;
      var list = table.querySelectorAll("tr[data-symbol]");
      for (var i = 0; i < list.length; i++) syncHeldRow(list[i], book);
    });
  }

  function syncHeldRow(row, book) {
    if (!row || !row.querySelectorAll) return;
    var old = row.querySelectorAll(".held-mark");
    for (var j = old.length - 1; j >= 0; j--) {
      if (old[j].parentNode) old[j].parentNode.removeChild(old[j]);
    }
    var sym = normalizeSymbol(row.getAttribute("data-symbol"));
    var summary = heldSummary(book[sym]);
    if (row.classList) {
      if (summary) row.classList.add("is-held");
      else row.classList.remove("is-held");
    }
    var cell = row.querySelector('td[data-k="symbol"]') || row.querySelector("td");
    if (!cell || !cell.getAttribute) return;
    var link = cell.querySelector ? cell.querySelector("a.stock-link") : null;
    if (summary) {
      cell.setAttribute("title", summary);
      if (link && link.setAttribute) link.setAttribute("title", summary);
      return;
    }
    if (isHoldingsTip(cell.getAttribute("title") || "") && cell.removeAttribute) cell.removeAttribute("title");
    if (link && isHoldingsTip(link.getAttribute("title") || "")) {
      link.setAttribute("title", "打开 " + sym + " 详情页");
    }
  }

  var FLASH_MS = 1200;
  var FLASH_GAP_MS = 10000;
  var lastShownPrice = {};
  var flashAt = {};
  var lastNoteAt = 0;
  var havePriceBaseline = false;

  function nowMs() {
    var perf = root.performance;
    if (perf && typeof perf.now === "function") return perf.now();
    return Date.now();
  }

  function prefersReducedMotion() {
    try {
      return !!(root.matchMedia && root.matchMedia("(prefers-reduced-motion: reduce)").matches);
    } catch (err) {
      return false;
    }
  }

  function rowFlashEnabled() {
    return !prefersReducedMotion();
  }

  // #112：闪烁一直开。以前关掉存在 ibkr-row-flash 里的，清掉并且不再读。
  function forgetFlashPref() {
    try {
      if (root.localStorage && root.localStorage.removeItem) root.localStorage.removeItem("ibkr-row-flash");
    } catch (err) {
      /* 清不掉也不影响闪烁 */
    }
  }

  function rowFlashKey(row) {
    if (!row || row.is_total || row.kind === "group") return "";
    if (row.con_id != null && String(row.con_id) !== "") return "c:" + row.con_id;
    return "s:" + (row.symbol || "") + "|" + (row.sec_type || "") + "|" + (row.local_symbol || "");
  }

  function shownNumber(text) {
    if (text == null || text === "—") return null;
    var n = Number(String(text).replace(/,/g, ""));
    return isFinite(n) ? n : null;
  }

  function pruneFlash(now) {
    Object.keys(flashAt).forEach(function (key) {
      var rec = flashAt[key];
      if (!rec || now - rec.t >= FLASH_MS) delete flashAt[key];
    });
  }

  // 只比较显示出来的现价（formatMoney，两位小数）。首次、后台、断线后第一批都不记闪。
  function notePriceChanges(rows) {
    forgetFlashPref();
    var now = nowMs();
    pruneFlash(now);
    var hidden = !!(root.document && root.document.hidden);
    var gap = havePriceBaseline && lastNoteAt > 0 && now - lastNoteAt > FLASH_GAP_MS;
    var allow = rowFlashEnabled() && !hidden && havePriceBaseline && !gap;
    if (!allow) flashAt = {};
    var groupDir = {};
    var groupFromStock = {};
    (rows || []).forEach(function (row) {
      if (!row || row.is_total || row.kind === "group") return;
      var key = rowFlashKey(row);
      if (!key) return;
      var shown = formatMoney(row.market_price);
      var prev = Object.prototype.hasOwnProperty.call(lastShownPrice, key) ? lastShownPrice[key] : null;
      lastShownPrice[key] = shown;
      if (!allow || prev == null || prev === shown) return;
      var prevN = shownNumber(prev);
      var nextN = shownNumber(shown);
      if (prevN == null || nextN == null || prevN === 0) return;
      var dir = nextN > prevN ? "up" : nextN < prevN ? "down" : "";
      if (!dir) return;
      flashAt[key] = { dir: dir, t: now };
      var symbol = String(row.symbol || "");
      if (!symbol) return;
      if (row.sec_type !== "OPT") {
        groupDir[symbol] = dir;
        groupFromStock[symbol] = true;
      } else if (!groupFromStock[symbol]) {
        groupDir[symbol] = dir;
      }
    });
    if (allow) {
      Object.keys(groupDir).forEach(function (symbol) {
        flashAt["g:" + symbol] = { dir: groupDir[symbol], t: now };
      });
    }
    havePriceBaseline = true;
    lastNoteAt = now;
  }

  function flashDecor(key) {
    if (!key || !rowFlashEnabled() || (root.document && root.document.hidden)) return { cls: "", style: "" };
    var rec = flashAt[key];
    if (!rec) return { cls: "", style: "" };
    var elapsed = nowMs() - rec.t;
    if (!(elapsed >= 0) || elapsed >= FLASH_MS) {
      delete flashAt[key];
      return { cls: "", style: "" };
    }
    var name = rec.dir === "down" ? "flash-down" : rec.dir === "up" ? "flash-up" : "";
    if (!name) {
      delete flashAt[key];
      return { cls: "", style: "" };
    }
    var style = elapsed > 0 ? ' style="--flash-elapsed:-' + Math.round(elapsed) + 'ms"' : "";
    return { cls: " " + name, style: style };
  }

  function onRowFlashEnd(event) {
    if (!event || event.animationName !== "row-flash") return;
    var node = event.target;
    var tr = node && node.closest ? node.closest("tr") : null;
    if (!tr || !tr.classList) return;
    var key = tr.getAttribute ? tr.getAttribute("data-key") : "";
    var rec = key ? flashAt[key] : null;
    if (rec && nowMs() - rec.t < FLASH_MS - 40) return;
    tr.classList.remove("flash-up");
    tr.classList.remove("flash-down");
    if (key) delete flashAt[key];
  }

  function paintSession(snap) {
    if (!root.document || !snap) return;
    var session = snap.session || {};
    var badge = root.document.getElementById("session-badge");
    if (badge) badge.textContent = session.label || "";
    var et = root.document.getElementById("clock-et");
    if (et) et.textContent = session.et ? "美东 " + session.et : "";
    var hk = root.document.getElementById("clock-hk");
    if (hk) hk.textContent = session.hkt ? "香港 " + session.hkt : "";
    if (root.DeskPicksData && typeof root.DeskPicksData.syncSessionPill === "function") {
      root.DeskPicksData.syncSessionPill(session);
    }
  }

  function applyPositions(snap) {
    if (snap && snap.status) gatewayDown = snap.status.connected === false;
    if (snap && Array.isArray(snap.positions)) lastPositions = snap.positions;
    var rows = positionSource(snap);
    notePriceChanges(rows);
    if (root.document) {
      sessionClosed = !!(snap && snap.session && snap.session.closed);
      paintSession(snap);
      var stamp = root.document.getElementById("positions-stamp");
      if (stamp && snap && snap.stamps && snap.stamps.positions) {
        var block = snap.stamps.positions;
        if (block.text) {
          stamp.textContent = block.text;
        } else {
          var bits = [];
          if (block.source) bits.push(block.source);
          if (block.cadence) bits.push(block.cadence);
          stamp.textContent = bits.join(" · ") + "。正股和期权在同一页。分段：全部 / 正股 / 期权。逐笔列出当前分段；合并把期权折进同一组。";
        }
      }
      if (snap && snap.status && root.document.getElementById("status-readonly")) {
        root.document.getElementById("status-readonly").textContent = snap.status.readonly_warning || "";
      }
    }
    renderPositionsBody(rows);
    var options = (rows || []).filter(function (row) {
      return row.sec_type === "OPT";
    });
    applySpec("options", options, "options-body");
    paintHeldMarks(rows);
  }

  function setMoney(id, value, cls) {
    var el = root.document.getElementById(id);
    if (!el) return;
    el.textContent = formatMoney(value);
    el.className = "mono " + (cls || "");
  }

  function applyOrders(snap) {
    applySpec("orders", (snap && snap.open_orders) || [], "orders-body");
  }

  function fillsNodeRows() {
    var node = root.document && root.document.getElementById("fills-data");
    if (!node) return [];
    try {
      var parsed = JSON.parse(node.textContent || "[]");
      return parsed && parsed.length ? parsed : [];
    } catch (err) {
      return [];
    }
  }

  function allFills(snap) {
    if (snap && snap.fills) return snap.fills;
    var embedded = fillsNodeRows();
    if (embedded.length) return embedded;
    return (snap && snap.executions_today) || [];
  }

  function fillsBounds() {
    var fromEl = root.document && root.document.getElementById("fills-from");
    var toEl = root.document && root.document.getElementById("fills-to");
    return {
      from: fromEl && fromEl.value ? fromEl.value : "",
      to: toEl && toEl.value ? toEl.value : "",
    };
  }

  function fillsEmptyText() {
    var bounds = fillsBounds();
    if (bounds.from && bounds.to && bounds.from === bounds.to) return "这一天没有成交";
    return "没有成交";
  }

  function fillsInRange(rows) {
    var bounds = fillsBounds();
    return (rows || []).filter(function (row) {
      var day = String((row && row.us_session) || "");
      if (bounds.from && day < bounds.from) return false;
      if (bounds.to && day > bounds.to) return false;
      return true;
    });
  }

  function syncFillsDefault(snap) {
    if (!root.document) return;
    var from = root.document.getElementById("fills-from");
    var to = root.document.getElementById("fills-to");
    if (!from || !to) return;
    var day = (snap && snap.fills_default_day) || "";
    if (from.getAttribute("data-user-range") === "1") return;
    if (!from.getAttribute("data-applied-default")) {
      if (!from.value && day) from.value = day;
      if (!to.value && day) to.value = day;
      from.setAttribute("data-applied-default", from.value || day);
      return;
    }
    var applied = from.getAttribute("data-applied-default");
    if (day && from.value === applied && to.value === applied && day !== applied) {
      from.value = day;
      to.value = day;
      from.setAttribute("data-applied-default", day);
    }
  }

  function applyExecutions(snap) {
    syncFillsDefault(snap);
    applySpec("executions", fillsInRange(allFills(snap)), "executions-body");
  }

  function applyDraftsDone(rows) {
    applySpec("drafts_done", rows || [], "draft-done");
  }

  function rerenderOptions() {
    var rows = positionSource(null) || [];
    var options = [];
    for (var i = 0; i < rows.length; i++) {
      if (rows[i] && rows[i].sec_type === "OPT") options.push(rows[i]);
    }
    applySpec("options", options, "options-body");
  }

  function applyOptionsFilter() {
    rerenderOptions();
  }

  function paintFilterChrome(pageId, filter, matched) {
    if (!root.document) return;
    var bar = root.document.querySelector('[data-list-toolbar="' + pageId + '"]');
    if (!bar) return;
    var empty = bar.querySelector("[data-filter-empty]");
    if (empty) empty.hidden = !(filterActive(filter) && matched === 0);
    var buttons = bar.querySelectorAll("[data-pnl]");
    for (var i = 0; i < buttons.length; i++) {
      var on = buttons[i].getAttribute("data-pnl") === ((filter && filter.pnl) || "all");
      buttons[i].setAttribute("aria-pressed", on ? "true" : "false");
    }
    if (pageId === "options") {
      var note = root.document.getElementById("options-filter-note");
      if (note) {
        note.hidden = !(filter && filter.symbol);
        note.textContent = filter && filter.symbol ? "已筛选 " + filter.symbol : "";
      }
      var clearBtn = root.document.getElementById("options-filter-clear");
      if (clearBtn) clearBtn.hidden = !(filter && filter.symbol);
    }
  }

  function domRowMatches(row, filter) {
    filter = filter || {};
    if (filter.symbol && (row.getAttribute("data-symbol") || "") !== filter.symbol) return false;
    if (filter.pnl === "profit" || filter.pnl === "loss") {
      var cell = row.querySelector('[data-k="unrealized_pnl"]');
      var raw = cell ? cell.getAttribute("data-v") : "";
      if (isEmpty(raw)) return false;
      var n = Number(raw);
      if (!isFinite(n) || n === 0) return false;
      if (filter.pnl === "profit" && n <= 0) return false;
      if (filter.pnl === "loss" && n >= 0) return false;
    }
    if (filter.q) {
      var bits = [];
      var cells = row.querySelectorAll("td");
      for (var i = 0; i < cells.length; i++) {
        if (cells[i].getAttribute("data-type") === "num") continue;
        bits.push(cells[i].textContent || "");
      }
      if (bits.join("\n").toLowerCase().indexOf(filter.q) < 0) return false;
    }
    return true;
  }

  function cellsToRow(tr) {
    var obj = {};
    var cells = tr.querySelectorAll("td[data-k]");
    for (var i = 0; i < cells.length; i++) {
      var key = cells[i].getAttribute("data-k");
      var raw = cells[i].getAttribute("data-v");
      if (cells[i].getAttribute("data-type") === "num" && raw != null && raw !== "") {
        var n = Number(raw);
        if (isFinite(n)) obj[key] = n;
      }
      if (cells[i].querySelector(".stale")) {
        if (key === "market_value") obj.market_value_stale = true;
        if (key === "daily_pnl") obj.daily_pnl_stale = true;
      }
    }
    return obj;
  }

  function repaintTotalFromDom(table, pageId) {
    var spec = columnSpec()[pageId];
    if (!spec || !spec.totals || !table.tBodies.length) return;
    var body = table.tBodies[0];
    var total = body.querySelector("tr.list-total");
    if (!total) return;
    var leaves = [];
    for (var i = 0; i < body.rows.length; i++) {
      var row = body.rows[i];
      if (row.classList.contains("list-total") || row.classList.contains("empty-row")) continue;
      if (row.classList.contains("list-group") || row.classList.contains("picks-detail") || row.classList.contains("list-detail")) continue;
      if (row.getAttribute("data-filter-hide") === "1") continue;
      if (!row.classList.contains("list-row") && !row.classList.contains("picks-row")) continue;
      leaves.push(cellsToRow(row));
    }
    total.outerHTML = renderTotal(spec.columns, totalsOf(leaves));
  }

  function applyListFilter(pageId) {
    if (!root.document) return;
    var table = root.document.querySelector('table[data-list="' + pageId + '"]');
    if (!table || !table.tBodies.length) return;
    var filter = currentFilter(pageId);
    var body = table.tBodies[0];
    var matched = 0;
    var rows = [];
    for (var i = 0; i < body.rows.length; i++) rows.push(body.rows[i]);
    rows.forEach(function (row) {
      if (row.classList.contains("list-total") || row.classList.contains("empty-row")) return;
      if (row.classList.contains("picks-detail") || row.classList.contains("list-detail") || row.classList.contains("list-group")) return;
      var ok = domRowMatches(row, filter);
      if (ok) {
        row.removeAttribute("data-filter-hide");
        if (!row.classList.contains("is-collapsed")) row.hidden = false;
        matched += 1;
      } else {
        row.setAttribute("data-filter-hide", "1");
        row.hidden = true;
      }
    });
    rows.forEach(function (row) {
      if (!row.classList.contains("picks-detail") && !row.classList.contains("list-detail")) return;
      var prev = row.previousElementSibling;
      var parentHidden = !prev || prev.getAttribute("data-filter-hide") === "1";
      if (parentHidden) {
        if (!row.hidden) row.setAttribute("data-was-open", "1");
        row.hidden = true;
        row.setAttribute("data-filter-hide", "1");
      } else if (row.getAttribute("data-filter-hide") === "1") {
        row.removeAttribute("data-filter-hide");
        if (row.getAttribute("data-was-open") === "1") {
          row.hidden = false;
          row.removeAttribute("data-was-open");
        }
      }
    });
    repaintTotalFromDom(table, pageId);
    paintFilterChrome(pageId, filter, matched);
  }

  function sourceRows(pageId) {
    var snap = root.PanelRender && root.PanelRender.lastSnap;
    if (pageId === "orders" && snap && snap.open_orders) return { rows: snap.open_orders, bodyId: "orders-body" };
    if (pageId === "executions") return { rows: fillsInRange(allFills(snap)), bodyId: "executions-body" };
    if (pageId === "drafts_done" && snap && snap.drafts_done_today) return { rows: snap.drafts_done_today, bodyId: "draft-done" };
    return null;
  }

  function onFilterChanged(pageId) {
    if (pageId === "positions") {
      renderPositionsBody(positionSource(null));
      return;
    }
    if (pageId === "options") {
      rerenderOptions();
      return;
    }
    var source = sourceRows(pageId);
    if (source) {
      applySpec(pageId, source.rows, source.bodyId);
      return;
    }
    applyListFilter(pageId);
  }

  function exportRow(row) {
    if (row.classList.contains("empty-row")) return false;
    if (row.classList.contains("picks-detail") || row.classList.contains("list-detail")) return false;
    if (row.classList.contains("list-group")) return false;
    if (row.getAttribute("data-filter-hide") === "1") return false;
    if (row.hidden && !row.classList.contains("is-collapsed") && !row.classList.contains("list-total")) return false;
    return true;
  }

  function cellExportText(td, numeric) {
    if (!td) return "";
    if (numeric) return td.getAttribute("data-v") || "";
    var sym = td.querySelector(".product-symbol");
    if (sym) {
      var nameEl = td.querySelector(".product-name");
      var name = nameEl ? String(nameEl.textContent || "").trim() : "";
      var code = String(sym.textContent || "").trim();
      if (name && name !== "—") return code + " " + name;
      return code;
    }
    var text = String(td.textContent || "").replace(/\s+/g, " ").trim().replace(/^[▸▾]\s*/, "");
    return text === "—" ? "" : text;
  }

  function csvHeaderName(full, label) {
    return full || label || "";
  }

  function csvFromTable(table, title, now) {
    var headers = [];
    var numeric = [];
    var buttons = table.querySelectorAll("thead .sort-btn");
    for (var i = 0; i < buttons.length; i++) {
      headers.push(csvHeaderName(buttons[i].getAttribute("data-full"), buttons[i].getAttribute("data-label")));
      numeric.push(buttons[i].getAttribute("data-type") === "num");
    }
    var rows = [];
    var body = table.tBodies[0];
    if (body) {
      for (var r = 0; r < body.rows.length; r++) {
        var row = body.rows[r];
        if (!exportRow(row)) continue;
        var tds = row.querySelectorAll("td");
        var cells = [];
        for (var c = 0; c < headers.length; c++) cells.push(cellExportText(tds[c], numeric[c]));
        rows.push(cells);
      }
    }
    var pageId = table.getAttribute("data-list");
    return buildCsv({
      title: title || PAGE_TITLES[pageId] || "列表",
      headers: headers,
      rows: rows,
      numeric: numeric,
      now: now,
    });
  }

  function downloadCsv(filename, text) {
    if (!root.document || !root.URL || !root.URL.createObjectURL) return;
    var blob = new Blob([text], { type: "text/csv;charset=utf-8" });
    var url = root.URL.createObjectURL(blob);
    var link = root.document.createElement("a");
    link.href = url;
    link.download = filename;
    root.document.body.appendChild(link);
    link.click();
    link.remove();
    // Safari 里同步 revoke 可能让下载落空，稍后再释放。
    root.setTimeout(function () {
      root.URL.revokeObjectURL(url);
    }, 2000);
  }

  function refreshPage(pageId, table) {
    if (pageId === "positions") {
      renderPositionsBody(positionSource(null));
      return;
    }
    if (pageId === "options") {
      rerenderOptions();
      return;
    }
    if (pageId === "picks") {
      renderPicksFromEmbedded();
      return;
    }
    var saved = readSort(pageId);
    if (saved) sortDom(table, saved);
    else if (table) markHeaders(table, pageId);
    applyListFilter(pageId);
  }

  function boot() {
    if (!root.document) return;
    ["fills-from", "fills-to"].forEach(function (id) {
      var el = root.document.getElementById(id);
      if (!el) return;
      el.addEventListener("change", function () {
        var from = root.document.getElementById("fills-from");
        if (from) from.setAttribute("data-user-range", "1");
        var snap = root.PanelRender && root.PanelRender.lastSnap;
        applyExecutions(snap || null);
      });
    });
    bindListClicks();
    var positionsSaved = readSort("positions");
    var positionsView = readView("positions");
    if (positionsSaved || positionsView === "underlying" || readSegment() !== "all" || filterActive(currentFilter("positions"))) {
      renderPositionsBody(positionSource(null));
    } else {
      markHeaders(root.document.getElementById("positions-table"), "positions");
      paintFilterChrome("positions", currentFilter("positions"), 1);
    }
    paintViewToggle();
    paintSegmentToggle();
    paintGreeksPanel();
    forgetFlashPref();
    root.document.addEventListener("animationend", onRowFlashEnd);
    root.document.querySelectorAll("table[data-list]").forEach(function (table) {
      var pageId = table.getAttribute("data-list");
      if (pageId === "positions") return;
      if (pageId === "options") {
        if (readSort(pageId) || filterActive(currentFilter(pageId))) rerenderOptions();
        else paintFilterChrome(pageId, currentFilter(pageId), 1);
        return;
      }
      var saved = readSort(pageId);
      if (saved) sortDom(table, saved);
      applyListFilter(pageId);
    });
  }

  function bindListClicks() {
    if (!root.document || root.document.__listClicksBound) return;
    root.document.__listClicksBound = true;
    root.document.addEventListener("click", function (event) {
      var target = event.target;
      if (!target || !target.closest) return;
      var exportBtn = target.closest("[data-export]");
      if (exportBtn) {
        var exportPage = exportBtn.getAttribute("data-export");
        var exportTable = root.document.querySelector('table[data-list="' + exportPage + '"]');
        var bar = exportBtn.closest("[data-list-toolbar]");
        var title = (bar && bar.getAttribute("data-title")) || PAGE_TITLES[exportPage] || exportPage;
        if (exportTable) {
          var built = csvFromTable(exportTable, title, new Date());
          downloadCsv(built.filename, built.text);
        }
        return;
      }
      var pnlBtn = target.closest(".pnl-switch [data-pnl]");
      if (pnlBtn) {
        var pnlBar = pnlBtn.closest("[data-list-toolbar]");
        var pnlPage = pnlBar.getAttribute("data-list-toolbar");
        writePnl(pnlPage, pnlBtn.getAttribute("data-pnl"));
        onFilterChanged(pnlPage);
        return;
      }
      var badge = target.closest(".opt-badge");
      if (badge) {
        if (event.preventDefault) event.preventDefault();
        var symbol = badge.getAttribute("data-option-symbol") || "";
        writeSegment("option");
        var search = root.document.querySelector('[data-list-search="positions"]');
        if (search) search.value = symbol;
        renderPositionsBody(positionSource(null));
        if (root.location && root.location.hash !== "#positions") root.location.hash = "#positions";
        return;
      }
      var segmentBtn = target.closest("#positions-segment-toggle [data-segment]");
      if (segmentBtn) {
        setSegment(segmentBtn.getAttribute("data-segment"));
        return;
      }
      var viewBtn = target.closest("#positions-view-toggle [data-view]");
      if (viewBtn) {
        writeView("positions", viewBtn.getAttribute("data-view"));
        renderPositionsBody(positionSource(null));
        return;
      }
      var groupBtn = target.closest(".list-group .list-toggle");
      if (groupBtn) {
        var name = groupBtn.getAttribute("data-group") || "";
        openGroups[name] = !openGroups[name];
        renderPositionsBody(positionSource(null));
        return;
      }
      var sortBtn = target.closest("table[data-list] .sort-btn");
      if (sortBtn) {
        var table = sortBtn.closest("table");
        var pageId = table.getAttribute("data-list");
        var key = sortBtn.getAttribute("data-sort");
        var type = sortBtn.getAttribute("data-type") || "text";
        var current = readSort(pageId);
        var dir = nextSortDir(current, key, sortBtn.getAttribute("data-abs") === "1");
        writeSort(pageId, { key: key, dir: dir, type: type });
        refreshPage(pageId, table);
        return;
      }
      // 选股页不再下拉展开（峰哥 2026-10-04 20:45）：点代码或公司名进详情页（普通链接），
      // 行的其他地方点了不做事。
      var clearFilter = target.closest("#options-filter-clear");
      if (clearFilter) {
        try {
          if (root.sessionStorage) root.sessionStorage.removeItem("ibkr-list-filter:options");
        } catch (err) {
          /* 忽略 */
        }
        applyOptionsFilter();
      }
    });
    root.document.querySelectorAll("[data-list-search]").forEach(function (input) {
      input.addEventListener("input", function () {
        onFilterChanged(input.getAttribute("data-list-search"));
      });
    });
    root.addEventListener("hashchange", function () {
      applyOptionsFilter();
    });
    bindColumnConfig();
  }

  var COLUMN_PAGES = { positions: true, options: true, picks: true };
  var menuPage = "";
  var headerDrag = "";

  function rebuildHeader(table, columns) {
    var row = table && table.tHead && table.tHead.rows[0];
    if (!row) return;
    row.innerHTML = columns
      .map(function (col) {
        var abs = col.abs_sort === "1" ? ' data-abs="1"' : "";
        var hidden = col.default_hidden === "1" ? ' data-default-hidden="1"' : "";
        var num = col.align === "num" ? ' class="num"' : "";
        var full = col.full || "";
        var hover = col.title || full;
        var thTitle = hover ? ' title="' + esc(hover) + '"' : "";
        var btnTitle = hover ? ' title="' + esc(hover) + '"' : "";
        var dataFull = full ? ' data-full="' + esc(full) + '"' : "";
        return (
          "<th" +
          num +
          hidden +
          thTitle +
          ' draggable="true" data-col="' +
          esc(col.key) +
          '"><button type="button" class="sort-btn" data-sort="' +
          esc(col.sort_key || col.key) +
          '" data-type="' +
          esc(col.sort_type || "text") +
          '" data-label="' +
          esc(col.label) +
          '"' +
          dataFull +
          btnTitle +
          abs +
          ">" +
          esc(col.label) +
          "</button></th>"
        );
      })
      .join("");
  }

  function renderPicksFromEmbedded() {
    if (!root.document) return;
    var spec = columnSpec().picks;
    var table = root.document.getElementById("picks-table");
    if (!spec || !table || !table.tBodies.length) return;
    rebuildHeader(table, spec.columns);
    var raw = [];
    var holder = root.document.getElementById("list-rows-picks");
    if (holder) {
      try {
        raw = JSON.parse(holder.textContent || "[]");
      } catch (err) {
        raw = [];
      }
    }
    var html = "";
    if (!raw.length) {
      html = '<tr class="empty-row"><td colspan="' + spec.columns.length + '" class="muted">没有选股数据</td></tr>';
    } else {
      html = raw
        .map(function (row) {
          var cells = spec.columns
            .map(function (col) {
              return (row.cells && row.cells[col.key]) || "<td></td>";
            })
            .join("");
          return '<tr class="picks-row" data-symbol="' + esc(row.symbol || "") + '">' + cells + "</tr>";
        })
        .join("");
    }
    table.tBodies[0].innerHTML = html;
    var saved = readSort("picks");
    if (saved) sortDom(table, saved);
    else markHeaders(table, "picks");
    applyListFilter("picks");
    paintHeldMarks();
    if (root.WatchlistPage && root.WatchlistPage.paintStars) root.WatchlistPage.paintStars();
  }

  function storeColumns(pageId, layout, columns) {
    var all = columnSpec();
    if (!all[pageId]) return;
    all[pageId].layout = layout;
    all[pageId].columns = columns;
    var el = root.document.getElementById("list-columns");
    if (el) el.textContent = JSON.stringify(all);
  }

  function applyColumns(pageId, layout, columns) {
    storeColumns(pageId, layout, columns);
    var table = root.document.querySelector('table[data-list="' + pageId + '"]');
    if (table) rebuildHeader(table, columns);
    if (pageId === "positions") renderPositionsBody(positionSource(null));
    else if (pageId === "options") rerenderOptions();
    else if (pageId === "picks") renderPicksFromEmbedded();
    if (menuPage === pageId) paintColumnMenu();
  }

  function postJson(url, body) {
    var hdrs = body ? { "Content-Type": "application/json" } : {};
    var tok = (typeof window !== "undefined" && window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    if (tok) hdrs["X-CSRF-Token"] = tok;
    return fetch(url, {
      method: body ? "PUT" : "POST",
      credentials: "same-origin",
      headers: hdrs,
      body: body ? JSON.stringify(body) : undefined,
    }).then(function (res) {
      if (!res.ok) throw new Error("保存失败");
      return res.json();
    });
  }

  function moveVisible(order, hidden, fromKey, toKey) {
    var hiddenSet = {};
    (hidden || []).forEach(function (key) {
      hiddenSet[key] = true;
    });
    var visible = (order || []).filter(function (key) {
      return !hiddenSet[key];
    });
    var from = visible.indexOf(fromKey);
    var to = visible.indexOf(toKey);
    if (from < 0 || to < 0 || from === to) return (order || []).slice();
    var item = visible.splice(from, 1)[0];
    visible.splice(to, 0, item);
    var index = 0;
    return (order || []).map(function (key) {
      if (hiddenSet[key]) return key;
      var next = visible[index];
      index += 1;
      return next;
    });
  }

  function moveFull(order, fromKey, toKey) {
    var next = (order || []).slice();
    var from = next.indexOf(fromKey);
    var to = next.indexOf(toKey);
    if (from < 0 || to < 0 || from === to) return next;
    var item = next.splice(from, 1)[0];
    next.splice(to, 0, item);
    return next;
  }

  function columnMenu() {
    return root.document ? root.document.getElementById("column-config") : null;
  }

  function paintColumnMenu() {
    var menu = columnMenu();
    var spec = columnSpec()[menuPage];
    if (!menu || !spec || !spec.layout) return;
    var list = menu.querySelector(".column-config-list");
    var hidden = {};
    (spec.layout.hidden || []).forEach(function (key) {
      hidden[key] = true;
    });
    var byKey = {};
    (spec.catalog || spec.columns || []).forEach(function (col) {
      byKey[col.key] = col;
    });
    list.innerHTML = (spec.layout.order || [])
      .map(function (key) {
        var col = byKey[key];
        if (!col) return "";
        return (
          '<li draggable="true" data-col="' +
          esc(key) +
          '"><label><input type="checkbox" data-column-key="' +
          esc(key) +
          '"' +
          (hidden[key] ? "" : " checked") +
          "> " +
          esc(col.full || col.label) +
          "</label></li>"
        );
      })
      .join("");
    var err = menu.querySelector(".column-config-error");
    if (err) {
      err.hidden = true;
      err.textContent = "";
    }
  }

  function showColumnError(text) {
    var menu = columnMenu();
    if (!menu) return;
    var err = menu.querySelector(".column-config-error");
    if (!err) return;
    err.hidden = !text;
    err.textContent = text || "";
  }

  function placeColumnMenu(menu, x, y, anchorRight) {
    var margin = 8;
    var minCap = 160;
    menu.style.maxHeight = "";
    menu.style.left = margin + "px";
    menu.style.top = margin + "px";
    var width = menu.offsetWidth || 280;
    var height = menu.offsetHeight || 280;
    var viewW = root.innerWidth || 1200;
    var viewH = root.innerHeight || 800;
    var rightEdge = anchorRight == null ? x : anchorRight;
    var left = x;
    if (left + width > viewW - margin) left = rightEdge - width;
    if (left < margin) left = margin;
    if (left + width > viewW - margin) left = Math.max(margin, viewW - margin - width);
    var top = y < margin ? margin : y;
    var spaceBelow = viewH - margin - top;
    if (height > spaceBelow) {
      var cap = spaceBelow;
      if (cap < minCap) {
        top = Math.max(margin, viewH - margin - minCap);
        cap = viewH - margin - top;
      }
      cap = Math.min(height, cap);
      if (cap < height) menu.style.maxHeight = Math.floor(cap) + "px";
    }
    menu.style.left = Math.round(left) + "px";
    menu.style.top = Math.round(top) + "px";
  }

  function openColumnMenu(pageId, x, y, anchorRight) {
    if (!COLUMN_PAGES[pageId]) return;
    menuPage = pageId;
    paintColumnMenu();
    var menu = columnMenu();
    if (!menu) return;
    menu.hidden = false;
    placeColumnMenu(menu, x, y, anchorRight);
  }

  function closeColumnMenu() {
    var menu = columnMenu();
    if (menu) menu.hidden = true;
    menuPage = "";
  }

  function saveAndApply(pageId, layout) {
    return postJson("/api/list-columns/" + encodeURIComponent(pageId), layout).then(function (data) {
      applyColumns(pageId, data.layout, data.columns);
      return data;
    });
  }

  function bindColumnConfig() {
    if (!root.document || root.document.__columnConfigBound) return;
    root.document.__columnConfigBound = true;
    root.document.addEventListener("click", function (event) {
      var target = event.target;
      if (!target || !target.closest) return;
      var reset = target.closest("[data-column-reset]");
      if (reset && menuPage) {
        postJson("/api/list-columns/" + encodeURIComponent(menuPage) + "/reset")
          .then(function (data) {
            applyColumns(menuPage, data.layout, data.columns);
          })
          .catch(function () {
            showColumnError("没恢复上");
          });
        return;
      }
      var open = target.closest("[data-column-config]");
      if (open) {
        var rect = open.getBoundingClientRect();
        openColumnMenu(open.getAttribute("data-column-config"), rect.left, rect.bottom + 4, rect.right);
        return;
      }
      var menu = columnMenu();
      if (menu && !menu.hidden && !target.closest("#column-config")) closeColumnMenu();
    });
    root.document.addEventListener("change", function (event) {
      var box = event.target && event.target.closest ? event.target.closest("#column-config input[data-column-key]") : null;
      if (!box || !menuPage) return;
      var spec = columnSpec()[menuPage];
      if (!spec || !spec.layout) return;
      var key = box.getAttribute("data-column-key");
      var hidden = (spec.layout.hidden || []).filter(function (item) {
        return item !== key;
      });
      if (!box.checked) hidden.push(key);
      var visible = (spec.layout.order || []).filter(function (item) {
        return hidden.indexOf(item) < 0;
      });
      if (!visible.length) {
        showColumnError("至少留一列");
        paintColumnMenu();
        return;
      }
      saveAndApply(menuPage, { order: spec.layout.order.slice(), hidden: hidden }).catch(function () {
        showColumnError("没保存上");
        paintColumnMenu();
      });
    });
    root.document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") closeColumnMenu();
    });
    root.document.addEventListener("contextmenu", function (event) {
      var th = event.target && event.target.closest ? event.target.closest("table[data-list] thead th") : null;
      if (!th) return;
      var pageId = th.closest("table").getAttribute("data-list");
      if (!COLUMN_PAGES[pageId]) return;
      event.preventDefault();
      openColumnMenu(pageId, event.clientX, event.clientY, event.clientX);
    });
    root.document.addEventListener("dragstart", function (event) {
      var th = event.target && event.target.closest ? event.target.closest("table[data-list] thead th[data-col]") : null;
      var li = !th && event.target && event.target.closest ? event.target.closest("#column-config li[data-col]") : null;
      var node = th || li;
      if (!node || !event.dataTransfer) return;
      headerDrag = node.getAttribute("data-col") || "";
      event.dataTransfer.setData("text/plain", headerDrag);
      event.dataTransfer.effectAllowed = "move";
    });
    root.document.addEventListener("dragover", function (event) {
      if (!headerDrag) return;
      var th = event.target && event.target.closest ? event.target.closest("table[data-list] thead th[data-col]") : null;
      var li = !th && event.target && event.target.closest ? event.target.closest("#column-config li[data-col]") : null;
      if (!th && !li) return;
      event.preventDefault();
    });
    root.document.addEventListener("drop", function (event) {
      var from = headerDrag;
      headerDrag = "";
      if (!from) return;
      var th = event.target && event.target.closest ? event.target.closest("table[data-list] thead th[data-col]") : null;
      var li = !th && event.target && event.target.closest ? event.target.closest("#column-config li[data-col]") : null;
      if (!th && !li) return;
      event.preventDefault();
      var pageId = th ? th.closest("table").getAttribute("data-list") : menuPage;
      var to = (th || li).getAttribute("data-col");
      if (!COLUMN_PAGES[pageId] || !to || to === from) return;
      var spec = columnSpec()[pageId];
      if (!spec || !spec.layout) return;
      var order = th
        ? moveVisible(spec.layout.order, spec.layout.hidden, from, to)
        : moveFull(spec.layout.order, from, to);
      saveAndApply(pageId, { order: order, hidden: (spec.layout.hidden || []).slice() }).catch(function () {
        showColumnError("没保存上");
      });
    });
  }

  var api = {
    sortRows: sortRows,
    isEmpty: isEmpty,
    formatQtyDisplay: formatQtyDisplay,
    formatQtyFull: formatQtyFull,
    formatMoney: formatMoney,
    optionLabel: optionLabel,
    daysToExpiry: daysToExpiry,
    easternDateString: easternDateString,
    perShareAvg: perShareAvg,
    isOptionRow: isOptionRow,
    truncParts: truncParts,
    csvHeaderName: csvHeaderName,
    truncHtml: truncHtml,
    formatPct: formatPct,
    groupByUnderlying: groupByUnderlying,
    totalsOf: totalsOf,
    rowCost: rowCost,
    nextSortDir: nextSortDir,
    sortSuffix: sortSuffix,
    readSort: readSort,
    writeSort: writeSort,
    readView: readView,
    writeView: writeView,
    readSegment: readSegment,
    writeSegment: writeSegment,
    setSegment: setSegment,
    rowsForSegment: rowsForSegment,
    readPnl: readPnl,
    writePnl: writePnl,
    filterRows: filterRows,
    viewRows: viewRows,
    buildCsv: buildCsv,
    csvSafeText: csvSafeText,
    plainNumber: plainNumber,
    csvFilename: csvFilename,
    sortStorageKey: sortStorageKey,
    viewStorageKey: viewStorageKey,
    pnlStorageKey: pnlStorageKey,
    applyPositions: applyPositions,
    holdingBook: holdingBook,
    heldSummary: heldSummary,
    paintHeldMarks: paintHeldMarks,
    formatShares: formatShares,
    applyOrders: applyOrders,
    applyExecutions: applyExecutions,
    applyDraftsDone: applyDraftsDone,
    sortDom: sortDom,
    markHeaders: markHeaders,
    stockHref: stockHref,
    buildGroupRow: buildGroupRow,
    moveVisible: moveVisible,
  };
  root.ListTable = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;

  if (root.PageLifecycle && root.PageLifecycle.onLogout) {
    root.PageLifecycle.onLogout(function () { lastPositions = null; });
  }
  if (root.document && root.document.readyState !== "loading") boot();
  else if (root.document) root.document.addEventListener("DOMContentLoaded", boot);
})(typeof window !== "undefined" ? window : globalThis);
