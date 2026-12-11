/* 合天 AI 副驾悬浮对话框自由拖拽、八向缩放与视口钳位控制器（双态可拖可缩、位置尺寸持久化、双击复位）。 */
(function (root) {
  "use strict";

  var POS_KEY = "desk.aiPos";
  var SIZE_KEY = "desk.aiSize";
  var MARGIN = 8;
  var CSS_MAX_MARGIN = 24;
  var DRAG_THRESHOLD = 3;
  var MIN_W = 340;
  var MIN_SHEET_H = 180;
  var DEFAULT_DOCK_H = 68;
  var savedPos = null;
  var savedSize = null;
  var dragging = false;
  var resizing = false;
  var activeOp = null;
  var resizeBound = false;
  var resizeObserver = null;
  var storageWarned = false;

  function $(id) {
    return typeof document !== "undefined" ? document.getElementById(id) : null;
  }

  function isFloating(mask) {
    return !!(mask && mask.getAttribute && mask.getAttribute("data-ai-layout") === "floating");
  }

  function viewport() {
    var docEl = typeof document !== "undefined" ? document.documentElement : null;
    var w = Number(root.innerWidth) || (docEl && Number(docEl.clientWidth)) || 0;
    var h = Number(root.innerHeight) || (docEl && Number(docEl.clientHeight)) || 0;
    return { w: w, h: h };
  }

  function clamp(val, minV, maxV) {
    var hi = Math.max(minV, maxV);
    return Math.min(Math.max(minV, val), hi);
  }

  function cssCapWidth(vw) {
    if (!(vw > 0)) return 99999;
    return Math.max(120, vw - CSS_MAX_MARGIN);
  }

  function effMinWidth(vw) {
    return Math.min(MIN_W, cssCapWidth(vw));
  }

  function effResizeMinWidth(vw) {
    if (!(vw > 0)) return MIN_W;
    return Math.min(MIN_W, Math.max(120, Math.round(cssCapWidth(vw) * 0.65)));
  }

  function effMaxWidth(vw) {
    if (!(vw > 0)) return 99999;
    return Math.min(cssCapWidth(vw), Math.max(effMinWidth(vw), vw - 2 * MARGIN));
  }

  function effMinHeight(vh, dockH) {
    if (!(vh > 0)) return MIN_SHEET_H;
    return Math.min(MIN_SHEET_H, Math.max(80, vh - dockH - 2 * MARGIN));
  }

  function notifyWarn(msg, force) {
    if (!force && storageWarned) return;
    storageWarned = true;
    if (root.DeskCore && typeof root.DeskCore.toast === "function") {
      try { root.DeskCore.toast(msg, "warn"); } catch (_e) {}
    }
  }

  function isDragHandle(target) {
    if (!target || typeof target.closest !== "function") return false;
    if (target.closest("#ai-drag-grip")) return true;
    if (target.closest(".ai-h")) {
      return !target.closest("button, a, input, textarea, select, [role='menuitem'], .ai-hist-menu");
    }
    if (target.closest(".ai-live-bar")) {
      return !target.closest("button, a, input, textarea, select");
    }
    return false;
  }

  function findResizeHandle(target) {
    if (!target || typeof target.closest !== "function") return null;
    return target.closest("[data-ai-rz]");
  }

  function normalizeResizeDir(rawDir, sheetHidden) {
    var d = String(rawDir || "").toLowerCase();
    var hasW = d.indexOf("w") >= 0;
    var hasE = d.indexOf("e") >= 0;
    var hasN = !sheetHidden && d.indexOf("n") >= 0;
    var hasS = !sheetHidden && d.indexOf("s") >= 0;
    if (!hasW && !hasE && !hasN && !hasS) return null;
    return { w: hasW, e: hasE, n: hasN, s: hasS };
  }

  function clampPos(left, bottom, rectW, rectH, vw, vh) {
    var maxLeft = Math.max(MARGIN, vw - rectW - MARGIN);
    var maxBottom = Math.max(MARGIN, vh - rectH - MARGIN);
    return {
      left: Math.min(Math.max(MARGIN, Math.round(left)), Math.round(maxLeft)),
      bottom: Math.min(Math.max(MARGIN, Math.round(bottom)), Math.round(maxBottom)),
    };
  }

  function applyInlinePos(mask, pos) {
    if (!mask || !mask.style || !pos) return;
    mask.style.left = pos.left + "px";
    mask.style.bottom = pos.bottom + "px";
    mask.style.right = "auto";
    mask.style.top = "auto";
    if (mask.classList) mask.classList.add("is-moved");
  }

  function applyInlineSize(mask, sheet, size) {
    if (!mask || !mask.style || !size) return;
    var hasW = typeof size.width === "number" && isFinite(size.width) && size.width > 0;
    var hasH = typeof size.height === "number" && isFinite(size.height) && size.height > 0;
    if (hasW) mask.style.width = Math.round(size.width) + "px";
    if (hasH && sheet && !sheet.hidden && sheet.style) {
      sheet.style.height = Math.round(size.height) + "px";
      sheet.style.maxHeight = "none";
    }
    if ((hasW || hasH) && mask.classList) mask.classList.add("is-resized");
  }

  function readStorage(key) {
    try {
      return root.localStorage ? root.localStorage.getItem(key) : null;
    } catch (_e) {
      return null;
    }
  }

  function writeStorage(key, val) {
    try {
      if (!root.localStorage) return false;
      root.localStorage.setItem(key, JSON.stringify(val));
      return true;
    } catch (_e) {
      notifyWarn("浏览器本地存储空间不足，AI 副驾位置与大小仅在当前页生效", false);
      return false;
    }
  }

  function removeStorage(key) {
    try {
      if (!root.localStorage) return false;
      root.localStorage.removeItem(key);
      return true;
    } catch (_e) {
      notifyWarn("清除浏览器本地布局记忆失败，刷新后可能恢复旧位置", true);
      return false;
    }
  }

  function loadSavedPos() {
    try {
      var raw = readStorage(POS_KEY);
      if (!raw) return null;
      var parsed = JSON.parse(raw);
      if (
        parsed &&
        typeof parsed.left === "number" && isFinite(parsed.left) &&
        typeof parsed.bottom === "number" && isFinite(parsed.bottom)
      ) {
        return { left: Math.round(parsed.left), bottom: Math.round(parsed.bottom) };
      }
    } catch (_e) {}
    return null;
  }

  function loadSavedSize() {
    try {
      var raw = readStorage(SIZE_KEY);
      if (!raw) return null;
      var parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object") return null;
      var w = typeof parsed.width === "number" && isFinite(parsed.width) && parsed.width > 0 ? Math.round(parsed.width) : null;
      var h = typeof parsed.height === "number" && isFinite(parsed.height) && parsed.height > 0 ? Math.round(parsed.height) : null;
      if (w == null && h == null) return null;
      return { width: w, height: h };
    } catch (_e) {}
    return null;
  }

  function estimateDockHeight() {
    var dock = $("ai-dock");
    if (dock && typeof dock.getBoundingClientRect === "function") {
      var dr = dock.getBoundingClientRect();
      if (dr && dr.height > 0) return Math.round(dr.height) + 8;
    }
    return DEFAULT_DOCK_H;
  }

  function sync() {
    var mask = $("ai-mask");
    if (!mask || !isFloating(mask) || mask.hidden || (!savedPos && !savedSize)) return;
    var sheet = $("ai-sheet");
    var vp = viewport();
    if (savedSize) {
      var dockH = estimateDockHeight();
      var minW = effResizeMinWidth(vp.w);
      var maxW = effMaxWidth(vp.w);
      var minH = effMinHeight(vp.h, dockH);
      var maxH = vp.h > 0 ? Math.max(minH, vp.h - dockH - 2 * MARGIN) : 99999;
      applyInlineSize(mask, sheet, {
        width: savedSize.width != null ? clamp(savedSize.width, minW, maxW) : null,
        height: savedSize.height != null ? clamp(savedSize.height, minH, maxH) : null,
      });
    }
    if (!savedPos) return;
    var rect = typeof mask.getBoundingClientRect === "function" ? mask.getBoundingClientRect() : null;
    if (!rect || rect.width <= 0 || rect.height <= 0 || vp.w <= 0 || vp.h <= 0) {
      applyInlinePos(mask, savedPos);
      return;
    }
    applyInlinePos(mask, clampPos(savedPos.left, savedPos.bottom, rect.width, rect.height, vp.w, vp.h));
  }

  function clearSize(skipSync) {
    var mask = $("ai-mask");
    var sheet = $("ai-sheet");
    if (mask) {
      if (mask.style) mask.style.width = "";
      if (mask.classList) {
        mask.classList.remove("is-resized");
        mask.classList.remove("is-resizing");
      }
    }
    if (sheet && sheet.style) {
      sheet.style.height = "";
      sheet.style.maxHeight = "";
    }
    savedSize = null;
    removeStorage(SIZE_KEY);
    if (!skipSync && savedPos) sync();
  }

  function reset() {
    var mask = $("ai-mask");
    if (mask) {
      if (mask.style) {
        mask.style.left = "";
        mask.style.bottom = "";
        mask.style.right = "";
        mask.style.top = "";
      }
      if (mask.classList) {
        mask.classList.remove("is-moved");
        mask.classList.remove("is-dragging");
      }
    }
    savedPos = null;
    removeStorage(POS_KEY);
    clearSize(true);
  }

  function isMoved() {
    return !!savedPos;
  }

  function isResized() {
    return !!(savedSize && (savedSize.width != null || savedSize.height != null));
  }

  function handleMoveDrag(op, dx, dy) {
    var next = clampPos(op.startLeft + dx, op.startBottom - dy, op.rectW, op.rectH, op.vw, op.vh);
    applyInlinePos(op.mask, next);
    op.lastPos = next;
  }

  function handleMoveResize(op, dx, dy) {
    var d = op.dir;
    var minW = effResizeMinWidth(op.vw);
    var maxW = effMaxWidth(op.vw);
    var minSheetH = effMinHeight(op.vh, op.dockH);
    var maxSheetH = Math.max(minSheetH, op.vh - op.dockH - 2 * MARGIN);
    var nextW = op.startWidth;
    var nextLeft = op.startLeft;
    if (d.e) {
      nextW = clamp(op.startWidth + dx, minW, Math.min(maxW, Math.max(minW, op.vw - MARGIN - op.startLeft)));
    } else if (d.w) {
      var rightBound = Math.min(op.startRight, op.vw - MARGIN);
      var capW = Math.min(maxW, Math.max(minW, rightBound - MARGIN));
      nextW = clamp(op.startWidth - dx, minW, capW);
      nextLeft = Math.max(MARGIN, rightBound - nextW);
    }
    var nextSheetH = op.startSheetH;
    var nextBottom = op.startBottom;
    if (d.n) {
      nextSheetH = clamp(
        op.startSheetH - dy,
        minSheetH,
        Math.min(maxSheetH, Math.max(minSheetH, op.vh - MARGIN - op.startBottom - op.dockH))
      );
    } else if (d.s) {
      nextSheetH = clamp(
        op.startSheetH + dy,
        minSheetH,
        Math.min(maxSheetH, Math.max(minSheetH, op.vh - op.startTop - op.dockH - MARGIN))
      );
      nextBottom = Math.max(MARGIN, op.vh - (op.startTop + nextSheetH + op.dockH));
    }
    var sizeOut = {
      width: (d.w || d.e) ? Math.round(nextW) : null,
      height: (d.n || d.s) ? Math.round(nextSheetH) : null,
    };
    var posOut = clampPos(nextLeft, nextBottom, (d.w || d.e) ? sizeOut.width : op.startWidth, (d.n || d.s) ? (sizeOut.height + op.dockH) : (op.startSheetH + op.dockH), op.vw, op.vh);
    applyInlineSize(op.mask, op.sheet, sizeOut);
    applyInlinePos(op.mask, posOut);
    op.lastSize = sizeOut;
    op.lastPos = posOut;
  }

  function reclampActiveOp() {
    if (!activeOp || !activeOp.mask) return;
    var vp = viewport();
    if (!(vp.w > 0 && vp.h > 0)) return;
    var rect = typeof activeOp.mask.getBoundingClientRect === "function" ? activeOp.mask.getBoundingClientRect() : null;
    if (!rect) return;
    activeOp.vw = vp.w;
    activeOp.vh = vp.h;
    if (activeOp.mode === "drag") {
      activeOp.rectW = rect.width > 0 ? rect.width : activeOp.rectW;
      activeOp.rectH = rect.height > 0 ? rect.height : activeOp.rectH;
      var dx = (activeOp.lastClientX != null ? activeOp.lastClientX : activeOp.startX) - activeOp.startX;
      var dy = (activeOp.lastClientY != null ? activeOp.lastClientY : activeOp.startY) - activeOp.startY;
      if (activeOp.started) handleMoveDrag(activeOp, dx, dy);
      return;
    }
    var clampedStart = clampPos(activeOp.startLeft, activeOp.startBottom, Math.min(activeOp.startWidth, effMaxWidth(vp.w)), rect.height, vp.w, vp.h);
    activeOp.startLeft = clampedStart.left;
    activeOp.startRight = Math.min(activeOp.startRight, vp.w - MARGIN);
    activeOp.startBottom = clampedStart.bottom;
    activeOp.startTop = Math.max(MARGIN, activeOp.startTop);
    if (activeOp.started) {
      var rdx = (activeOp.lastClientX != null ? activeOp.lastClientX : activeOp.startX) - activeOp.startX;
      var rdy = (activeOp.lastClientY != null ? activeOp.lastClientY : activeOp.startY) - activeOp.startY;
      handleMoveResize(activeOp, rdx, rdy);
    }
  }

  function onPointerMove(ev) {
    if (!activeOp || !ev) return;
    if (typeof ev.pointerId === "number" && activeOp.pointerId != null && ev.pointerId !== activeOp.pointerId) return;
    var cx = Number(ev.clientX);
    var cy = Number(ev.clientY);
    var dx = cx - activeOp.startX;
    var dy = cy - activeOp.startY;
    if (!isFinite(dx) || !isFinite(dy)) return;
    activeOp.lastClientX = cx;
    activeOp.lastClientY = cy;
    if (!activeOp.started) {
      if (Math.abs(dx) < DRAG_THRESHOLD && Math.abs(dy) < DRAG_THRESHOLD) return;
      activeOp.started = true;
      if (activeOp.mode === "resize") {
        resizing = true;
        if (activeOp.mask && activeOp.mask.classList) activeOp.mask.classList.add("is-resizing");
      } else {
        dragging = true;
        if (activeOp.mask && activeOp.mask.classList) activeOp.mask.classList.add("is-dragging");
      }
    }
    if (activeOp.mode === "resize") handleMoveResize(activeOp, dx, dy);
    else handleMoveDrag(activeOp, dx, dy);
  }

  function endInteract(ev) {
    if (!activeOp) return;
    if (ev && ev.type !== "blur" && typeof ev.pointerId === "number" && activeOp.pointerId != null && ev.pointerId !== activeOp.pointerId) return;
    if (typeof root.removeEventListener === "function") {
      root.removeEventListener("pointermove", onPointerMove);
      root.removeEventListener("pointerup", endInteract);
      root.removeEventListener("pointercancel", endInteract);
      root.removeEventListener("blur", endInteract);
    }
    var capEl = activeOp.capEl;
    if (capEl && typeof capEl.releasePointerCapture === "function" && activeOp.pointerId != null) {
      try { capEl.releasePointerCapture(activeOp.pointerId); } catch (_e) {}
    }
    if (activeOp.mask && activeOp.mask.classList) {
      activeOp.mask.classList.remove("is-dragging");
      activeOp.mask.classList.remove("is-resizing");
    }
    dragging = false;
    resizing = false;
    if (activeOp.started) {
      if (activeOp.mode === "resize" && activeOp.lastSize) {
        var prevW = savedSize && savedSize.width != null ? savedSize.width : null;
        var prevH = savedSize && savedSize.height != null ? savedSize.height : null;
        savedSize = {
          width: activeOp.lastSize.width != null ? activeOp.lastSize.width : prevW,
          height: activeOp.lastSize.height != null ? activeOp.lastSize.height : prevH,
        };
        writeStorage(SIZE_KEY, savedSize);
      }
      if (activeOp.lastPos) {
        savedPos = activeOp.lastPos;
        writeStorage(POS_KEY, savedPos);
      }
    }
    activeOp = null;
  }

  function bindGlobalTrackers() {
    if (typeof root.addEventListener !== "function") return;
    root.addEventListener("pointermove", onPointerMove);
    root.addEventListener("pointerup", endInteract);
    root.addEventListener("pointercancel", endInteract);
    root.addEventListener("blur", endInteract);
  }

  function startPointerOp(mask, ev) {
    if (activeOp) return;
    var rzEl = findResizeHandle(ev.target);
    var sheet = $("ai-sheet");
    var sheetHidden = !sheet || !!sheet.hidden;
    var vp = viewport();
    var rect = typeof mask.getBoundingClientRect === "function" ? mask.getBoundingClientRect() : null;
    if (!rect || vp.w <= 0 || vp.h <= 0) return;

    if (rzEl) {
      var dir = normalizeResizeDir(rzEl.getAttribute("data-ai-rz"), sheetHidden);
      if (!dir) return;
      var sheetRect = (!sheetHidden && typeof sheet.getBoundingClientRect === "function") ? sheet.getBoundingClientRect() : null;
      var startSheetH = sheetRect && sheetRect.height > 0 ? sheetRect.height : 0;
      if (typeof ev.preventDefault === "function") ev.preventDefault();
      if (typeof rzEl.setPointerCapture === "function" && ev.pointerId != null) {
        try { rzEl.setPointerCapture(ev.pointerId); } catch (_e) {}
      }
      activeOp = {
        mode: "resize",
        mask: mask,
        sheet: sheet,
        capEl: rzEl,
        dir: dir,
        pointerId: ev.pointerId != null ? ev.pointerId : null,
        startX: Number(ev.clientX) || 0,
        startY: Number(ev.clientY) || 0,
        lastClientX: Number(ev.clientX) || 0,
        lastClientY: Number(ev.clientY) || 0,
        startLeft: rect.left,
        startRight: rect.right,
        startTop: rect.top,
        startBottom: vp.h - rect.bottom,
        startWidth: rect.width,
        startSheetH: startSheetH,
        dockH: Math.max(0, rect.height - startSheetH),
        vw: vp.w,
        vh: vp.h,
        started: false,
        lastPos: null,
        lastSize: null,
      };
      bindGlobalTrackers();
      return;
    }

    if (!isDragHandle(ev.target)) return;
    if (typeof ev.preventDefault === "function") ev.preventDefault();
    var handleEl = (ev.target && ev.target.closest)
      ? (ev.target.closest("#ai-drag-grip") || ev.target.closest(".ai-h") || ev.target.closest(".ai-live-bar"))
      : null;
    if (handleEl && typeof handleEl.setPointerCapture === "function" && ev.pointerId != null) {
      try { handleEl.setPointerCapture(ev.pointerId); } catch (_e) {}
    }
    activeOp = {
      mode: "drag",
      mask: mask,
      capEl: handleEl,
      pointerId: ev.pointerId != null ? ev.pointerId : null,
      startX: Number(ev.clientX) || 0,
      startY: Number(ev.clientY) || 0,
      lastClientX: Number(ev.clientX) || 0,
      lastClientY: Number(ev.clientY) || 0,
      startLeft: rect.left,
      startBottom: vp.h - rect.bottom,
      rectW: rect.width,
      rectH: rect.height,
      vw: vp.w,
      vh: vp.h,
      started: false,
      lastPos: null,
    };
    bindGlobalTrackers();
  }

  function init() {
    var mask = $("ai-mask");
    if (!mask) return;
    if (!mask._aiDragBound) {
      mask._aiDragBound = true;
      mask.addEventListener("pointerdown", function (ev) {
        if (!ev || !isFloating(mask) || mask.hidden) return;
        if (activeOp) return;
        if (ev.pointerType !== "touch" && typeof ev.button === "number" && ev.button !== 0) return;
        startPointerOp(mask, ev);
      });
      mask.addEventListener("dblclick", function (ev) {
        if (!ev || !isFloating(mask) || mask.hidden) return;
        if (findResizeHandle(ev.target)) { clearSize(); return; }
        if (isDragHandle(ev.target)) reset();
      });
    }
    if (!resizeBound && typeof root.addEventListener === "function") {
      resizeBound = true;
      root.addEventListener("resize", function () {
        if (activeOp) reclampActiveOp();
        sync();
      });
    }
    if (!resizeObserver && typeof root.ResizeObserver === "function") {
      try {
        resizeObserver = new root.ResizeObserver(function () {
          if (!dragging && !resizing && (savedPos || savedSize)) sync();
        });
        resizeObserver.observe(mask);
      } catch (_e) {
        resizeObserver = null;
      }
    }
    savedPos = loadSavedPos();
    savedSize = loadSavedSize();
    if (!mask.hidden) sync();
  }

  root.DeskAIDrag = {
    init: init,
    sync: sync,
    reset: reset,
    clearSize: clearSize,
    isMoved: isMoved,
    isResized: isResized,
  };
})(window);
