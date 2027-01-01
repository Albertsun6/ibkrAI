/* 设置页 -> 归属管理与对账配置面板（#owner-settings-box，ADR-0024 v11）。 */
(function (root) {
  "use strict";

  var state = {
    people: [],
    defaultOwner: "",
    config: null,
    flexQueryId: "",
    tcQueryId: "",
    newName: "",
    newRole: "",
    disableTargetId: "",
    successorId: "",
    loading: false,
    error: "",
    bound: false
  };

  function ui() { return root.DeskUI; }

  function csrfToken() {
    if (root.DeskCore && typeof root.DeskCore.csrfToken === "function") return root.DeskCore.csrfToken();
    var m = typeof document !== "undefined" && document.querySelector && document.querySelector('meta[name="ibkr-csrf"]');
    return m ? (m.getAttribute("content") || "") : "";
  }

  function apiJson(url, opts) {
    var o = Object.assign({}, opts || {});
    if (root.DeskCore && typeof root.DeskCore.apiJson === "function") return root.DeskCore.apiJson(url, o);
    var headers = Object.assign({ Accept: "application/json" }, o.headers || {});
    var method = String(o.method || "GET").toUpperCase();
    var body = o.json !== undefined ? o.json : o.body;
    if (method !== "GET" && method !== "HEAD") {
      var tok = csrfToken();
      if (tok) headers["X-CSRF-Token"] = tok;
      if (body !== undefined && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
    }
    return fetch(url, {
      method: method,
      credentials: "same-origin",
      headers: headers,
      body: body !== undefined ? (typeof body === "string" ? body : JSON.stringify(body)) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: "请求失败" }; });
    });
  }

  function toast(msg, kind) {
    if (root.DeskCore && typeof root.DeskCore.toast === "function") root.DeskCore.toast(msg, kind || "info");
  }

  function notifyConsumers() {
    if (root.LedgerPage && typeof root.LedgerPage.refresh === "function") root.LedgerPage.refresh();
    if (root.BookkeepingPage && typeof root.BookkeepingPage.refresh === "function") root.BookkeepingPage.refresh();
  }

  function giftText(cfg) {
    var g = (cfg && cfg.gifted_stocks) || {};
    return Object.keys(g).map(function (k) { return k + " " + g[k]; }).join(", ");
  }

  function parseGifts(text) {
    var out = {};
    var ok = String(text || "").split(/[,，]/).every(function (part) {
      var bits = part.trim().split(/\s+/);
      if (!bits[0]) return true;
      if (bits.length !== 2 || !(Number(bits[1]) > 0)) return false;
      out[bits[0].toUpperCase()] = Number(bits[1]);
      return true;
    });
    return ok ? out : null;
  }

  function load() {
    state.loading = true;
    state.error = "";
    paint();
    return Promise.all([
      apiJson("/api/bookkeeping/people"),
      apiJson("/api/reports/traders/config")
    ]).then(function (arr) {
      state.loading = false;
      var pRes = arr[0] || {};
      var cRes = arr[1] || {};
      if (!pRes.ok) {
        state.error = pRes.error || "加载归属设置失败";
        paint();
        return;
      }
      state.people = pRes.people || [];
      state.defaultOwner = pRes.default_owner || pRes.default_trader || "";
      state.config = cRes.config || {};
      state.giftText = giftText(state.config);
      var fm = cRes.flex_meta || {};
      state.flexQueryId = fm.query_id || "";
      state.tcQueryId = fm.trade_confirm_query_id || "";
      paint();
    }).catch(function () {
      state.loading = false;
      state.error = "网络异常，加载归属设置失败";
      paint();
    });
  }

  function paint() {
    var body = typeof document !== "undefined" && document.getElementById("owner-settings-body");
    var badge = typeof document !== "undefined" && document.getElementById("owner-settings-badge");
    var U = ui();
    if (!body || !U) return;

    var activeList = state.people.filter(function (p) { return p.active !== false; });
    if (badge) {
      var defObj = state.people.find(function (p) { return p.id === state.defaultOwner; });
      badge.textContent = "默认：" + (defObj ? defObj.name : (state.defaultOwner || "—"));
    }
    if (state.error) {
      body.innerHTML = U.stateBlock({ kind: "error", message: state.error, retryAttr: 'data-os-retry="1"' });
      return;
    }
    if (state.loading && !state.people.length) {
      body.innerHTML = U.stateBlock({ kind: "loading" });
      return;
    }

    var defSelHtml = U.select({
      dataAttr: 'data-os-default="1"',
      value: state.defaultOwner,
      tip: "仅对新成交与未归属自动同步单据生效，绝不追溯改写历史",
      options: activeList.map(function (p) { return { id: p.id, label: p.name + (p.role ? " (" + p.role + ")" : "") }; })
    });

    var addHtml =
      '<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">' +
        U.input({ type: "text", ariaLabel: "归属名称", dataAttr: 'data-os-new="name"', placeholder: "名称", value: state.newName, tip: "新增归属成员名称" }) +
        U.input({ type: "text", ariaLabel: "归属角色", dataAttr: 'data-os-new="role"', placeholder: "角色", value: state.newRole, tip: "可选角色备注" }) +
        U.button({ label: "新增归属", primary: true, attr: 'data-os-add="1"', tip: "添加独立归属成员（p_xxx）" }) +
      "</div>";

    var sucHtml = "";
    if (state.disableTargetId) {
      var others = activeList.filter(function (p) { return p.id !== state.disableTargetId; });
      if (others.length) {
        if (!state.successorId || !others.some(function (p) { return p.id === state.successorId; })) {
          state.successorId = others[0].id;
        }
        sucHtml =
          '<div class="dui-batch-bar" style="margin:8px 0">' +
            '<span>停用当前默认归属前，请选定继任默认归属：</span>' +
            U.select({
              dataAttr: 'data-os-succ="1"',
              value: state.successorId,
              options: others.map(function (p) { return { id: p.id, label: p.name }; })
            }) +
            U.button({ label: "确认停用并切换", primary: true, attr: 'data-os-disable-ok="1"', tip: "停用后历史流水完整保留" }) +
            U.button({ label: "取消", attr: 'data-os-disable-cancel="1"', tip: "取消停用" }) +
          "</div>";
      }
    }

    var tblRows = state.people.map(function (p) {
      var acts = [];
      acts.push(
        U.button({
          label: "改名",
          attr: 'data-os-rename="' + U.esc(p.id) + '"',
          tip: "修改显示名称"
        })
      );
      if (p.id !== "me") {
        acts.push(
          U.button({
            label: p.active ? "停用" : "恢复启用",
            attr: 'data-os-toggle="' + U.esc(p.id) + '" data-active="' + (p.active ? "1" : "0") + '"',
            tip: p.active ? "停用后不进新单下拉，历史账目完全保留" : "重新启用该归属"
          })
        );
      }
      if (p.can_delete) {
        acts.push(
          U.button({
            label: "删除",
            attr: 'data-os-del="' + U.esc(p.id) + '"',
            tip: "仅零足迹成员允许物理删除"
          })
        );
      }
      var statusBadge = p.is_default
        ? '<span class="dui-badge is-ok">默认</span>'
        : (p.active ? '<span class="dui-badge">启用</span>' : '<span class="dui-badge is-warn">已停用</span>');
      return "<tr>" +
        "<td><strong>" + U.esc(p.name) + "</strong></td>" +
        "<td>" + U.esc(p.role || "—") + "</td>" +
        "<td>" + statusBadge + "</td>" +
        '<td><div style="display:flex;gap:6px;flex-wrap:wrap">' + acts.join("") + "</div></td>" +
      "</tr>";
    }).join("");

    var cfg = state.config || {};
    var preOpts = activeList.map(function (p) { return { id: p.id, label: p.name }; });
    var flexHtml =
      '<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:8px">' +
        // 只有一个人时没有「分账前后」之分，不显示这两项。
        (state.people.length > 1 && (!root.featureOn || root.featureOn("owners"))
          ? '<label class="small">分账起始日 ' + U.input({ type: "date", dataAttr: 'data-os-cfg="coop_start_date"', value: cfg.coop_start_date || "", tip: "起始日前的成交按「起始日前默认」计算；留空表示不分段" }) + "</label>" +
            '<label class="small">起始日前默认 ' + U.select({ dataAttr: 'data-os-cfg="pre_start_trader"', value: cfg.pre_start_trader || "me", options: preOpts, tip: "分账起始日前成交的默认归属" }) + "</label>"
          : "") +
        '<label class="small">Activity ID ' + U.input({ type: "text", dataAttr: 'data-os-cfg="flex_query_id"', placeholder: "Query ID", value: state.flexQueryId, tip: "IBKR Activity Flex Query ID（4–12位数字）" }) + "</label>" +
        '<label class="small">Trade ID ' + U.input({ type: "text", dataAttr: 'data-os-cfg="trade_confirm_query_id"', placeholder: "确认 ID", value: state.tcQueryId, tip: "IBKR TradeConfirm Flex Query ID" }) + "</label>" +
        '<label class="small">赠股 ' + U.input({ type: "text", dataAttr: 'data-os-cfg="gifted_stocks"', placeholder: "代码 股数", value: state.giftText, tip: "券商赠送的股票，如 ABC 5.5；多只用逗号隔开。不计入交易盈亏，卖出记其他收入" }) + "</label>" +
        U.button({ label: "保存配置", primary: true, attr: 'data-os-save-cfg="1"', tip: "保存对账配置" }) +
      "</div>";

    if (root.featureOn && !root.featureOn("owners")) {
      body.innerHTML = flexHtml;
      bindOnce(body);
      return;
    }

    body.innerHTML =
      '<div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;margin-bottom:8px">' +
        '<div style="display:flex;align-items:center;gap:8px"><span class="small">默认归属：</span>' + defSelHtml + "</div>" +
        addHtml +
      "</div>" +
      sucHtml +
      '<div class="dui-tablewrap"><table class="dui-tbl"><thead><tr><th>名称</th><th>角色</th><th>状态</th><th>操作</th></tr></thead><tbody>' +
      tblRows +
      "</tbody></table></div>" +
      flexHtml;

    bindOnce(body);
  }

  function bindOnce(body) {
    if (state.bound) return;
    state.bound = true;
    body.addEventListener("input", function (ev) {
      var t = ev.target;
      if (!t || !t.getAttribute) return;
      if (t.getAttribute("data-os-new") === "name") state.newName = t.value;
      else if (t.getAttribute("data-os-new") === "role") state.newRole = t.value;
      else if (t.getAttribute("data-os-cfg") === "coop_start_date" && state.config) state.config.coop_start_date = t.value;
      else if (t.getAttribute("data-os-cfg") === "gifted_stocks") state.giftText = t.value;
      else if (t.getAttribute("data-os-cfg") === "flex_query_id") state.flexQueryId = t.value;
      else if (t.getAttribute("data-os-cfg") === "trade_confirm_query_id") state.tcQueryId = t.value;
    });
    body.addEventListener("change", function (ev) {
      var t = ev.target;
      if (!t || !t.getAttribute) return;
      if (t.hasAttribute("data-os-default")) {
        apiJson("/api/bookkeeping/default-owner", { method: "PUT", json: { person_id: t.value } }).then(function (r) {
          if (r && r.ok) {
            state.defaultOwner = r.default_owner || t.value;
            state.people = r.people || state.people;
            toast("默认归属已切换");
            paint();
            notifyConsumers();
          } else {
            toast((r && r.error) || "切换失败", "error");
            paint();
          }
        });
        return;
      }
      if (t.hasAttribute("data-os-succ")) {
        state.successorId = t.value;
        return;
      }
      if (t.getAttribute("data-os-cfg") === "pre_start_trader" && state.config) {
        state.config.pre_start_trader = t.value;
      }
    });
    body.addEventListener("click", function (ev) {
      var t = ev.target;
      if (!t || !t.closest) return;
      if (t.closest("[data-os-retry]")) { load(); return; }
      if (t.closest("[data-os-add]")) {
        apiJson("/api/bookkeeping/people", {
          method: "POST",
          json: { name: (state.newName || "").trim(), role: (state.newRole || "").trim() }
        }).then(function (r) {
          if (r && r.ok) {
            state.newName = "";
            state.newRole = "";
            state.people = r.people || state.people;
            toast("已新增归属");
            paint();
            notifyConsumers();
          } else {
            toast((r && r.error) || "新增失败", "error");
          }
        });
        return;
      }
      var rn = t.closest("[data-os-rename]");
      if (rn) {
        var rid = rn.getAttribute("data-os-rename");
        var cur = state.people.find(function (p) { return p.id === rid; });
        var nextNm = "";
        window.DeskUI.confirm({
          title: "改名",
          okLabel: "保存",
          bodyHtml: ui().input({ type: "text", dataAttr: 'data-os-rename-to="1"', value: cur ? cur.name : "", tip: "名称" }),
          check: function () { nextNm = document.querySelector("[data-os-rename-to]").value.trim(); return nextNm ? "" : "名称不能为空"; },
          onOk: function () {
            apiJson("/api/bookkeeping/people/" + encodeURIComponent(rid), { method: "PUT", json: { name: nextNm } }).then(function (r) {
              if (r && r.ok) {
                state.people = r.people || state.people;
                toast("名称已更新");
                paint();
                notifyConsumers();
              } else {
                toast((r && r.error) || "修改失败", "error");
              }
            });
          }
        });
        document.querySelector("[data-os-rename-to]").select();
        return;
      }
      var tg = t.closest("[data-os-toggle]");
      if (tg) {
        var pid = tg.getAttribute("data-os-toggle");
        var isActive = tg.getAttribute("data-active") === "1";
        if (isActive && pid === state.defaultOwner) {
          state.disableTargetId = pid;
          state.successorId = "";
          paint();
          return;
        }
        apiJson("/api/bookkeeping/people/" + encodeURIComponent(pid), {
          method: "PUT",
          json: { active: !isActive }
        }).then(function (r) {
          if (r && r.ok) {
            state.people = r.people || state.people;
            state.defaultOwner = r.default_owner || state.defaultOwner;
            toast(isActive ? "已停用（历史流水已保留）" : "已恢复启用");
            paint();
            notifyConsumers();
          } else {
            toast((r && r.error) || "操作失败", "error");
          }
        });
        return;
      }
      if (t.closest("[data-os-disable-ok]")) {
        apiJson("/api/bookkeeping/people/" + encodeURIComponent(state.disableTargetId), {
          method: "PUT",
          json: { active: false, successor_id: state.successorId }
        }).then(function (r) {
          if (r && r.ok) {
            state.disableTargetId = "";
            state.successorId = "";
            state.people = r.people || state.people;
            state.defaultOwner = r.default_owner || state.defaultOwner;
            toast("已停用并切换默认归属");
            paint();
            notifyConsumers();
          } else {
            toast((r && r.error) || "停用失败", "error");
          }
        });
        return;
      }
      if (t.closest("[data-os-disable-cancel]")) {
        state.disableTargetId = "";
        state.successorId = "";
        paint();
        return;
      }
      var dl = t.closest("[data-os-del]");
      if (dl) {
        var did = dl.getAttribute("data-os-del");
        apiJson("/api/bookkeeping/people/" + encodeURIComponent(did), { method: "DELETE" }).then(function (r) {
          if (r && r.ok) {
            state.people = r.people || state.people;
            toast("已删除空足迹归属");
            paint();
            notifyConsumers();
          } else {
            toast((r && r.error) || "无法删除", "error");
          }
        });
        return;
      }
      if (t.closest("[data-os-save-cfg]")) {
        var cfg = state.config || {};
        var gifts = parseGifts(state.giftText);
        if (!gifts) { toast("赠股请按「代码 股数」填写，多只用逗号隔开", "error"); return; }
        apiJson("/api/reports/traders/config", {
          method: "PUT",
          json: Object.assign(
            {
              gifted_stocks: gifts,
              pre_start_trader: cfg.pre_start_trader || "me",
              flex_query_id: (state.flexQueryId || "").trim(),
              trade_confirm_query_id: (state.tcQueryId || "").trim()
            },
            cfg.coop_start_date ? { coop_start_date: cfg.coop_start_date } : {}
          )
        }).then(function (r) {
          if (r && r.ok) {
            state.config = r.config || state.config;
            state.giftText = giftText(state.config);
            toast("对账配置已保存");
            paint();
            notifyConsumers();
          } else {
            toast((r && r.error) || "保存失败", "error");
          }
        });
      }
    });
  }

  root.OwnerSettings = {
    onPage: function (id) { if (id === "status") load(); },
    load: load,
    _state: state
  };
  /* 直接打开或刷新设置页：切页的通知在这个脚本之前就发过了，自己读一次。脚本排在页面最后，这时容器已经在 */
  if (typeof document !== "undefined" && document.getElementById && document.getElementById("owner-settings-body")) {
    var cur = (root.location && root.location.hash || "").replace(/^#/, "").split(/[?&/]/)[0];
    if (cur === "status" || cur === "settings") load();
  }
})(typeof window !== "undefined" ? window : globalThis);
