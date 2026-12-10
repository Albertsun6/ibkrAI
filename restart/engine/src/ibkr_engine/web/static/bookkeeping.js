/* 独立多人记账管理工具（#bookkeeping，window.BookkeepingPage，ADR-0019）。100% 经由 window.DeskUI 装配。 */
(function (root) {
  "use strict";

  var state = {
    tab: "entries",
    preset: "month",
    start: "",
    end: "",
    person: "all",
    query: "",
    data: null,
    loading: false,
    error: "",
    reqSeq: 0,
    bound: false,
    form: {
      entry_date: "",
      kind: "expense",
      category: "",
      person_id: "",
      symbol: "",
      currency: "USD",
      raw_amount: "",
      note: ""
    },
    newPerson: { name: "", role: "" },
    editPersonId: "",
    editPersonName: "",
    editPersonRole: ""
  };

  function ui() { return root.DeskUI; }

  function csrfToken() {
    var m = typeof document !== "undefined" && document.querySelector && document.querySelector('meta[name="ibkr-csrf"]');
    return m ? (m.getAttribute("content") || "") : "";
  }

  function apiJson(url, opts) {
    var o = Object.assign({}, opts || {});
    if (o.json === undefined && o.body && typeof o.body === "object") {
      o.json = o.body;
      delete o.body;
    }
    if (root.DeskCore && typeof root.DeskCore.apiJson === "function") {
      return root.DeskCore.apiJson(url, o);
    }
    var headers = Object.assign({ Accept: "application/json" }, o.headers || {});
    var method = String(o.method || "GET").toUpperCase();
    var payload = o.json !== undefined ? o.json : o.body;
    if (method !== "GET" && method !== "HEAD") {
      var tok = csrfToken();
      if (tok) headers["X-CSRF-Token"] = tok;
      if (payload !== undefined && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
      }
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
    if (root.DeskCore && typeof root.DeskCore.toast === "function") {
      root.DeskCore.toast(msg, kind || "info");
    }
  }

  function buildQuery() {
    var qs = [];
    if (state.preset) qs.push("preset=" + encodeURIComponent(state.preset));
    if (state.preset === "custom") {
      if (state.start) qs.push("start=" + encodeURIComponent(state.start));
      if (state.end) qs.push("end=" + encodeURIComponent(state.end));
    }
    if (state.person && state.person !== "all") qs.push("person=" + encodeURIComponent(state.person));
    if (state.query) qs.push("q=" + encodeURIComponent(state.query));
    return qs.join("&");
  }

  function activePeople() {
    return ((state.data && state.data.people) || []).filter(function (p) { return p && p.active !== false; });
  }

  function allPeople() {
    return (state.data && state.data.people) || [];
  }

  function syncPeopleConsumers() {
    if (root.TradesHistory && typeof root.TradesHistory.refresh === "function") {
      root.TradesHistory.refresh();
    }
  }

  function render() {
    var host = typeof document !== "undefined" ? document.getElementById("bookkeeping-root") : null;
    var U = ui();
    if (!host || !U) return;

    var d = state.data || {};
    var sum = d.summary || { trade_realized_usd: 0, dividend_income_usd: 0, expense_usd: 0, payout_usd: 0, combined_net_usd: 0 };
    var actP = activePeople();
    var allP = allPeople();
    var q = buildQuery();
    var csvUrl = "/api/bookkeeping/entries.csv" + (q ? "?" + q : "");

    if (!state.form.entry_date) {
      state.form.entry_date = d.cutoff_date || new Date().toISOString().slice(0, 10);
    }

    var personFilterOpts = [{ id: "all", label: "全部人员" }].concat(
      allP.map(function (p) { return { id: p.id, label: p.active === false ? (p.name + " (停用)") : p.name }; })
    );

    var row1 =
      U.inlineStats([
        { label: "交易已实现", value: U.fmtNum(sum.trade_realized_usd || 0, true), cls: U.pnlCls(sum.trade_realized_usd), tip: "只读联动同期交易历史已实现净盈亏" },
        { label: "分红收入", value: U.fmtNum(sum.dividend_income_usd || 0, true), cls: "dui-up", tip: "现金分红与其他收入合计" },
        { label: "费用", value: U.fmtNum(sum.expense_usd || 0, true), cls: "dui-down", tip: "手动登记费用支出合计" },
        { label: "净收益", value: U.fmtNum(sum.combined_net_usd || 0, true), cls: U.pnlCls(sum.combined_net_usd), tip: "交易已实现 + 分红收入 + 费用（结算发放不重复扣减）" }
      ]) +
      '<div class="dui-spacer">' +
        U.segmented({
          attr: "data-bk-tab",
          value: state.tab,
          items: [
            { id: "entries", label: "流水" },
            { id: "people", label: "人员" }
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
        U.select({
          id: "bk-person-filter",
          value: state.person,
          tip: "按人员筛选流水",
          options: personFilterOpts
        }) +
        U.input({
          id: "bk-q",
          cls: "dui-inp-sym",
          placeholder: "备注",
          value: state.query,
          tip: "搜索分类、标的或备注"
        }) +
        U.button({
          label: "导出",
          href: csvUrl,
          tip: "导出记账流水 CSV"
        }) +
      "</div>";

    var row2 = "";
    if (state.tab === "entries") {
      var entryPersonOpts = [{ id: "", label: "公共" }].concat(
        actP.map(function (p) { return { id: p.id, label: p.name }; })
      );
      row2 =
        U.input({ id: "bk-f-date", type: "date", cls: "dui-inp-date", value: state.form.entry_date, tip: "记账日期" }) +
        U.select({
          id: "bk-f-kind",
          value: state.form.kind,
          tip: "记账类型",
          options: [
            { id: "expense", label: "费用支出" },
            { id: "dividend", label: "现金分红" },
            { id: "income", label: "其他收入" },
            { id: "payout", label: "人员结算" }
          ]
        }) +
        U.input({ id: "bk-f-cat", cls: "dui-inp-sym", placeholder: "分类", value: state.form.category, tip: "费用或收入分类" }) +
        U.select({ id: "bk-f-person", value: state.form.person_id, tip: "关联人员（与交易人互通）", options: entryPersonOpts }) +
        U.input({ id: "bk-f-sym", cls: "dui-inp-sym", placeholder: "代码", value: state.form.symbol, tip: "关联标的（可选）" }) +
        U.select({
          id: "bk-f-ccy",
          value: state.form.currency,
          tip: "入账币种",
          options: [
            { id: "USD", label: "美元" },
            { id: "HKD", label: "港元" }
          ]
        }) +
        U.input({ id: "bk-f-amt", type: "number", step: "0.01", cls: "dui-inp-amt", placeholder: "金额", value: state.form.raw_amount, tip: "输入正数，系统按类型自动记正负" }) +
        U.input({ id: "bk-f-note", cls: "dui-inp-note", placeholder: "备注", value: state.form.note }) +
        U.button({ id: "bk-f-submit", label: "记一笔", primary: true });
    } else {
      row2 =
        U.input({ id: "bk-p-name", cls: "dui-inp-amt", placeholder: "姓名", value: state.newPerson.name, tip: "新增成员姓名" }) +
        U.input({ id: "bk-p-role", cls: "dui-inp-note", placeholder: "角色", value: state.newPerson.role, tip: "成员角色标签" }) +
        U.button({ id: "bk-p-add", label: "+ 添加人员", primary: true });
    }

    var tableHtml = "";
    if (state.loading && !state.data) {
      tableHtml = '<div class="dui-empty">加载中...</div>';
    } else if (state.error) {
      tableHtml = U.errorBlock({ message: state.error, retryAttr: 'data-bk-retry="1"' });
    } else if (state.tab === "entries") {
      var eRows = (d.entries || []).map(function (e) {
        var amtCls = e.kind === "payout" ? "dui-muted" : U.pnlCls(e.amount_usd);
        var amtTip = e.currency && e.currency !== "USD"
          ? ("原币 " + U.fmtNum(e.raw_amount, false) + " · 汇率 " + e.fx_rate)
          : "";
        return {
          cells: [
            { html: U.esc(e.entry_date || "") },
            { html: U.esc(e.kind_zh || "") },
            { html: U.esc(e.category || "") },
            { html: U.esc(e.person_name || "公共") },
            { html: U.esc(e.symbol || "--") },
            { html: '<span class="' + amtCls + '">' + U.fmtNum(e.amount_usd, true) + "</span>", tip: amtTip },
            { html: U.esc(e.note || "") },
            { html: '<button type="button" class="dui-link is-danger" data-bk-del="' + U.esc(String(e.id)) + '">删除</button>' }
          ]
        };
      });
      tableHtml = U.expandableTable({
        columns: [
          { label: "日期" },
          { label: "类型" },
          { label: "分类" },
          { label: "人员" },
          { label: "股票" },
          { label: "金额", align: "right" },
          { label: "备注" },
          { label: "操作", align: "right" }
        ],
        rows: eRows,
        emptyText: "暂无记账流水"
      });
    } else {
      var pRows = (d.by_person || []).map(function (p) {
        var editing = state.editPersonId && state.editPersonId === p.id;
        var nameCell = editing
          ? U.input({ id: "bk-edit-name", cls: "dui-inp-amt", placeholder: "姓名", value: state.editPersonName })
          : '<span class="dui-sym-main">' + U.esc(p.name) + (p.active === false ? " (停用)" : "") + "</span>";
        var roleCell = editing
          ? U.input({ id: "bk-edit-role", cls: "dui-inp-amt", placeholder: "角色", value: state.editPersonRole })
          : U.esc(p.role || "--");
        var actHtml = "";
        if (p.id) {
          if (editing) {
            actHtml = '<button type="button" class="dui-link" data-bk-psave="' + U.esc(p.id) + '">保存</button>' +
              '<button type="button" class="dui-link" data-bk-pcancel="1">取消</button>';
          } else {
            actHtml = '<button type="button" class="dui-link" data-bk-pview="' + U.esc(p.id) + '">查账</button>' +
              '<button type="button" class="dui-link" data-bk-pedit="' + U.esc(p.id) + '">改名</button>' +
              '<button type="button" class="dui-link' + (p.active !== false ? " is-danger" : "") + '" data-bk-ptoggle="' + U.esc(p.id) + '">' +
                (p.active !== false ? "停用" : "启用") +
              "</button>";
          }
        }
        return {
          rowCls: p.active === false ? "is-dim" : "",
          cells: [
            { html: nameCell },
            { html: roleCell },
            { html: String(p.entry_count || 0) },
            { html: '<span class="dui-down">' + U.fmtNum(p.expense_usd || 0, true) + "</span>" },
            { html: '<span class="dui-up">' + U.fmtNum(p.dividend_income_usd || 0, true) + "</span>" },
            { html: U.fmtNum(p.payout_usd || 0, false) },
            { html: actHtml }
          ]
        };
      });
      tableHtml = U.expandableTable({
        columns: [
          { label: "姓名" },
          { label: "角色" },
          { label: "笔数", align: "right" },
          { label: "费用支出", align: "right" },
          { label: "分红收入", align: "right" },
          { label: "结算发放", align: "right" },
          { label: "操作", align: "right" }
        ],
        rows: pRows,
        emptyText: "暂无人员"
      });
    }

    host.innerHTML = U.topPanel([row1, row2]) + tableHtml;
  }

  function load() {
    var seq = ++state.reqSeq;
    state.loading = true;
    state.error = "";
    if (!state.data) render();
    var q = buildQuery();
    return apiJson("/api/bookkeeping/summary" + (q ? "?" + q : "")).then(function (res) {
      if (seq !== state.reqSeq) return;
      state.loading = false;
      if (res && res.ok) {
        state.data = res;
        if (!state.start && res.start_date) state.start = res.start_date;
        if (!state.end && res.end_date) state.end = res.end_date;
      } else {
        state.error = (res && (res.error || res.message)) || "记账数据加载失败";
        toast(state.error, "error");
      }
      render();
    }).catch(function () {
      if (seq !== state.reqSeq) return;
      state.loading = false;
      state.error = "网络异常，记账数据未刷新";
      toast(state.error, "error");
      render();
    });
  }

  var qTimer = null;

  function submitEntry() {
    var amt = Number(state.form.raw_amount);
    if (!isFinite(amt) || amt <= 0) {
      toast("请输入大于 0 的金额", "error");
      return;
    }
    var fx = state.form.currency === "HKD" ? 0.1282 : 1.0;
    apiJson("/api/bookkeeping/entries", {
      method: "POST",
      json: {
        entry_date: state.form.entry_date,
        kind: state.form.kind,
        category: state.form.category,
        person_id: state.form.person_id,
        symbol: state.form.symbol,
        currency: state.form.currency,
        fx_rate: fx,
        raw_amount: amt,
        note: state.form.note
      }
    }).then(function (res) {
      if (res && res.ok) {
        state.form.raw_amount = "";
        state.form.note = "";
        state.form.symbol = "";
        toast("已记账");
        load();
      } else {
        toast((res && res.error) || "记账失败", "error");
      }
    });
  }

  function submitPerson() {
    var name = (state.newPerson.name || "").trim();
    if (!name) { toast("请输入姓名", "error"); return; }
    apiJson("/api/bookkeeping/people", {
      method: "POST",
      json: { name: name, role: (state.newPerson.role || "").trim() }
    }).then(function (res) {
      if (res && res.ok) {
        state.newPerson.name = "";
        state.newPerson.role = "";
        toast("已添加人员");
        load();
        syncPeopleConsumers();
      } else {
        toast((res && res.error) || "添加失败", "error");
      }
    });
  }

  function bindHost() {
    var host = typeof document !== "undefined" ? document.getElementById("bookkeeping-root") : null;
    if (!host || state.bound) return;
    state.bound = true;

    host.addEventListener("click", function (ev) {
      var t = ev.target;
      if (!t || !t.closest) return;

      if (t.closest("[data-bk-retry]")) { load(); return; }

      var tabBtn = t.closest("[data-bk-tab]");
      if (tabBtn) {
        state.tab = tabBtn.getAttribute("data-bk-tab") || "entries";
        render();
        return;
      }

      var pBtn = t.closest("[data-bk-preset]");
      if (pBtn) {
        var nextP = pBtn.getAttribute("data-bk-preset") || "month";
        state.preset = nextP;
        if (nextP === "custom" && state.data) {
          state.start = state.start || state.data.start_date || "";
          state.end = state.end || state.data.end_date || "";
          render();
          return;
        }
        load();
        return;
      }

      if (t.closest("#bk-f-submit")) { submitEntry(); return; }
      if (t.closest("#bk-p-add")) { submitPerson(); return; }

      var delBtn = t.closest("[data-bk-del]");
      if (delBtn) {
        var eid = delBtn.getAttribute("data-bk-del");
        apiJson("/api/bookkeeping/entries/" + encodeURIComponent(eid), { method: "DELETE" }).then(function (res) {
          if (res && res.ok) { toast("已删除"); load(); }
          else toast((res && res.error) || "删除失败", "error");
        });
        return;
      }

      var viewBtn = t.closest("[data-bk-pview]");
      if (viewBtn) {
        state.person = viewBtn.getAttribute("data-bk-pview") || "all";
        state.tab = "entries";
        load();
        return;
      }

      var editBtn = t.closest("[data-bk-pedit]");
      if (editBtn) {
        var pid = editBtn.getAttribute("data-bk-pedit");
        var found = allPeople().filter(function (x) { return x.id === pid; })[0];
        if (!found) return;
        state.editPersonId = pid;
        state.editPersonName = found.name || "";
        state.editPersonRole = found.role || "";
        render();
        return;
      }

      if (t.closest("[data-bk-pcancel]")) {
        state.editPersonId = "";
        render();
        return;
      }

      var saveBtn = t.closest("[data-bk-psave]");
      if (saveBtn) {
        var spid = saveBtn.getAttribute("data-bk-psave");
        apiJson("/api/bookkeeping/people/" + encodeURIComponent(spid), {
          method: "PUT",
          json: { name: state.editPersonName, role: state.editPersonRole }
        }).then(function (res) {
          if (res && res.ok) {
            state.editPersonId = "";
            toast("已更新人员");
            load();
            syncPeopleConsumers();
          } else {
            toast((res && res.error) || "更新失败", "error");
          }
        });
        return;
      }

      var togBtn = t.closest("[data-bk-ptoggle]");
      if (togBtn) {
        var tpid = togBtn.getAttribute("data-bk-ptoggle");
        var target = allPeople().filter(function (x) { return x.id === tpid; })[0];
        if (!target) return;
        apiJson("/api/bookkeeping/people/" + encodeURIComponent(tpid), {
          method: "PUT",
          json: { active: target.active === false }
        }).then(function (res) {
          if (res && res.ok) {
            toast(target.active === false ? "已启用" : "已停用");
            load();
            syncPeopleConsumers();
          } else {
            toast((res && res.error) || "操作失败", "error");
          }
        });
      }
    });

    host.addEventListener("change", function (ev) {
      var t = ev.target;
      if (!t) return;
      if (t.id === "bk-start") { state.start = t.value; state.preset = "custom"; load(); return; }
      if (t.id === "bk-end") { state.end = t.value; state.preset = "custom"; load(); return; }
      if (t.id === "bk-person-filter") { state.person = t.value || "all"; load(); return; }
      if (t.id === "bk-f-date") { state.form.entry_date = t.value; return; }
      if (t.id === "bk-f-kind") { state.form.kind = t.value; return; }
      if (t.id === "bk-f-person") { state.form.person_id = t.value; return; }
      if (t.id === "bk-f-ccy") { state.form.currency = t.value; return; }
    });

    host.addEventListener("input", function (ev) {
      var t = ev.target;
      if (!t) return;
      if (t.id === "bk-q") {
        state.query = (t.value || "").trim();
        clearTimeout(qTimer);
        qTimer = setTimeout(load, 220);
        return;
      }
      if (t.id === "bk-f-cat") { state.form.category = t.value; return; }
      if (t.id === "bk-f-sym") { state.form.symbol = (t.value || "").toUpperCase(); return; }
      if (t.id === "bk-f-amt") { state.form.raw_amount = t.value; return; }
      if (t.id === "bk-f-note") { state.form.note = t.value; return; }
      if (t.id === "bk-p-name") { state.newPerson.name = t.value; return; }
      if (t.id === "bk-p-role") { state.newPerson.role = t.value; return; }
      if (t.id === "bk-edit-name") { state.editPersonName = t.value; return; }
      if (t.id === "bk-edit-role") { state.editPersonRole = t.value; return; }
    });
  }

  function open() {
    bindHost();
    return load();
  }

  root.BookkeepingPage = {
    open: open,
    refresh: load,
    render: render,
    _state: state
  };
})(typeof window !== "undefined" ? window : globalThis);
