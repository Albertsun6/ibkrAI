/* 合天全站一期 5 大高频业务域（16 项幂等纯视图动作）声明式处理器注册（ADR-0025）。
 * 严守安全红线：零交易句柄引用，零模拟点击，仅调用业务模块显式公开 API。
 */
(function (root) {
  "use strict";

  var STOCK_TAB_MAP = {
    chart: "图表",
    options: "期权链",
    today: "今日",
    financials: "财务",
    valuation: "估值",
    profile: "档案",
    summary: "简况",
  };

  function reg(id, fn) {
    if (root.DeskAIUIRegistry && typeof root.DeskAIUIRegistry.register === "function") {
      root.DeskAIUIRegistry.register(id, fn);
      return;
    }
    root.__DESK_AI_UI_QUEUE = root.__DESK_AI_UI_QUEUE || [];
    root.__DESK_AI_UI_QUEUE.push({ id: id, fn: fn });
  }

  function currentPageId() {
    var raw = String((root.location && root.location.hash) || "").replace(/^#/, "");
    return raw.split(/[?&/]/)[0].toLowerCase() || "positions";
  }

  function resolveListTableId(pageHint) {
    var p = String(pageHint || currentPageId()).toLowerCase();
    if (p === "positions") return "positions";
    if (p === "follow") return "follow";
    if (p === "screener") return "screener";
    return "picks";
  }

  // ---------------- 域 1：global（4 项） ----------------
  reg("global.set_theme", function (p) {
    var pal = String((p && p.palette) || "dark");
    if (root.SiteTheme && typeof root.SiteTheme.applyPalette === "function") {
      root.SiteTheme.applyPalette(pal);
      return { ok: true, palette: pal };
    }
    return { ok: false, error: "主题控制器未就绪" };
  });

  reg("global.set_layout", function (p) {
    var target = String((p && p.target) || "");
    var mode = String((p && p.mode) || "toggle");
    if (target === "sidebar") {
      if (root.DeskPanel && typeof root.DeskPanel.setSidebarMode === "function") {
        root.DeskPanel.setSidebarMode(mode);
        return { ok: true, target: target, mode: mode };
      }
      if (typeof document !== "undefined" && document.body && document.body.classList) {
        if (mode === "close") document.body.classList.add("side-collapsed");
        else if (mode === "open") document.body.classList.remove("side-collapsed");
        else document.body.classList.toggle("side-collapsed");
      }
      return { ok: true, target: target, mode: mode };
    }
    if (target === "inspector") {
      // 严守纯视图边界：展开检视坞始终锁定只读行情态，绝不切入交易票据态
      if (root.DeskInspector && typeof root.DeskInspector.setSideHidden === "function") {
        var hide = mode === "close" ? true : (mode === "open" ? false : !root.DeskInspector.isSideHidden());
        root.DeskInspector.setSideHidden(hide);
        if (!hide && root.DeskInspector.setPreferredMode) root.DeskInspector.setPreferredMode("quote");
        if (root.DeskPanel && typeof root.DeskPanel.sync === "function") root.DeskPanel.sync();
        return { ok: true, target: target, hidden: hide };
      }
      return { ok: false, error: "右侧检视坞控制器未就绪" };
    }
    if (target === "search") {
      if (mode === "close" && root.DeskCmd && typeof root.DeskCmd.closeCmd === "function") {
        root.DeskCmd.closeCmd();
        return { ok: true, target: target, open: false };
      }
      if (root.DeskPanel && typeof root.DeskPanel.openCmd === "function") {
        root.DeskPanel.openCmd(p && p.query ? String(p.query) : "");
        return { ok: true, target: target, open: true };
      }
      return { ok: false, error: "全局搜索未就绪" };
    }
    if (target === "notices") {
      if (root.FillNotices && typeof root.FillNotices.setPanel === "function") {
        var openNotices = mode === "close" ? false : (mode === "open" ? true : !(root.FillNotices.isPanelOpen && root.FillNotices.isPanelOpen()));
        root.FillNotices.setPanel(openNotices);
        return { ok: true, target: target, open: openNotices };
      }
      return { ok: false, error: "提醒抽屉未就绪" };
    }
    if (target === "ai_panel") {
      if (root.DeskAI && typeof root.DeskAI.setPanelMode === "function") {
        root.DeskAI.setPanelMode(mode);
        return { ok: true, target: target, mode: mode };
      }
      return { ok: false, error: "AI 面板控制器未就绪" };
    }
    return { ok: false, error: "不支持的布局目标：" + target };
  });

  reg("global.refresh_view", function () {
    if (root.DeskPanel && typeof root.DeskPanel.refreshCurrentPage === "function") {
      root.DeskPanel.refreshCurrentPage();
    }
    if (root.PanelPages && typeof root.PanelPages.refreshTables === "function") {
      root.PanelPages.refreshTables();
    }
    if (root.DeskPanel && typeof root.DeskPanel.sync === "function") {
      root.DeskPanel.sync();
    }
    if (currentPageId() === "returns" && root.LedgerPage && root.LedgerPage.refresh) root.LedgerPage.refresh();
    if (currentPageId() === "bookkeeping" && root.BookkeepingPage && root.BookkeepingPage.refresh) root.BookkeepingPage.refresh();
    if (currentPageId() === "news" && root.NewsPage && root.NewsPage.onPage) root.NewsPage.onPage("news");
    return { ok: true };
  });

  reg("global.focus_section", function (p) {
    var boxId = String((p && p.box_id) || "");
    if (!boxId || typeof document === "undefined" || !document.getElementById) return { ok: false };
    var el = document.getElementById(boxId);
    if (el && typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
      return { ok: true, box_id: boxId };
    }
    return { ok: true, box_id: boxId, pending: true };
  });

  // ---------------- 域 2：list（5 项） ----------------
  reg("list.set_sort", function (p) {
    var tid = resolveListTableId(p && p.page);
    var col = String((p && p.column) || "");
    var dir = String((p && p.direction) || "desc");
    var dirVal = dir === "asc" ? 1 : (dir === "desc" ? -1 : 0);
    if (root.DeskPanel && typeof root.DeskPanel.setListSort === "function") {
      root.DeskPanel.setListSort(col, dirVal);
      return { ok: true, table: tid, column: col, direction: dir };
    }
    return { ok: false, error: "列表排序控制器未就绪" };
  });

  reg("list.set_columns", function (p) {
    var tid = resolveListTableId(p && p.page);
    if (p && p.open_modal && root.DeskPanel && typeof root.DeskPanel.openColsModal === "function") {
      root.DeskPanel.openColsModal();
      return { ok: true, open_modal: true };
    }
    if (p && p.preset && root.DeskTable) {
      if (p.preset === "default" && typeof root.DeskTable.resetState === "function") {
        root.DeskTable.resetState(tid);
      } else if (typeof root.DeskTable.applyPreset === "function") {
        root.DeskTable.applyPreset(tid, String(p.preset));
      }
      if (root.DeskPanel && root.DeskPanel.syncProfile) root.DeskPanel.syncProfile();
      return { ok: true, table: tid, preset: p.preset };
    }
    return { ok: false, error: "列配置操作未就绪" };
  });

  reg("list.set_view_mode", function (p) {
    var vm = String((p && p.view_mode) || "table");
    if (p && p.period && root.DeskChartConfig && typeof root.DeskChartConfig.setPeriod === "function") {
      root.DeskChartConfig.setPeriod(String(p.period));
    }
    if (root.DeskPanel && typeof root.DeskPanel.setListViewMode === "function") {
      root.DeskPanel.setListViewMode(vm);
      return { ok: true, view_mode: vm };
    }
    return { ok: false, error: "列表/网格视图切换器未就绪" };
  });

  reg("list.set_filter", function (p) {
    if (root.DeskPanel && typeof root.DeskPanel.setListFilter === "function") {
      root.DeskPanel.setListFilter(p || {});
      return { ok: true };
    }
    return { ok: false, error: "列表筛选器未就绪" };
  });

  reg("list.export_csv", function () {
    if (root.DeskPanel && typeof root.DeskPanel.exportCurrentCsv === "function") {
      root.DeskPanel.exportCurrentCsv();
      return { ok: true };
    }
    return { ok: false, error: "导出控制器未就绪" };
  });

  // ---------------- 域 3：stock_chart（2 项） ----------------
  reg("stock.switch_tab", function (p) {
    var zh = STOCK_TAB_MAP[String((p && p.tab) || "chart")] || "图表";
    if (root.DeskPanel && typeof root.DeskPanel.switchStockTabByName === "function") {
      root.DeskPanel.switchStockTabByName(zh);
      return { ok: true, tab: zh };
    }
    root._sTab = zh;
    if (root.DeskPanel && typeof root.DeskPanel.sync === "function") root.DeskPanel.sync();
    return { ok: true, tab: zh };
  });

  reg("chart.set_config", function (p) {
    var cfg = root.DeskChartConfig;
    if (!cfg) return { ok: false, error: "图表配置中心未就绪" };
    var patch = {};
    if (p.period && typeof cfg.setPeriod === "function") cfg.setPeriod(String(p.period));
    if (p.overlay) patch.overlay = String(p.overlay);
    if (p.sub) patch.sub = String(p.sub);
    if (p.style) patch.chartStyle = String(p.style);
    if (typeof p.log_scale === "boolean") patch.logScale = p.log_scale;
    if (typeof p.rth_only === "boolean") patch.rthOnly = p.rth_only;
    if (typeof p.show_bands === "boolean") patch.showBands = p.show_bands;
    if (typeof p.show_holdings === "boolean") patch.showHoldings = p.show_holdings;
    if (Object.keys(patch).length && typeof cfg.update === "function") {
      cfg.update(patch);
    }
    if (root.DeskPanel && typeof root.DeskPanel.sync === "function") root.DeskPanel.sync();
    return { ok: true, applied: patch };
  });

  // ---------------- 域 4：options（1 项） ----------------
  reg("options.set_filter", function (p) {
    if (root.DeskPanel && typeof root.DeskPanel.switchStockTabByName === "function") {
      root.DeskPanel.switchStockTabByName("期权链");
    } else {
      root._sTab = "期权链";
    }
    if (root.DeskOptions && typeof root.DeskOptions.setChainFilter === "function") {
      root.DeskOptions.setChainFilter(p || {});
      return { ok: true };
    }
    return { ok: false, error: "期权链控制器未就绪" };
  });

  // ---------------- 域 5：ledger_news（4 项） ----------------
  reg("returns.set_view", function (p) {
    if (root.LedgerPage && typeof root.LedgerPage.setViewFilter === "function") {
      root.LedgerPage.setViewFilter(p || {});
      return { ok: true };
    }
    if (root.LedgerPage && typeof root.LedgerPage.openWithFilter === "function") {
      root.LedgerPage.openWithFilter(p || {});
      return { ok: true };
    }
    return { ok: false, error: "报告页面控制器未就绪" };
  });

  reg("bookkeeping.set_view", function (p) {
    if (root.BookkeepingPage && typeof root.BookkeepingPage.setViewFilter === "function") {
      root.BookkeepingPage.setViewFilter(p || {});
      return { ok: true };
    }
    return { ok: false, error: "记账页面控制器未就绪" };
  });

  reg("news.set_filter", function (p) {
    if (root.NewsPage && typeof root.NewsPage.setFilter === "function") {
      root.NewsPage.setFilter(p || {});
      return { ok: true };
    }
    return { ok: false, error: "新闻页面控制器未就绪" };
  });

  reg("news.control_broadcast", function (p) {
    var alerts = root.DeskNewsAlerts;
    if (typeof p.popup_enabled === "boolean" && alerts && typeof alerts.setPopupEnabled === "function") {
      alerts.setPopupEnabled(p.popup_enabled);
    }
    if (typeof p.voice_enabled === "boolean" && alerts && typeof alerts.setVoiceEnabled === "function") {
      alerts.setVoiceEnabled(p.voice_enabled);
    }
    if (p.read_index && root.NewsPage && typeof root.NewsPage.readArticleByIndex === "function") {
      root.NewsPage.readArticleByIndex(p.read_index, { speak: !!p.speak });
    }
    return { ok: true };
  });
})(typeof window !== "undefined" ? window : globalThis);
