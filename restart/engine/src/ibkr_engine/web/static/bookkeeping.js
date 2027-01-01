/* 统一记账总账与明细账（#bookkeeping，ADR-0024 v11）：总账默认纯只读折叠汇总，明细账支持 + 记一笔弹窗与批量改归属。 */
(function (root) {
  "use strict";

  var state = {
    tab: "gl", // gl | journal
    preset: "month",
    start: "",
    end: "",
    person: "all",
    kind: "all",
    query: "",
    data: null,
    loading: false,
    error: "",
    reqSeq: 0,
    bound: false,
    collapsed: {},
    selectedKeys: {},
    journalSort: { key: "", dir: 0, mode: "val" },
    batchOwnerId: "",
    addModalOpen: false,
    submitting: false,
    form: {
      entry_date: "",
      type_choice: "operating_expense", // operating_expense | broker_cost | payout
      person_id: "",
      symbol: "",
      currency: "USD",
      fx_rate: "1",
      raw_amount: "",
      note: "",
      idempotency_key: ""
    }
  };

  function ui() { return root.DeskUI; }

  function csrfToken() {
    if (root.DeskCore && typeof root.DeskCore.csrfToken === "function") return root.DeskCore.csrfToken();
    var m = typeof document !== "undefined" && document.querySelector && document.querySelector('meta[name="ibkr-csrf"]');
    return m ? (m.getAttribute("content") || "") : "";
  }

  function apiJson(url, opts) {
    var o = Object.assign({}, opts || {});
    if (o.json === undefined && o.body && typeof o.body === "object") {
      o.json = o.body;
      delete o.body;
    }
    if (root.DeskCore && typeof root.DeskCore.apiJson === "function") return root.DeskCore.apiJson(url, o);
    var headers = Object.assign({ Accept: "application/json" }, o.headers || {});
    var method = String(o.method || "GET").toUpperCase();
    var payload = o.json !== undefined ? o.json : o.body;
    if (method !== "GET" && method !== "HEAD") {
      var tok = csrfToken();
      if (tok) headers["X-CSRF-Token"] = tok;
      if (payload !== undefined && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
    }
    return fetch(url, {
      method: method,
      credentials: "same-origin",
      headers: headers,
      body: payload !== undefined ? (typeof payload === "string" ? payload : JSON.stringify(payload)) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: "请求失败" }; });
    });
  }

  function toast(msg, kind) {
    if (root.DeskCore && typeof root.DeskCore.toast === "function") root.DeskCore.toast(msg, kind || "info");
  }

  function genIdemKey() {
    return "bk_" + Date.now() + "_" + Math.random().toString(36).slice(2, 8);
  }

  function ownersOn() { var U = ui(); return !U || !U.ownersOn || U.ownersOn(); }

  function buildQuery() {
    var qs = [];
    if (state.preset) qs.push("preset=" + encodeURIComponent(state.preset));
    if (state.preset === "custom") {
      if (state.start) qs.push("start=" + encodeURIComponent(state.start));
      if (state.end) qs.push("end=" + encodeURIComponent(state.end));
    }
    if (state.person && state.person !== "all" && ownersOn()) qs.push("person=" + encodeURIComponent(state.person));
    if (state.tab === "journal" && state.kind && state.kind !== "all") qs.push("kind=" + encodeURIComponent(state.kind));
    if (state.tab === "journal" && state.query) qs.push("q=" + encodeURIComponent(state.query.trim()));
    return qs.join("&");
  }

  function activePeople() {
    return ((state.data && state.data.people) || []).filter(function (p) { return p && p.active !== false; });
  }

  function allPeople() {
    return (state.data && state.data.people) || [];
  }

  function notifyOtherViews() {
    if (root.LedgerPage && typeof root.LedgerPage.refresh === "function") root.LedgerPage.refresh();
  }

  function renderGlBody(d, U) {
    var gl = (d && d.general_ledger) || {};
    var valAvail = gl.valuation_available !== false;
    function fmtGlAmt(val, naText) {
      if (val === null || val === undefined) return naText || "暂不可用";
      return U.fmtNum(val, true);
    }
    var alerts = [];
    if (!valAvail) alerts.push(U.esc(gl.valuation_error || "实盘持仓读取失败，未实现估值暂不可用"));
    if ((gl.no_fx_symbols || []).length) alerts.push(U.esc(gl.no_fx_symbols.join("、")) + " 没有汇率，没算进未实现");
    if ((gl.no_fx_fills || []).length) alerts.push(U.esc(gl.no_fx_fills.join("、")) + " 的成交还没有汇率，已实现暂按 1 比 1 算，对账单到了会改正");
    var pCount = (gl.pending_reconcile_count || 0) + (gl.needs_review_count || 0);
    if (pCount > 0) {
      alerts.push("存在 " + pCount + " 项待结单或迁移待复核记录，待美股收盘对账单核平或复核。");
    }
    var banner = alerts.length ? '<div class="dui-batch-bar"><span>' + alerts.join(" · ") + "</span></div>" : "";

    var statsHtml = U.inlineStats([
      { label: "股票已实现", value: U.fmtNum(gl.stocks_realized_usd || 0, true), cls: U.pnlCls(gl.stocks_realized_usd), tip: "与报告页股票已实现净盈亏完全同源（不重复计提借券费）" },
      { label: "未实现持仓", value: fmtGlAmt(valAvail ? (gl.stock_unrealized_usd != null ? gl.stock_unrealized_usd : 0) : null, "估值暂不可用"), cls: valAvail ? U.pnlCls(gl.stock_unrealized_usd) : "dui-muted", tip: "当前实盘未平仓浮动盈亏" },
      { label: "当期净利润", value: fmtGlAmt(valAvail ? (gl.net_profit_usd != null ? gl.net_profit_usd : 0) : null, "暂不可用"), cls: valAvail ? U.pnlCls(gl.net_profit_usd) : "dui-muted", tip: "已实现净利润 + 未实现持仓" },
      { label: "未分配利润", value: fmtGlAmt(valAvail ? (gl.undistributed_profit_usd != null ? gl.undistributed_profit_usd : 0) : null, "暂不可用"), cls: valAvail ? U.pnlCls(gl.undistributed_profit_usd) : "dui-muted", tip: "当期净利润减已分配分润" }
    ]);

    var sections = gl.sections || [];
    var rowsHtml = sections.map(function (sec) {
      var isCol = !!state.collapsed[sec.key];
      var secCls = sec.is_total ? "is-gl-total" : "is-gl-sec";
      var caret = isCol ? "▸" : "▾";
      var secRow = '<tr class="' + secCls + '">' +
        '<td><button type="button" class="dui-gl-toggle" data-bk-sec="' + U.esc(sec.key) + '"><span>' + caret + "</span><span>" + U.esc(sec.title) + "</span></button></td>" +
        '<td class="num ' + (sec.amount_usd === null ? "dui-muted" : U.pnlCls(sec.amount_usd)) + '">' + fmtGlAmt(sec.amount_usd, "暂不可用") + "</td>" +
        '<td class="num"></td>' +
      "</tr>";
      if (isCol) return secRow;
      var kids = (sec.rows || []).map(function (r) {
        return '<tr class="dui-subrow">' +
          "<td>" + U.esc(r.label) + "</td>" +
          '<td class="num ' + (r.amount_usd === null ? "dui-muted" : U.pnlCls(r.amount_usd)) + '">' + fmtGlAmt(r.amount_usd, r.na_text || "估值暂不可用") + "</td>" +
          '<td class="num"><button type="button" class="dui-link" data-bk-drill="' + U.esc(r.drill_kind || "all") + '">' + U.esc(r.drill_label || "明细") + "</button></td>" +
        "</tr>";
      }).join("");
      return secRow + kids;
    }).join("");

    return banner +
      '<div class="dui-detail-box" style="padding:8px 12px">' + statsHtml + "</div>" +
      '<div class="dui-tablewrap"><table class="dui-tbl"><thead><tr>' +
        '<th>总账科目</th><th class="num">折算金额</th><th class="num">操作</th>' +
      "</tr></thead><tbody>" + (rowsHtml || '<tr><td colspan="3" class="dui-empty">暂无总账数据</td></tr>') + "</tbody></table></div>";
  }

  function rowOwnerTargets(r) {
    if (!r || !r.can_change_owner) return [];
    if (r.switch_targets && r.switch_targets.length) return r.switch_targets;
    if (r.target_kind && r.target_kind !== "readonly" && r.target_kind !== "multi" && r.target_id) {
      return [{ kind: r.target_kind, id: r.target_id }];
    }
    return [];
  }

  function submitOwner(targets, ownerId, keys, onDone) {
    function reload() { load(); notifyOtherViews(); }
    root.OwnerChange.submit({
      apiJson: apiJson, toast: toast, onCancel: paint, onUndone: reload,
      onSaved: function (r) { if (onDone) onDone(r); reload(); }
    }, targets, ownerId, { keys: keys });
  }

  function renderJournalBody(d, U) {
    var rows = (d && (d.journal || d.entries)) || [];
    var actPeople = activePeople();
    if (!state.batchOwnerId && actPeople.length) {
      state.batchOwnerId = (d && d.default_owner) || actPeople[0].id;
    }
    var selRows = Object.keys(state.selectedKeys).filter(function (k) { return state.selectedKeys[k]; });
    var batchBar = "";
    if (selRows.length > 0 && actPeople.length && ownersOn()) {
      batchBar = '<div class="dui-batch-bar">' +
        "<span>已选 " + selRows.length + " 笔，批量改归属为：</span>" +
        U.select({ dataAttr: 'data-bk-batch-sel="1"', value: state.batchOwnerId, options: actPeople.map(function (p) { return { id: p.id, label: p.name }; }) }) +
        U.button({ label: "应用改归属", primary: true, attr: 'data-bk-batch-apply="1"' }) +
        U.button({ label: "清空", attr: 'data-bk-batch-clear="1"' }) +
      "</div>";
    }

    var selectable = rows.filter(function (r) { return r.can_change_owner; });
    var allChk = selectable.length > 0 && selectable.every(function (r) { return !!state.selectedKeys[r.row_id]; });
    var chkAllHtml = '<input type="checkbox" class="dui-chk" data-bk-chk-all="1"' + (allChk ? " checked" : "") + ' title="全选可改属行">';
    var schema = (root.LedgerSchemas && root.LedgerSchemas.getSchema("bk_journal")) || { columns: [] };
    var tbl = U.renderDeskTableBlock({
      pageId: "bk_journal",
      theadId: "bk-journal-thead",
      schema: schema,
      rows: rows,
      sort: state.journalSort,
      tieKey: function (r) { return r.row_id || String(r.id || ""); },
      chkAllHtml: chkAllHtml,
      emptyText: "当前筛选条件下暂无明细流水",
      rowAttr: function (r) {
        return 'data-bk-row="' + U.esc(r.row_id || String(r.id || "")) + '"';
      },
      renderCell: function (r, col) {
        if (col.k === "chk") {
          return {
            html: r.can_change_owner
              ? '<input type="checkbox" class="dui-chk" data-dui-stop="1" data-bk-chk="' + U.esc(r.row_id) + '"' + (state.selectedKeys[r.row_id] ? " checked" : "") + ">"
              : '<span class="dui-muted" data-tip="按持仓自动分摊记录只读">—</span>'
          };
        }
        if (col.k === "entry_date") return { html: U.esc(r.entry_date || "--") };
        if (col.k === "kind_zh") {
          return {
            html: U.esc(r.kind_zh || r.kind) + (r.category && r.category !== r.kind_zh ? (' <span class="dui-muted">· ' + U.esc(r.category) + "</span>") : "")
          };
        }
        if (col.k === "symbol") return { html: U.esc(r.symbol || "—") };
        if (col.k === "raw_amount") {
          return { html: U.fmtNum(r.raw_amount || 0, false) + " " + U.esc(r.currency || "") };
        }
        if (col.k === "amount_usd") {
          return { html: U.fmtNum(r.amount_usd, true), cls: U.pnlCls(r.amount_usd) };
        }
        if (col.k === "note") {
          return { html: U.esc(r.note || "—") + (r.needs_review ? ' <span class="dui-badge is-warn">待复核</span>' : "") };
        }
        if (col.k === "person_name") {
          var canEdit = rowOwnerTargets(r).length > 0;
          return canEdit ? {
            html: U.ownerInlineSelect({
              people: allPeople(),
              value: r.person_id || "",
              fallbackName: r.person_name || r.person_id || "--",
              conflict: !!r.owner_conflict,
              conflictTip: r.conflict_reason,
              dataAttr: 'data-bk-inline-owner="' + U.esc(r.row_id) + '"',
              tip: "行内切换此笔归属并同步报告页"
            })
          } : { html: U.esc(r.person_name || r.person_id || "--") };
        }
        if (col.k === "act") {
          return {
            html: r.can_delete
              ? '<button type="button" class="dui-link" data-bk-del="' + U.esc(r.id) + '" data-tip="删除此条手工记录">删除</button>'
              : '<span class="dui-muted">只读</span>'
          };
        }
        return { html: "" };
      }
    });

    return batchBar + tbl;
  }

  function renderAddModal(d, U) {
    if (!state.addModalOpen) return "";
    var actPeople = activePeople();
    if (!state.form.person_id && actPeople.length) state.form.person_id = (d && d.default_owner) || actPeople[0].id;
    if (!state.form.entry_date) state.form.entry_date = (d && d.cutoff_date) || new Date().toISOString().slice(0, 10);
    var ccyOptions = [{ id: "USD", label: "USD" }, { id: "HKD", label: "HKD" }, { id: "CNY", label: "CNY" }];
    var needFx = state.form.currency && state.form.currency !== "USD";

    var bodyHtml =
      '<div class="dui-form-grid">' +
        '<label class="dui-form-field"><span class="dui-form-lbl">日期（美东日历含周末）</span>' +
          U.input({ type: "date", dataAttr: 'data-bk-f="entry_date"', value: state.form.entry_date }) +
        "</label>" +
        '<label class="dui-form-field"><span class="dui-form-lbl">记账类别（股息分红由对账单自动同步）</span>' +
          U.select({
            dataAttr: 'data-bk-f="type_choice"',
            value: state.form.type_choice,
            options: [
              { id: "operating_expense", label: "订阅与运营费用" },
              { id: "broker_cost", label: "资金与借券成本" },
              { id: "payout", label: "已分配分润" }
            ]
          }) +
        "</label>" +
        (ownersOn() ? '<label class="dui-form-field"><span class="dui-form-lbl">归属（必填）</span>' +
          U.select({
            dataAttr: 'data-bk-f="person_id"',
            value: state.form.person_id,
            options: actPeople.map(function (p) { return { id: p.id, label: p.name }; })
          }) +
        "</label>" : "") +
        '<label class="dui-form-field"><span class="dui-form-lbl">关联代码（选填）</span>' +
          U.input({ type: "text", dataAttr: 'data-bk-f="symbol"', placeholder: "代码", value: state.form.symbol }) +
        "</label>" +
        '<label class="dui-form-field"><span class="dui-form-lbl">币种</span>' +
          U.select({ dataAttr: 'data-bk-f="currency"', value: state.form.currency, options: ccyOptions }) +
        "</label>" +
        '<label class="dui-form-field"><span class="dui-form-lbl">原币金额</span>' +
          U.input({ type: "number", step: "0.01", dataAttr: 'data-bk-f="raw_amount"', placeholder: "金额", value: state.form.raw_amount }) +
        "</label>" +
        (needFx ? '<label class="dui-form-field"><span class="dui-form-lbl">折算汇率</span>' + U.input({ type: "number", step: "0.0001", dataAttr: 'data-bk-f="fx_rate"', placeholder: "汇率", value: state.form.fx_rate }) + "</label>" : "") +
        '<label class="dui-form-field is-full"><span class="dui-form-lbl">备注说明</span>' +
          U.input({ type: "text", dataAttr: 'data-bk-f="note"', placeholder: "备注", value: state.form.note }) +
        "</label>" +
      "</div>";

    var foot =
      U.button({ label: "取消", attr: 'data-dui-close="1"' }) +
      U.button({ label: state.submitting ? "保存中…" : "确认记账", primary: true, attr: 'data-bk-submit="1"' });

    return U.modal({ title: "明细账 · 记一笔", bodyHtml: bodyHtml, footerHtml: foot });
  }

  function paint() {
    var host = typeof document !== "undefined" && document.getElementById("bookkeeping-root");
    var U = ui();
    if (!host || !U) return;
    var d = state.data || {};
    var personOpts = [{ id: "all", label: "全部归属" }].concat(
      allPeople().map(function (p) { return { id: p.id, label: p.name + (p.active === false ? " (已停用)" : "") }; })
    );

    var journal = state.tab === "journal";
    var topHtml = U.pageHead({
      list: true,
      title: "记账",
      count: journal ? (d.journal || d.entries || []).length : null,
      actionsHtml: U.button({ label: "导出 CSV", cls: "dui-csv", href: "/api/bookkeeping/entries.csv?" + buildQuery(), tip: "导出当前区间记账 CSV" }) +
        (journal ? U.button({ label: "+ 记一笔", primary: true, attr: 'data-bk-open-add="1"', tip: "录入运营费用、资金成本或已分配分润" }) : ""),
      filtersHtml:
      U.segmented({
        attr: "data-bk-tab",
        value: state.tab,
        items: [
          { id: "gl", label: "总账", tip: "只读利润总账（点击科目查看对应明细）" },
          { id: "journal", label: "明细账", tip: "手工补录、券商同步分红与借券费用逐笔流水" }
        ]
      }) +
      U.dateQuick({
        preset: state.preset,
        presetAttr: "data-bk-preset",
        startId: "bk-start",
        endId: "bk-end",
        start: state.start || d.start_date || "",
        end: state.end || d.end_date || ""
      }) +
      (ownersOn() ? U.select({
        dataAttr: 'data-bk-person="1"',
        value: state.person,
        tip: "按归属汇总或过滤",
        options: personOpts
      }) : "") +
      (journal ? U.select({
        dataAttr: 'data-bk-kind="1"',
        value: state.kind,
        tip: "按科目筛选明细流水",
        options: [
          { id: "all", label: "全部科目" },
          { id: "realized", label: "股票已实现盈亏" },
          { id: "unrealized", label: "股票未实现盈亏" },
          { id: "dividend", label: "股息分红" },
          { id: "income", label: "其他收入" },
          { id: "broker_cost", label: "资金与借券成本" },
          { id: "expense", label: "订阅与运营费用" },
          { id: "payout", label: "已分配分润" }
        ]
      }) : ""),
      toolsHtml: journal
        ? U.searchBox({ ariaLabel: "搜索代码、科目或备注", dataAttr: 'data-bk-q="1"', placeholder: "代码或备注", value: state.query, tip: "按代码、科目或备注搜索" }) +
          U.button({ label: "重置", attr: 'data-bk-reset="1"', tip: "重置过滤条件" }) +
          U.button({ label: "列", attr: 'data-bk-cols-btn="1" data-dt-cols-btn="1"', tip: "列设置" })
        : ""
    });
    var bodyHtml = "";
    if (state.error) {
      bodyHtml = U.errorBlock({ message: state.error, retryAttr: 'data-bk-retry="1"' });
    } else if (state.loading && !state.data) {
      bodyHtml = U.stateBlock({ kind: "loading" });
    } else if (state.tab === "journal") {
      bodyHtml = renderJournalBody(d, U);
    } else {
      bodyHtml = renderGlBody(d, U);
    }

    var was = document.activeElement, typing = was && was.hasAttribute && was.hasAttribute("data-bk-q") ? was.selectionStart : -1;
    host.innerHTML = topHtml + bodyHtml + renderAddModal(d, U);
    var box = typing >= 0 && host.querySelector("[data-bk-q]");
    if (box) { box.focus(); box.setSelectionRange(typing, typing); }  // 整页重画，光标放回去接着打
    if (state.tab === "journal" && root.LedgerSchemas) {
      root.LedgerSchemas.bindTable("bk-journal-thead", "bk_journal", state.journalSort, function (nextSort) {
        state.journalSort = nextSort;
        paint();
      }, paint);
    }
    bindOnce(host);
  }

  var _queryTimer = 0;
  function load() {
    var seq = ++state.reqSeq;
    state.loading = true;
    state.error = "";
    paint();
    return apiJson("/api/bookkeeping/summary?" + buildQuery()).then(function (res) {
      if (seq !== state.reqSeq) return;
      state.loading = false;
      if (!res || res.ok === false) {
        state.error = (res && res.error) || "加载记账数据失败";
        paint();
        if (root.DeskAIUIRegistry && root.DeskAIUIRegistry.notifyReady) root.DeskAIUIRegistry.notifyReady("bookkeeping");
        return;
      }
      state.data = res;
      if (!state.start && res.start_date) state.start = res.start_date;
      if (!state.end && res.end_date) state.end = res.end_date;
      paint();
      if (root.DeskAIUIRegistry && root.DeskAIUIRegistry.notifyReady) root.DeskAIUIRegistry.notifyReady("bookkeeping");
    }).catch(function () {
      if (seq !== state.reqSeq) return;
      state.loading = false;
      state.error = "网络异常，加载记账数据失败";
      paint();
      if (root.DeskAIUIRegistry && root.DeskAIUIRegistry.notifyReady) root.DeskAIUIRegistry.notifyReady("bookkeeping");
    });
  }

  var _addEscRegistered = false;
  function setAddModalOpen(open) {
    var next = !!open;
    state.addModalOpen = next;
    if (next) {
      if (!_addEscRegistered && root.DeskCore && root.DeskCore.pushEsc) {
        _addEscRegistered = true;
        root.DeskCore.pushEsc("bookkeeping-add-modal", function () {
          _addEscRegistered = false;
          state.addModalOpen = false;
          paint();
        });
      }
    } else if (_addEscRegistered) {
      _addEscRegistered = false;
      if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc("bookkeeping-add-modal");
    }
  }

  function submitAdd() {
    if (state.submitting) return;
    var f = state.form;
    var kind = f.type_choice === "payout" ? "payout" : "expense";
    var cat = f.type_choice === "broker_cost" ? "资金与借券成本" : (f.type_choice === "payout" ? "利润分配" : "订阅与运营费用");
    if (!f.idempotency_key) f.idempotency_key = genIdemKey();
    state.submitting = true;
    paint();
    apiJson("/api/bookkeeping/entries", {
      method: "POST",
      json: {
        entry_date: f.entry_date,
        kind: kind,
        category: cat,
        person_id: f.person_id,
        symbol: (f.symbol || "").trim().toUpperCase(),
        currency: f.currency || "USD",
        fx_rate: f.currency === "USD" ? 1 : Number(f.fx_rate || 1),
        raw_amount: Number(f.raw_amount),
        note: (f.note || "").trim(),
        idempotency_key: f.idempotency_key
      }
    }).then(function (r) {
      state.submitting = false;
      if (r && r.ok) {
        setAddModalOpen(false);
        state.form.raw_amount = "";
        state.form.note = "";
        state.form.symbol = "";
        state.form.idempotency_key = "";
        toast("已入账明细流水并汇总总账");
        load();
        notifyOtherViews();
      } else {
        toast((r && r.error) || "保存失败", "error");
        paint();
      }
    }).catch(function () {
      state.submitting = false;
      toast("保存失败", "error");
      paint();
    });
  }

  function bindOnce(host) {
    if (state.bound) return;
    state.bound = true;

    host.addEventListener("click", function (ev) {
      var t = ev.target;
      if (!t || !t.closest) return;
      if (t.hasAttribute && t.hasAttribute("data-dui-mask")) {
        setAddModalOpen(false);
        paint();
        return;
      }
      if (t.closest("[data-dui-close]")) {
        setAddModalOpen(false);
        paint();
        return;
      }
      if (t.closest("[data-bk-retry]")) { load(); return; }
      var tabBtn = t.closest("[data-bk-tab]");
      if (tabBtn) {
        var nextTab = tabBtn.getAttribute("data-bk-tab");
        state.tab = nextTab === "entries" ? "journal" : (nextTab || "gl");
        load();
        return;
      }
      var preBtn = t.closest("[data-bk-preset]");
      if (preBtn) {
        var p = preBtn.getAttribute("data-bk-preset") || "month";
        state.preset = p;
        if (p === "custom") { paint(); return; }
        load();
        return;
      }
      var secBtn = t.closest("[data-bk-sec]");
      if (secBtn) {
        var sk = secBtn.getAttribute("data-bk-sec");
        state.collapsed[sk] = !state.collapsed[sk];
        paint();
        return;
      }
      var drillBtn = t.closest("[data-bk-drill]");
      if (drillBtn) {
        state.kind = drillBtn.getAttribute("data-bk-drill") || "all";
        state.tab = "journal";
        load();
        return;
      }
      if (t.closest("[data-bk-open-add]")) {
        setAddModalOpen(true);
        state.form.idempotency_key = genIdemKey();
        paint();
        return;
      }
      if (t.closest("[data-bk-submit]")) { submitAdd(); return; }
      if (t.closest("[data-bk-reset]")) {
        state.kind = "all";
        state.query = "";
        state.selectedKeys = {};
        load();
        return;
      }
      var delBtn = t.closest("[data-bk-del]");
      if (delBtn) {
        var did = delBtn.getAttribute("data-bk-del");
        apiJson("/api/bookkeeping/entries/" + encodeURIComponent(did), { method: "DELETE" }).then(function (r) {
          if (r && r.ok) {
            toast("已删除记账分录");
            load();
            notifyOtherViews();
          } else {
            toast((r && r.error) || "删除失败", "error");
          }
        });
        return;
      }
      if (t.closest("[data-bk-cols-btn]") && root.LedgerSchemas) {
        root.LedgerSchemas.openColsModal("bk_journal", t.closest("[data-bk-cols-btn]"), paint);
        return;
      }
      if (t.closest("[data-bk-batch-clear]")) {
        state.selectedKeys = {};
        paint();
        return;
      }
      if (t.closest("[data-bk-batch-apply]")) {
        var rows = (state.data && (state.data.journal || [])) || [];
        var tgts = [];
        rows.forEach(function (r) {
          if (state.selectedKeys[r.row_id]) {
            rowOwnerTargets(r).forEach(function (tg) { tgts.push(tg); });
          }
        });
        if (!tgts.length || !state.batchOwnerId) return;
        submitOwner(tgts, state.batchOwnerId, [], function () { state.selectedKeys = {}; });
      }
    });

    host.addEventListener("change", function (ev) {
      var t = ev.target;
      if (!t || !t.getAttribute) return;
      if (t.hasAttribute("data-bk-inline-owner")) {
        var rid = t.getAttribute("data-bk-inline-owner");
        var jRows = (state.data && (state.data.journal || state.data.entries)) || [];
        var found = jRows.find(function (x) { return x.row_id === rid; });
        var tgts2 = rowOwnerTargets(found);
        if (!tgts2.length || !t.value) return;
        submitOwner(tgts2, t.value, [found.kind === "unrealized" ? root.OwnerChange.lotKey(rid.replace(/^[a-z]+:/, "")) : root.OwnerChange.rowKey(rid.replace(/^rt:/, ""))]);
        return;
      }
      if (t.id === "bk-start") { state.preset = "custom"; state.start = t.value; load(); return; }
      if (t.id === "bk-end") { state.preset = "custom"; state.end = t.value; load(); return; }
      if (t.hasAttribute("data-bk-person")) { state.person = t.value || "all"; load(); return; }
      if (t.hasAttribute("data-bk-kind")) { state.kind = t.value || "all"; load(); return; }
      if (t.hasAttribute("data-bk-batch-sel")) { state.batchOwnerId = t.value; return; }
      if (t.hasAttribute("data-bk-chk-all")) {
        var on = !!t.checked;
        var rows = (state.data && (state.data.journal || [])) || [];
        rows.forEach(function (r) {
          if (r.can_change_owner) {
            if (on) state.selectedKeys[r.row_id] = true;
            else delete state.selectedKeys[r.row_id];
          }
        });
        paint();
        return;
      }
      if (t.hasAttribute("data-bk-chk")) {
        var rk = t.getAttribute("data-bk-chk");
        if (t.checked) state.selectedKeys[rk] = true;
        else delete state.selectedKeys[rk];
        paint();
        return;
      }
      if (t.hasAttribute("data-bk-f")) {
        var fk = t.getAttribute("data-bk-f");
        state.form[fk] = t.value;
        if (fk === "currency") paint();
      }
    });

    host.addEventListener("input", function (ev) {
      var t = ev.target;
      if (!t || !t.getAttribute) return;
      if (t.hasAttribute("data-bk-q")) {
        state.query = t.value || "";
        clearTimeout(_queryTimer);
        _queryTimer = setTimeout(load, 250);
        return;
      }
      if (t.hasAttribute("data-bk-f")) {
        state.form[t.getAttribute("data-bk-f")] = t.value;
      }
    });
  }

  function setViewFilter(p) {
    var o = p || {};
    if (o.tab === "gl" || o.tab === "journal") state.tab = o.tab;
    if (o.preset) state.preset = String(o.preset);
    if (o.start !== undefined) state.start = String(o.start || "");
    if (o.end !== undefined) state.end = String(o.end || "");
    if (o.person !== undefined) state.person = String(o.person || "all");
    if (o.kind !== undefined) state.kind = String(o.kind || "all");
    if (o.query !== undefined) state.query = String(o.query || "");
    return load();
  }

  function freshEntryForm() {
    var d = state.data || {};
    var act = activePeople();
    return {
      entry_date: (d && d.cutoff_date) || new Date().toISOString().slice(0, 10),
      type_choice: "operating_expense",
      person_id: (d && d.default_owner) || (act[0] && act[0].id) || "",
      symbol: "",
      currency: "USD",
      fx_rate: "1",
      raw_amount: "",
      note: "",
      idempotency_key: genIdemKey()
    };
  }

  function prefillEntry(p) {
    var o = p || {};
    state.tab = "journal";
    if (o.clear) {
      state.form = freshEntryForm();
      var hasDraftField =
        o.entry_type !== undefined ||
        o.entry_date !== undefined ||
        o.person !== undefined ||
        o.symbol !== undefined ||
        o.currency !== undefined ||
        o.amount !== undefined ||
        o.fx_rate !== undefined ||
        o.note !== undefined;
      if (o.open_modal !== true && !hasDraftField) {
        setAddModalOpen(false);
        paint();
        return { ok: true, modal_open: false, cleared: true, form: Object.assign({}, state.form) };
      }
    }
    if (o.open_modal === false) {
      setAddModalOpen(false);
      paint();
      return { ok: true, modal_open: false };
    }
    if (!state.form.idempotency_key) state.form.idempotency_key = genIdemKey();
    setAddModalOpen(true);
    if (o.entry_type && ["operating_expense", "broker_cost", "payout"].indexOf(o.entry_type) >= 0) {
      state.form.type_choice = o.entry_type;
    }
    if (o.entry_date) state.form.entry_date = String(o.entry_date);
    if (o.person) {
      var wantP = String(o.person).trim();
      var act = activePeople();
      var matched = act.find(function (x) { return x.id === wantP || x.name === wantP; });
      state.form.person_id = matched ? matched.id : wantP;
    }
    if (o.symbol !== undefined) state.form.symbol = String(o.symbol || "").toUpperCase();
    if (o.currency) state.form.currency = String(o.currency).toUpperCase();
    if (o.amount !== undefined) state.form.raw_amount = String(o.amount);
    if (o.fx_rate !== undefined) state.form.fx_rate = String(o.fx_rate);
    if (o.note !== undefined) state.form.note = String(o.note || "");
    paint();
    return { ok: true, modal_open: true, form: Object.assign({}, state.form) };
  }

  if (root.addEventListener) {
    root.addEventListener("hashchange", function () {
      var h = String((root.location && root.location.hash) || "");
      if (h.indexOf("#bookkeeping") !== 0 && state.addModalOpen) {
        setAddModalOpen(false);
        paint();
      }
    });
  }

  root.BookkeepingPage = {
    open: function () { return load(); },
    refresh: load,
    render: paint,
    setViewFilter: setViewFilter,
    prefillEntry: prefillEntry,
    _state: state
  };
})(typeof window !== "undefined" ? window : globalThis);
