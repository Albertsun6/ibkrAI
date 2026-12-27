/* 统一超级表格引擎：列配置弹窗与 CSV 导出模块（window.DeskTableModal，从 desk-table.js 拆出）。 */
(function () {
  "use strict";

  var activeModal = null;

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) {
      return window.DeskCore.esc(value);
    }
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function modalSwitchesFor(pageId, schema, currentTruncV) {
    if (Array.isArray(schema && schema.switches)) return schema.switches;
    if (pageId === "positions") {
      return [
        { key: "trunc_int", attr: "data-dt-trunc", label: "总额取整", checked: function (st) { return !!st.trunc_int; }, patch: function (on) { return { trunc_int: on, trunc_v: currentTruncV }; } },
        { key: "group_by", attr: "data-dt-group", label: "合并同一标的", checked: function (st) { return st.group_by === "underlying"; }, patch: function (on) { return { group_by: on ? "underlying" : "flat" }; } },
        { key: "hide_locked", attr: "data-dt-locked", label: "隐藏未解禁", checked: function (st) { return st.hide_locked !== false; }, patch: function (on) { return { hide_locked: on }; } },
      ];
    }
    return [];
  }

  function positionModal(modal, anchor) {
    if (!modal || typeof window === "undefined") return;
    var vw = window.innerWidth || 1280;
    var vh = window.innerHeight || 800;
    var aiMask = typeof document !== "undefined" ? document.getElementById("ai-mask") : null;
    var aiFloating = !!(aiMask && aiMask.getAttribute && aiMask.getAttribute("data-ai-layout") === "floating");
    var aiRect = !aiFloating && aiMask && !aiMask.hidden && aiMask.getBoundingClientRect ? aiMask.getBoundingClientRect() : null;
    var safeRight = aiRect && aiRect.width > 0 && aiRect.left > 240 ? Math.min(vw, aiRect.left) : vw;
    var mw = modal.offsetWidth || Math.min(396, Math.max(260, safeRight - 24));
    var mh = modal.offsetHeight || Math.min(580, Math.round(vh * 0.78));
    var rect = anchor && anchor.getBoundingClientRect ? anchor.getBoundingClientRect() : null;
    var left = rect ? rect.right - mw : Math.round((safeRight - mw) / 2);
    if (rect && left + mw > safeRight - 12) left = safeRight - mw - 12;
    left = Math.max(12, Math.min(Math.max(12, safeRight - mw - 12), left));
    var top = rect ? rect.bottom + 6 : 48;
    if (top + mh > vh - 12) top = Math.max(34, vh - mh - 12);
    if (top < 34) top = 34;
    modal.style.left = left + "px";
    modal.style.top = top + "px";
    modal.style.right = "auto";
  }

  function closeConfigModal() {
    var el = typeof document !== "undefined" ? document.getElementById("desk-col-modal") : null;
    if (el) el.classList.remove("on");
    if (typeof window !== "undefined" && activeModal && activeModal.onResize && window.removeEventListener) {
      window.removeEventListener("resize", activeModal.onResize);
    }
    activeModal = null;
    if (typeof window !== "undefined" && window.DeskCore) window.DeskCore.popEsc("desk-col-modal");
  }

  function openConfigModal(opts, env) {
    if (typeof document === "undefined" || !opts || !opts.pageId || !opts.schema) return;
    var pageId = opts.pageId;
    var schema = opts.schema;
    var anchor = opts.anchor || null;
    var onChange = typeof opts.onChange === "function" ? opts.onChange : function () {};
    var onExportCsv = typeof opts.onExportCsv === "function" ? opts.onExportCsv : null;
    var getState = env.getState;
    var setState = env.setState;
    var resetState = env.resetState;
    var applyPreset = env.applyPreset;
    var orderedColumns = env.orderedColumns;
    var groupBucketHtml = env.groupBucketHtml;
    var listenPointerDrag = env.listenPointerDrag;
    var currentTruncV = env.CURRENT_TRUNC_V;

    var modal = document.getElementById("desk-col-modal");
    if (modal && modal.classList.contains("on") && activeModal && activeModal.pageId === pageId) {
      closeConfigModal();
      return;
    }
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "desk-col-modal";
      modal.className = "dt-modal";
      document.body.appendChild(modal);
      document.addEventListener("mousedown", function (ev) {
        if (!modal.classList.contains("on")) return;
        if (ev.target && ev.target.closest && (ev.target.closest("#desk-col-modal") || ev.target.closest("[data-dt-cols-btn]"))) return;
        closeConfigModal();
      });
      if (typeof window !== "undefined" && window.addEventListener) {
        window.addEventListener("hashchange", closeConfigModal);
      }
      if (!(typeof window !== "undefined" && window.DeskCore)) {
        document.addEventListener("keydown", function (ev) {
          if (ev.key === "Escape" && modal.classList.contains("on")) {
            ev.preventDefault();
            closeConfigModal();
          }
        });
      }
    }

    if (activeModal && activeModal.onResize && typeof window !== "undefined" && window.removeEventListener) {
      window.removeEventListener("resize", activeModal.onResize);
    }
    var stateObj = {
      pageId: pageId,
      schema: schema,
      anchor: anchor,
      query: "",
      onChange: onChange,
      onExportCsv: onExportCsv,
      onResize: function () { positionModal(modal, anchor); },
    };
    activeModal = stateObj;

    function buildShell() {
      var presets = schema.presets || [];
      var switches = modalSwitchesFor(pageId, schema, currentTruncV);
      var html = '<div class="dt-mh">'
        + '<span class="dt-mt">列设置</span>'
        + '<span class="dt-cnt" data-dt-count></span>'
        + '<button type="button" class="dt-mx" data-dt-close aria-label="关闭">×</button>'
        + "</div>";
      if (presets.length) {
        html += '<div class="dt-presets" data-dt-presets>' + presets.map(function (p) {
          return '<button type="button" class="dt-pre" data-dt-preset="' + esc(p.id) + '">' + esc(p.label) + "</button>";
        }).join("") + '<span class="dt-custom-tag" data-dt-custom hidden>自定义</span></div>';
      }
      if (switches.length) {
        html += '<div class="dt-switches" data-dt-switches>' + switches.map(function (sw) {
          return '<label class="dt-sw"><input type="checkbox" ' + sw.attr + '><span>' + esc(sw.label) + "</span></label>";
        }).join("") + "</div>";
      }
      html += '<div class="dt-search-wrap">'
        + '<input type="search" class="dt-search" data-dt-search placeholder="搜索列名或分组（支持中英文）" autocomplete="off" spellcheck="false">'
        + "</div>";
      html += '<div class="dt-body" data-dt-body></div>';
      html += '<div class="dt-foot">'
        + (onExportCsv ? '<button type="button" class="dt-btn" data-dt-csv>导出 CSV</button>' : "")
        + '<button type="button" class="dt-btn" data-dt-reset>恢复默认</button>'
        + '<button type="button" class="dt-btn dt-pri" data-dt-close>完成</button>'
        + "</div>";
      modal.innerHTML = html;
    }

    function rowMarkup(c, opt) {
      var locked = !!(c.pin || c.stk);
      var checked = opt.checked;
      var grip = !locked && opt.draggable ? '<span class="dt-grip" data-dt-grip="' + esc(c.k) + '" title="拖拽调整列顺序">⋮⋮</span>' : "";
      var groupTag = opt.showGroup && c.group ? '<span class="dt-gtag">' + esc(c.group) + "</span>" : "";
      var ctrl = locked
        ? '<span class="dt-pin">固定</span>'
        : (opt.movable
            ? '<span class="dt-mv"><button type="button" data-dt-up="' + esc(c.k) + '"' + (opt.upDis ? " disabled" : "") + ' title="上移">↑</button><button type="button" data-dt-dn="' + esc(c.k) + '"' + (opt.dnDis ? " disabled" : "") + ' title="下移">↓</button></span>'
            : "");
      return '<div class="dt-row' + (locked ? " is-lock" : "") + '" data-dt-row="' + esc(c.k) + '">'
        + grip
        + '<label class="dt-chk"><input type="checkbox" data-dt-col="' + esc(c.k) + '"' + (checked ? " checked" : "") + (locked ? " disabled" : "") + "><span>" + esc(c.t) + "</span>" + groupTag + "</label>"
        + ctrl
        + "</div>";
    }

    function renderModalBody() {
      var st = getState(pageId, schema);
      var allOrdered = orderedColumns(schema.columns || [], st);
      var hiddenMap = {};
      st.hidden.forEach(function (k) { hiddenMap[k] = 1; });
      var visList = allOrdered.filter(function (c) { return c.pin || c.stk || !hiddenMap[c.k]; });
      var hidList = allOrdered.filter(function (c) { return !c.pin && !c.stk && hiddenMap[c.k]; });

      var cntEl = modal.querySelector ? modal.querySelector("[data-dt-count]") : null;
      if (cntEl) cntEl.textContent = "已显示 " + visList.length + " / " + allOrdered.length + " 列";

      if (modal.querySelectorAll) {
        modal.querySelectorAll("[data-dt-preset]").forEach(function (btn) {
          btn.classList.toggle("on", btn.getAttribute("data-dt-preset") === st.preset);
        });
      }
      var customEl = modal.querySelector ? modal.querySelector("[data-dt-custom]") : null;
      if (customEl) customEl.hidden = st.preset !== "custom";

      var switches = modalSwitchesFor(pageId, schema, currentTruncV);
      if (modal.querySelector) {
        switches.forEach(function (sw) {
          var box = modal.querySelector("[" + sw.attr + "]");
          if (box) box.checked = !!sw.checked(st);
        });
      }

      var q = String(stateObj.query || "").trim().toLowerCase();
      var html = "";
      if (q) {
        var filtered = allOrdered.filter(function (c) {
          return String(c.t || "").toLowerCase().indexOf(q) >= 0 || String(c.k || "").toLowerCase().indexOf(q) >= 0 || String(c.group || "").toLowerCase().indexOf(q) >= 0;
        });
        html = !filtered.length ? ('<div class="dt-empty">未找到匹配「' + esc(stateObj.query) + "」的列</div>") : groupBucketHtml(filtered, function (g) {
          return '<div class="dt-gt">' + esc(g) + "</div>";
        }, function (c) {
          var locked = !!(c.pin || c.stk);
          return rowMarkup(c, { checked: locked || !hiddenMap[c.k], movable: false, draggable: false, showGroup: false });
        });
      } else {
        var movableVis = visList.filter(function (c) { return !(c.pin || c.stk); });
        html += '<div class="dt-sec"><div class="dt-sec-h"><span>已显示列（' + visList.length + '）</span><span class="dt-sec-sub">可跨组拖拽或 ↑↓ 调序</span></div>'
          + visList.map(function (c) {
            var locked = !!(c.pin || c.stk), mIdx = locked ? -1 : movableVis.indexOf(c);
            return rowMarkup(c, { checked: true, movable: !locked, draggable: !locked, showGroup: true, upDis: mIdx <= 0, dnDis: mIdx < 0 || mIdx >= movableVis.length - 1 });
          }).join("") + "</div>";
        if (hidList.length) {
          html += '<div class="dt-sec"><div class="dt-sec-h"><span>可添加列（' + hidList.length + '）</span><span class="dt-sec-sub">勾选加入表格</span></div>'
            + groupBucketHtml(hidList, function (g) {
              return '<div class="dt-gt"><span>' + esc(g) + '</span><button type="button" class="dt-grp-btn" data-dt-grp-show="' + esc(g) + '">全显</button></div>';
            }, function (c) {
              return rowMarkup(c, { checked: false, movable: false, draggable: false, showGroup: false });
            }) + "</div>";
        }
      }

      var bodyEl = modal.querySelector ? modal.querySelector("[data-dt-body]") : null;
      if (bodyEl) bodyEl.innerHTML = html;
      else modal.innerHTML = html;
    }

    buildShell();
    renderModalBody();
    modal.classList.add("on");
    if (typeof window !== "undefined" && window.DeskCore) window.DeskCore.pushEsc("desk-col-modal", closeConfigModal);
    positionModal(modal, anchor);
    if (typeof window !== "undefined" && window.addEventListener) {
      window.addEventListener("resize", stateObj.onResize);
    }

    function applyColMove(fromKey, toKey) {
      if (!fromKey || !toKey || fromKey === toKey) return;
      var st = getState(pageId, schema);
      var ordered = orderedColumns(schema.columns || [], st);
      var ord = ordered.map(function (c) { return c.k; });
      var fromCol = ordered.filter(function (c) { return c.k === fromKey; })[0];
      var toCol = ordered.filter(function (c) { return c.k === toKey; })[0];
      if (!fromCol || !toCol || fromCol.pin || fromCol.stk || toCol.pin || toCol.stk) return;
      var fromIdx = ord.indexOf(fromKey);
      var toIdx = ord.indexOf(toKey);
      if (fromIdx < 0 || toIdx < 0 || fromIdx === toIdx) return;
      ord.splice(toIdx, 0, ord.splice(fromIdx, 1)[0]);
      var updated = setState(pageId, { order: ord, preset: "custom" }, schema);
      renderModalBody();
      onChange(updated);
    }

    modal.onpointerdown = function (ev) {
      if (!ev || ev.button !== 0 || !ev.target || !ev.target.closest) return;
      var grip = ev.target.closest("[data-dt-grip]");
      if (!grip) return;
      ev.preventDefault();
      var fromKey = grip.getAttribute("data-dt-grip");
      var srcRow = grip.closest("[data-dt-row]");
      if (srcRow && srcRow.classList) srcRow.classList.add("is-dragging");
      var overRow = null;
      function clearOver() {
        if (overRow && overRow.classList) overRow.classList.remove("is-over");
        overRow = null;
      }
      listenPointerDrag(function (moveEv) {
        var hit = document.elementFromPoint ? document.elementFromPoint(moveEv.clientX, moveEv.clientY) : null;
        var cand = hit && hit.closest ? hit.closest("#desk-col-modal [data-dt-row]") : null;
        if (!cand || cand === srcRow || cand.classList.contains("is-lock")) { clearOver(); return; }
        if (cand !== overRow) { clearOver(); overRow = cand; if (overRow.classList) overRow.classList.add("is-over"); }
      }, function () {
        if (srcRow && srcRow.classList) srcRow.classList.remove("is-dragging");
        var toKey = overRow ? overRow.getAttribute("data-dt-row") : "";
        clearOver();
        if (toKey && toKey !== fromKey) applyColMove(fromKey, toKey);
      });
    };

    modal.oninput = function (ev) {
      var target = ev && ev.target;
      if (!target || !target.hasAttribute || !target.hasAttribute("data-dt-search")) return;
      stateObj.query = target.value || "";
      renderModalBody();
    };

    modal.onclick = function (ev) {
      var target = ev.target;
      if (!target || !target.closest) return;
      if (target.closest("[data-dt-close]")) { closeConfigModal(); return; }
      var pre = target.closest("[data-dt-preset]");
      if (pre) {
        var next = applyPreset(pageId, pre.getAttribute("data-dt-preset"), schema);
        renderModalBody();
        onChange(next);
        return;
      }
      if (target.closest("[data-dt-reset]")) {
        var rst = resetState(pageId, schema);
        renderModalBody();
        onChange(rst);
        return;
      }
      if (target.closest("[data-dt-csv]") && onExportCsv) {
        onExportCsv();
        closeConfigModal();
        return;
      }
      var grpShowBtn = target.closest("[data-dt-grp-show]");
      if (grpShowBtn) {
        var grpName = grpShowBtn.getAttribute("data-dt-grp-show");
        var curSt = getState(pageId, schema);
        var toShow = {};
        (schema.columns || []).forEach(function (c) {
          if ((c.group || "常规") === grpName) toShow[c.k] = 1;
        });
        var nextHid = curSt.hidden.filter(function (k) { return !toShow[k]; });
        var stGrp = setState(pageId, { hidden: nextHid, preset: "custom" }, schema);
        renderModalBody();
        onChange(stGrp);
        return;
      }
      var upBtn = target.closest("[data-dt-up]");
      var dnBtn = target.closest("[data-dt-dn]");
      if (upBtn || dnBtn) {
        var btnEl = upBtn || dnBtn;
        if (btnEl.disabled) return;
        var key = btnEl.getAttribute(upBtn ? "data-dt-up" : "data-dt-dn");
        var st = getState(pageId, schema);
        var ordered = orderedColumns(schema.columns || [], st);
        var hidSet = {};
        st.hidden.forEach(function (k) { hidSet[k] = 1; });
        var visKeys = ordered.filter(function (c) { return !(c.pin || c.stk) && !hidSet[c.k]; }).map(function (c) { return c.k; });
        var vIdx = visKeys.indexOf(key);
        var vSwap = upBtn ? vIdx - 1 : vIdx + 1;
        if (vIdx < 0 || vSwap < 0 || vSwap >= visKeys.length) return;
        applyColMove(key, visKeys[vSwap]);
      }
    };

    modal.onchange = function (ev) {
      var target = ev.target;
      if (!target) return;
      var switches = modalSwitchesFor(pageId, schema, currentTruncV);
      for (var i = 0; i < switches.length; i += 1) {
        if (target.hasAttribute(switches[i].attr)) {
          var swNext = setState(pageId, switches[i].patch(!!target.checked), schema);
          onChange(swNext);
          return;
        }
      }
      var colKey = target.getAttribute("data-dt-col");
      if (colKey) {
        var st = getState(pageId, schema);
        var hid = st.hidden.slice();
        if (target.checked) hid = hid.filter(function (k) { return k !== colKey; });
        else if (hid.indexOf(colKey) < 0) hid.push(colKey);
        var stNext = setState(pageId, { hidden: hid, preset: "custom" }, schema);
        renderModalBody();
        onChange(stNext);
      }
    };
  }

  function csvCell(val) {
    var s = String(val == null ? "" : val);
    if (typeof val === "string") {
      var trimmed = s.replace(/^[ \t\r\n]+/, "");
      if (
        /^[=@\t\r]/.test(s) ||
        /^[=@]/.test(trimmed) ||
        (/^[+-]/.test(s) && !/^[+-]?\d+(,\d{3})*(\.\d+)?%?$/.test(s)) ||
        (/^[+-]/.test(trimmed) && !/^[+-]?\d+(,\d{3})*(\.\d+)?%?$/.test(trimmed))
      ) {
        s = "'" + s;
      }
    }
    if (/[",\r\n]/.test(s)) return '"' + s.replace(/"/g, '""') + '"';
    return s;
  }

  function exportCsv(filename, cols, rows, totalRow) {
    var list = (rows || []).slice();
    if (totalRow) list.push(totalRow);
    var lines = [cols.map(function (c) { return csvCell(c.t); }).join(",")];
    list.forEach(function (row) {
      lines.push(cols.map(function (c) {
        if (typeof c.csv === "function") return csvCell(c.csv(row));
        if (typeof c.sort === "function") return csvCell(c.sort(row));
        return csvCell(row[c.k]);
      }).join(","));
    });
    var csvText = "\uFEFF" + lines.join("\r\n");
    if (typeof document === "undefined" || typeof Blob === "undefined" || !window.URL || !URL.createObjectURL) {
      return csvText;
    }
    var blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = filename || "hetian-table.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    return csvText;
  }

  window.DeskTableModal = {
    openConfigModal: openConfigModal,
    closeConfigModal: closeConfigModal,
    exportCsv: exportCsv,
    csvCell: csvCell,
  };
})();
