/* 合天 AI 语音唤醒 DOM 挂载、旺财悬浮宠与声波视图模块（window.DeskAIWakeUI，ADR-0023）。
 * 严守物理隔离：零交易/报单句柄，纯视图渲染、位置持久化与错误文案脱敏。
 */
(function (root) {
  "use strict";

  var PET_POS_LS_KEY = "desk.aiWakePetPos";

  function $(id) {
    return typeof document !== "undefined" ? document.getElementById(id) : null;
  }

  function readBrandColor() {
    try {
      if (typeof document !== "undefined" && document.documentElement && typeof root.getComputedStyle === "function") {
        var c = String(root.getComputedStyle(document.documentElement).getPropertyValue("--c-brand") || "").trim();
        if (c) return c;
      }
    } catch (_e) {}
    return "#00B8B8";
  }

  function ensureMountedDom() {
    if (typeof document === "undefined" || !document.createElement) return;
    var dock = $("ai-dock");
    var shell = $("ai-composer-shell");
    var comp = $("ai-composer");
    var cright = comp ? comp.querySelector(".ai-cright") : null;
    var barHost = shell || dock;
    if (barHost && !$("ai-wake-bar")) {
      var bar = document.createElement("div");
      bar.id = "ai-wake-bar";
      bar.className = "ai-wake-bar";
      bar.hidden = true;
      bar.innerHTML =
        '<div class="ai-wake-bar-left">' +
          '<span class="ai-wake-bar-dot" aria-hidden="true"></span>' +
          '<span class="ai-wake-bar-text" id="ai-wake-bar-text"></span>' +
        "</div>" +
        '<div class="ai-wake-bar-right">' +
          '<span class="ai-wake-bar-cd" id="ai-wake-bar-cd" hidden>8s</span>' +
          '<button type="button" class="ai-wake-bar-act" id="ai-wake-bar-act">结束</button>' +
        "</div>";
      barHost.appendChild(bar);
    }
    if (cright && !$("ai-wake-pill")) {
      var pill = document.createElement("div");
      pill.id = "ai-wake-pill";
      pill.className = "ai-wake-pill";
      pill.innerHTML =
        '<button type="button" class="ai-wake-tbtn" id="ai-wake-toggle" title="点击开启或关闭本机常驻语音唤醒">' +
          '<span class="ai-wake-dot" aria-hidden="true"></span>' +
          '<span class="ai-wake-label" id="ai-wake-label">唤醒</span>' +
        "</button>" +
        '<span class="ai-wake-sep" aria-hidden="true"></span>' +
        '<button type="button" class="ai-wake-mbtn ai-wake-fexit" id="ai-wake-followup-exit" title="结束连续追问" hidden>×</button>' +
        '<button type="button" class="ai-wake-mbtn" id="ai-wake-pet-min" title="收起面板，缩为右下角旺财悬浮小宠物" hidden>' +
          '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 7c.3-2.4 1.4-3.4 3-3.4s2.7 1 3 3.4"/><path d="M2 7.2c2.2.8 4.1 1 6 1s3.8-.2 6-1c-.9 2.9-2.2 5.3-4 5.8H6c-1.8-.5-3.1-2.9-4-5.8z"/></svg>' +
        "</button>" +
        '<button type="button" class="ai-wake-mbtn" id="ai-wake-menu-btn" title="配置唤醒词、模式与灵敏度">' +
          '<svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7.5L6 4.5l3 3"/></svg>' +
        "</button>";
      var micBtn = $("ai-mic");
      if (micBtn && micBtn.parentNode === cright) cright.insertBefore(pill, micBtn);
      else cright.appendChild(pill);
    }
    if (shell && !$("ai-wake-pop")) {
      var pop = document.createElement("div");
      pop.id = "ai-wake-pop";
      pop.className = "ai-wake-pop";
      pop.hidden = true;
      pop.innerHTML =
        '<div class="ai-wake-pop-head">' +
          "<strong>语音唤醒</strong>" +
          '<span class="ai-wake-stpill" id="ai-wake-stpill"><i id="ai-wake-status-dot"></i><span id="ai-wake-status-txt">未就绪</span></span>' +
        "</div>" +
        '<div class="ai-wake-field">' +
          '<div class="ai-wake-flabel">' +
            '<label for="ai-wake-word" title="支持 2–8 个常用汉字，保存后热生效">唤醒词</label>' +
            '<span class="ai-wake-pinyin" id="ai-wake-pinyin" hidden></span>' +
          "</div>" +
          '<div class="ai-wake-wrow">' +
            '<input id="ai-wake-word" type="text" maxlength="8" autocomplete="off" spellcheck="false" placeholder="旺财旺财" />' +
            '<button type="button" class="ai-wake-save" id="ai-wake-save">保存</button>' +
          "</div>" +
          '<div class="ai-wake-err" id="ai-wake-err" hidden></div>' +
        "</div>" +
        '<div class="ai-wake-row" hidden>' +
          '<span title="智能指令：一句连说或停顿后走本地+云端路由；Live 通话：直连 Gemini 4 Live">唤醒后</span>' +
          '<div class="ai-wake-seg" id="ai-wake-mode-seg">' +
            '<button type="button" data-wake-mode="smart">智能指令</button>' +
            '<button type="button" data-wake-mode="live">Live 通话</button>' +
          "</div>" +
        "</div>" +
        '<div class="ai-wake-row">' +
          '<span title="稳妥：减少环境人声误唤醒；灵敏：低声轻唤更易触发">灵敏度</span>' +
          '<div class="ai-wake-seg" id="ai-wake-sens-seg">' +
            '<button type="button" data-wake-sens="low">稳妥</button>' +
            '<button type="button" data-wake-sens="mid">标准</button>' +
            '<button type="button" data-wake-sens="high">灵敏</button>' +
          "</div>" +
        "</div>" +
        '<label class="ai-wake-chk" hidden title="唤醒停顿时播放轻耳标音">' +
          '<span>唤醒轻提示音</span><input id="ai-wake-reply" type="checkbox" checked />' +
        "</label>" +
        '<label class="ai-wake-chk" hidden title="指令完成后保留免唤醒连续追问窗（仅只读/导航）">' +
          '<span>连续追问</span><input id="ai-wake-followup" type="checkbox" />' +
        "</label>" +
        '<label class="ai-wake-chk" hidden title="打开页面时自动开启旺财并在右下角待命">' +
          '<span>打开默认待命</span><input id="ai-wake-autostart" type="checkbox" checked />' +
        "</label>" +
        '<div class="ai-wake-foot">' +
          '<span id="ai-wake-foot-msg">本机离线语音已就绪</span>' +
          '<button type="button" class="ai-wake-copy" id="ai-wake-copy-cmd" hidden>复制安装命令</button>' +
        "</div>";
      shell.appendChild(pop);
    }
    if (shell && !$("ai-wake-wave")) {
      var wave = document.createElement("div");
      wave.id = "ai-wake-wave";
      wave.className = "ai-wave-pill ai-wake-wave";
      wave.hidden = true;
      wave.innerHTML =
        '<button type="button" class="ai-wbtn ai-wcancel" id="ai-wake-wave-cancel" title="取消当前语音 (Esc)">×</button>' +
        '<span class="ai-wake-wstatus" id="ai-wake-wave-status">聆听中</span>' +
        '<div class="ai-wcanvas-wrap">' +
          '<canvas id="ai-wake-wave-canvas" height="28"></canvas>' +
          '<span class="ai-wtime num" id="ai-wake-wave-time">0:00</span>' +
        "</div>" +
        '<button type="button" class="ai-wbtn ai-wsend" id="ai-wake-wave-send" title="结束并立即发送">↑</button>';
      shell.appendChild(wave);
    }
    var petHost = (typeof document !== "undefined" && document.body) || (dock && dock.parentNode) || shell;
    if (petHost && !$("ai-wake-pet")) {
      var pet = document.createElement("div");
      pet.id = "ai-wake-pet";
      pet.className = "ai-wake-pet";
      pet.hidden = true;
      pet.innerHTML =
        '<div class="ai-wake-pet-bub" id="ai-wake-pet-bub" hidden role="status">' +
          '<div class="ai-wake-pet-heard" id="ai-wake-pet-heard" hidden></div>' +
          '<div class="ai-wake-pet-body">' +
            '<span class="ai-wake-pet-txt" id="ai-wake-pet-txt"></span>' +
            '<span class="ai-wake-pet-cd" id="ai-wake-pet-cd" hidden>8s</span>' +
          "</div>" +
          '<div class="ai-wake-pet-acts" id="ai-wake-pet-acts" hidden>' +
            '<button type="button" class="ai-wake-pet-act" id="ai-wake-pet-stop-tts" hidden data-tip="停止语音播报 (Esc)">⏹ 停播</button>' +
            '<button type="button" class="ai-wake-pet-act" id="ai-wake-pet-expand" hidden data-tip="展开副驾查看完整回复">展开</button>' +
          "</div>" +
        "</div>" +
        '<div class="ai-wake-pet-wrap">' +
          '<button type="button" class="ai-wake-pet-orb" id="ai-wake-pet-orb" title="旺财语音助手（点击展开副驾，按住拖动位置）" aria-label="旺财悬浮语音助手">' +
            '<span class="ai-wake-pet-ring" aria-hidden="true"></span>' +
            '<svg class="ai-wake-pet-svg" viewBox="0 0 56 56" fill="none" aria-hidden="true">' +
              "<defs>" +
                '<linearGradient id="xiaojin-crown-grad" x1="20%" y1="0%" x2="80%" y2="100%">' +
                  '<stop offset="0%" stop-color="#FFF9DB"/>' +
                  '<stop offset="36%" stop-color="#FFE066"/>' +
                  '<stop offset="76%" stop-color="#F59E0B"/>' +
                  '<stop offset="100%" stop-color="#B45309"/>' +
                "</linearGradient>" +
                '<linearGradient id="xiaojin-body-grad" x1="15%" y1="10%" x2="85%" y2="95%">' +
                  '<stop offset="0%" stop-color="#FFF0A8"/>' +
                  '<stop offset="32%" stop-color="#FBBF24"/>' +
                  '<stop offset="78%" stop-color="#D97706"/>' +
                  '<stop offset="100%" stop-color="#92400E"/>' +
                "</linearGradient>" +
                '<linearGradient id="xiaojin-rim-grad" x1="0%" y1="0%" x2="100%" y2="0%">' +
                  '<stop offset="0%" stop-color="#E5A00D"/>' +
                  '<stop offset="50%" stop-color="#FFFBEB"/>' +
                  '<stop offset="100%" stop-color="#E5A00D"/>' +
                "</linearGradient>" +
                '<linearGradient id="xiaojin-visor-grad" x1="0%" y1="0%" x2="0%" y2="100%">' +
                  '<stop offset="0%" stop-color="#3D2406"/>' +
                  '<stop offset="100%" stop-color="#1E1103"/>' +
                "</linearGradient>" +
              "</defs>" +
              '<ellipse cx="28" cy="46.2" rx="16.5" ry="2.6" fill="rgba(146,64,14,.22)"/>' +
              '<path d="M16.5 23.8 C16.8 14.8, 21.8 11.2, 28 11.2 C34.2 11.2, 39.2 14.8, 39.5 23.8 Z" fill="url(#xiaojin-crown-grad)" stroke="#B45309" stroke-width="1"/>' +
              '<path d="M20.5 16.2 C23 13.5, 29.5 13.2, 33.8 15.2" stroke="#FFFBEB" stroke-width="1.6" stroke-linecap="round" opacity="0.85"/>' +
              '<circle cx="28" cy="17.6" r="3.4" stroke="#B45309" stroke-width="0.95" fill="rgba(255,251,235,0.28)" opacity="0.82"/>' +
              '<rect x="26.7" y="16.3" width="2.6" height="2.6" rx="0.4" fill="#92400E" opacity="0.72"/>' +
              '<path d="M5.5 20.8 C12.5 23.2, 19.5 23.8, 28 23.8 C36.5 23.8, 43.5 23.2, 50.5 20.8 C52.4 20.1, 53.3 22.6, 51.6 25.4 C48.4 31.2, 44.8 41.2, 37.8 43.2 C34.2 44.2, 21.8 44.2, 18.2 43.2 C11.2 41.2, 7.6 31.2, 4.4 25.4 C2.7 22.6, 3.6 20.1, 5.5 20.8 Z" fill="url(#xiaojin-body-grad)" stroke="#92400E" stroke-width="1.05" stroke-linejoin="round"/>' +
              '<path d="M6.4 21.5 C13.2 23.7, 20 24.3, 28 24.3 C36 24.3, 42.8 23.7, 49.6 21.5" stroke="url(#xiaojin-rim-grad)" stroke-width="1.6" stroke-linecap="round"/>' +
              '<path d="M18.8 40.8 C24.5 42, 31.5 42, 37.2 40.8" stroke="#FDE68A" stroke-width="1.1" stroke-linecap="round" opacity="0.6"/>' +
              '<path class="ai-pet-sparkle" d="M46.5 8.5 L47.6 11.4 L50.5 12.5 L47.6 13.6 L46.5 16.5 L45.4 13.6 L42.5 12.5 L45.4 11.4 Z" fill="#FDE047" stroke="#D97706" stroke-width="0.4"/>' +
              '<circle class="ai-pet-sparkle-dot" cx="10.8" cy="13.8" r="1.4" fill="#FDE047" opacity="0.85"/>' +
              '<rect x="15.5" y="25.8" width="25" height="13.4" rx="6.7" fill="url(#xiaojin-visor-grad)" stroke="#FCD34D" stroke-width="1.15"/>' +
              '<g class="ai-pet-eyes-idle">' +
                '<ellipse class="ai-pet-eye" cx="22.8" cy="31.5" rx="2.1" ry="2.5" fill="#FDE68A"/>' +
                '<ellipse class="ai-pet-eye" cx="33.2" cy="31.5" rx="2.1" ry="2.5" fill="#FDE68A"/>' +
                '<circle cx="23.5" cy="30.6" r="0.75" fill="#FFFFFF"/>' +
                '<circle cx="33.9" cy="30.6" r="0.75" fill="#FFFFFF"/>' +
                '<path d="M25.5 35.4 C26.6 36.4, 29.4 36.4, 30.5 35.4" stroke="#FCD34D" stroke-width="1.35" stroke-linecap="round"/>' +
              "</g>" +
              '<g class="ai-pet-eyes-listen">' +
                '<rect class="ai-pet-bar ai-pet-b1" x="21.2" y="29" width="2.4" height="6.8" rx="1.2" fill="#FEF08A"/>' +
                '<rect class="ai-pet-bar ai-pet-b2" x="26.8" y="27.2" width="2.4" height="10.4" rx="1.2" fill="#FACC15"/>' +
                '<rect class="ai-pet-bar ai-pet-b3" x="32.4" y="29" width="2.4" height="6.8" rx="1.2" fill="#FEF08A"/>' +
              "</g>" +
              '<g class="ai-pet-eyes-sleep">' +
                '<path d="M20.4 32.2 Q22.8 34.2 25.2 32.2" stroke="#FBBF24" stroke-width="1.5" stroke-linecap="round"/>' +
                '<path d="M30.8 32.2 Q33.2 34.2 35.6 32.2" stroke="#FBBF24" stroke-width="1.5" stroke-linecap="round"/>' +
                '<path d="M26.2 35.6 Q28 36.6 29.8 35.6" stroke="#F59E0B" stroke-width="1.2" stroke-linecap="round"/>' +
              "</g>" +
            "</svg>" +
          "</button>" +
          '<button type="button" class="ai-wake-pet-live" id="ai-wake-pet-live" title="一键进入 Live 实时通话" aria-label="一键进入 Live 实时通话">✦</button>' +
          '<button type="button" class="ai-wake-pet-off" id="ai-wake-pet-off" title="关闭旺财语音唤醒" aria-label="关闭旺财语音唤醒">×</button>' +
        "</div>";
      petHost.appendChild(pet);
    }
  }

  function loadPetPos() {
    try {
      var raw = root.localStorage && root.localStorage.getItem(PET_POS_LS_KEY);
      if (!raw) return null;
      var p = JSON.parse(raw);
      if (p && typeof p.left === "number" && isFinite(p.left) && typeof p.bottom === "number" && isFinite(p.bottom)) {
        return { left: Math.round(p.left), bottom: Math.round(p.bottom) };
      }
    } catch (_e) {}
    return null;
  }

  function applyPetPos(petEl, posHolder) {
    if (!petEl || !petEl.style) return;
    if (!posHolder.petPos) posHolder.petPos = loadPetPos();
    if (!posHolder.petPos) {
      petEl.style.left = "";
      petEl.style.bottom = "";
      petEl.style.right = "";
      petEl.style.top = "";
      if (petEl.classList) petEl.classList.remove("is-left");
      return;
    }
    var vw = Number(root.innerWidth) || 0;
    var vh = Number(root.innerHeight) || 0;
    var margin = 10;
    var size = 56;
    var left = vw > 0 ? Math.min(Math.max(margin, posHolder.petPos.left), Math.max(margin, vw - size - margin)) : posHolder.petPos.left;
    var bottom = vh > 0 ? Math.min(Math.max(margin, posHolder.petPos.bottom), Math.max(margin, vh - size - margin)) : posHolder.petPos.bottom;
    posHolder.petPos = { left: Math.round(left), bottom: Math.round(bottom) };
    petEl.style.left = posHolder.petPos.left + "px";
    petEl.style.bottom = posHolder.petPos.bottom + "px";
    petEl.style.right = "auto";
    petEl.style.top = "auto";
    if (petEl.classList && vw > 0) petEl.classList.toggle("is-left", posHolder.petPos.left < vw * 0.42);
  }

  function renderPetUi(ctx, barMsg) {
    var pet = $("ai-wake-pet");
    if (!pet) return;
    var state = ctx.state;
    var dormant = ctx.petDormantReady && state === "off";
    var visible = ctx.petMode && (state !== "off" || dormant);
    pet.hidden = !visible;
    if (!visible) return;
    applyPetPos(pet, ctx.posHolder);
    if (pet.classList) {
      pet.classList.remove("is-standby", "is-listening", "is-followup", "is-paused", "is-dormant", "is-reconnecting");
      if (ctx.reconnecting) pet.classList.add("is-reconnecting");
      else if (dormant) pet.classList.add("is-dormant");
      else if (state === "paused") pet.classList.add("is-paused");
      else if (state === "awake" || state === "listening" || state === "transcribing" || state === "dispatching") pet.classList.add("is-listening");
      else if (state === "followup" || state === "live_handoff") pet.classList.add("is-followup");
      else pet.classList.add("is-standby");
    }
    var petLiveBtn = $("ai-wake-pet-live");
    if (petLiveBtn) petLiveBtn.hidden = !!ctx.remoteBlocked;
    var orbEl = $("ai-wake-pet-orb");
    if (orbEl && orbEl.setAttribute) {
      orbEl.setAttribute("title", dormant ? "旺财语音助手（点击开启语音待命，按住拖动位置）" : "旺财语音助手（点击展开副驾，按住拖动位置）");
    }
    var bub = $("ai-wake-pet-bub");
    var heardEl = $("ai-wake-pet-heard");
    var txtEl = $("ai-wake-pet-txt");
    var cdEl = $("ai-wake-pet-cd");
    var actsEl = $("ai-wake-pet-acts");
    var stopTtsBtn = $("ai-wake-pet-stop-tts");
    var expandBtn = $("ai-wake-pet-expand");
    var liveTxt = barMsg || "";
    var isErr = false;
    var isProbe = false;
    var showCd = false;
    if (!liveTxt) {
      if (ctx.reconnecting) { liveTxt = ctx.petBubbleText || "连接闪断 · 重连中…"; }
      else if (dormant) {
        if (ctx.petBubbleText) { liveTxt = ctx.petBubbleText; isErr = ctx.petBubbleIsErr; isProbe = ctx.petBubbleKind === "probe"; }
      } else if (state === "awake") liveTxt = "我在，请说…";
      else if (state === "listening") liveTxt = ctx.activeProbeId ? "正在听您补充…" : (ctx.listeningFromFollowup ? "请继续说…" : "正在聆听…");
      else if (state === "transcribing") liveTxt = "识别中…";
      else if (state === "dispatching") { liveTxt = ctx.petBubbleText || "处理中…"; isProbe = !!ctx.activeProbeId; }
      else if (state === "followup") { liveTxt = ctx.activeProbeId ? (ctx.lastProbePrompt || ctx.petBubbleText || "请补充参数…") : (ctx.petBubbleText || "可继续追问"); isProbe = !!ctx.activeProbeId; showCd = true; }
      else if (state === "paused") {
        if (ctx.peerPreempted && !ctx.hasWs) liveTxt = "已被其他页接管 · 点我切回";
        else if (ctx.petBubbleText) { liveTxt = ctx.petBubbleText; isErr = ctx.petBubbleIsErr; isProbe = ctx.petBubbleKind === "probe"; }
        else liveTxt = "已暂停监听";
      } else if (ctx.petBubbleText) { liveTxt = ctx.petBubbleText; isErr = ctx.petBubbleIsErr; isProbe = ctx.petBubbleKind === "probe"; }
      else if (state === "standby" && ctx.audioSuspended) liveTxt = "待点击页面激活收音";
    } else if (ctx.activeProbeId && ctx.petBubbleKind === "probe") {
      isProbe = true;
    }
    var heardRaw = String(ctx.petHeardText || "").trim();
    var showHeard = !!(!ctx.reconnecting && !dormant && heardRaw && (state === "listening" || state === "transcribing" || state === "dispatching" || (state === "standby" && ctx.petBubbleText) || (state === "paused" && ctx.petBubbleText)));
    if (heardEl) {
      heardEl.hidden = !showHeard;
      if (showHeard) heardEl.textContent = state === "listening" ? heardRaw : "“" + heardRaw + "”";
    }
    if (bub) {
      bub.hidden = !liveTxt;
      if (bub.classList) {
        bub.classList.toggle("is-err", isErr);
        bub.classList.toggle("is-probe", !isErr && isProbe);
      }
    }
    if (txtEl && liveTxt) txtEl.textContent = liveTxt;
    if (cdEl) {
      cdEl.hidden = !showCd;
      if (showCd) cdEl.textContent = Math.max(0, ctx.followupSecLeft) + "s";
    }
    var showStopTts = !!ctx.ttsSpeaking;
    var showExpand = !!(!ctx.reconnecting && !dormant && liveTxt && ((state === "dispatching" && ctx.petBubbleText) || ((state === "standby" || state === "paused") && ctx.hasReplyBubble)));
    if (stopTtsBtn) stopTtsBtn.hidden = !showStopTts;
    if (expandBtn) expandBtn.hidden = !showExpand;
    if (actsEl) actsEl.hidden = !(showStopTts || showExpand);
  }

  function renderUi(ctx, barMsg, barKind) {
    var pill = $("ai-wake-pill");
    var lbl = $("ai-wake-label");
    var bar = $("ai-wake-bar");
    var barTxt = $("ai-wake-bar-text");
    var barCd = $("ai-wake-bar-cd");
    var barAct = $("ai-wake-bar-act");
    var shell = $("ai-composer-shell");
    var wave = $("ai-wake-wave");
    var state = ctx.state;
    var config = ctx.config;
    var kwsStatus = ctx.kwsStatus;
    var remoteBlocked = ctx.remoteBlocked;

    if (pill) {
      pill.classList.remove("is-standby", "is-listening", "is-followup", "is-paused", "is-error");
      if (remoteBlocked || (state === "off" && kwsStatus.ok && !kwsStatus.ready)) {
        pill.classList.add("is-error");
      } else if (state === "standby" || state === "starting") {
        pill.classList.add("is-standby");
      } else if (state === "awake" || state === "listening" || state === "transcribing" || state === "dispatching") {
        pill.classList.add("is-listening");
      } else if (state === "followup" || state === "live_handoff") {
        pill.classList.add("is-followup");
      } else if (state === "paused") {
        pill.classList.add("is-paused");
      }
    }
    if (lbl) {
      if (remoteBlocked) lbl.textContent = "仅本机";
      else if (state === "paused") lbl.textContent = "已避让";
      else if (state === "followup") lbl.textContent = (ctx.activeProbeId ? "待补充 " : "追问 ") + Math.max(0, ctx.followupSecLeft) + "s";
      else if (state === "live_handoff") lbl.textContent = "实时通话";
      else if (state === "off") lbl.textContent = "唤醒";
      else if (state === "standby" && ctx.audioSuspended) lbl.textContent = "待激活";
      else lbl.textContent = config.keyword || "唤醒";
    }
    var tbtn = $("ai-wake-toggle");
    if (tbtn) {
      if (remoteBlocked) tbtn.title = "仅限本机浏览器访问时启用语音唤醒";
      else if (state === "paused" && ctx.peerPreempted && !ctx.hasWs) tbtn.title = "已由其他标签页接管，点击切回本页唤醒";
      else if (state === "paused") tbtn.title = "弹窗、播报、通话或后台时自动暂停唤醒（点击关闭唤醒）";
      else if (state === "followup") tbtn.title = "免唤醒连续追问中（点击关闭唤醒，点 × 退回待命）";
      else if (state === "off") tbtn.title = "点击开启本机常驻语音唤醒";
      else if (state === "standby" && ctx.audioSuspended) tbtn.title = "待点击页面激活收音";
      else tbtn.title = "语音唤醒待命中，点击关闭";
    }
    var fuExit = $("ai-wake-followup-exit");
    if (fuExit) fuExit.hidden = (state !== "followup");
    var qInp = $("ai-q");
    if (qInp) {
      if (state === "followup") {
        var ph = (ctx.activeProbeId && ctx.lastProbePrompt)
          ? String(ctx.lastProbePrompt).slice(0, 28)
          : "直接开口追问，或输入指令";
        qInp.placeholder = ph;
        if (qInp.setAttribute) qInp.setAttribute("data-wake-ph", "1");
      } else if (qInp.getAttribute && qInp.getAttribute("data-wake-ph") === "1") {
        qInp.placeholder = "输入指令";
        if (qInp.removeAttribute) qInp.removeAttribute("data-wake-ph");
      }
    }

    var effMsg = barMsg || (state === "off" ? ctx.stickyBarMsg : "");
    var effKind = barKind || (state === "off" ? ctx.stickyBarKind : "");
    var showBar = Boolean(effMsg);
    if (bar) {
      bar.classList.remove("is-paused", "is-error");
      var txt = effMsg || "";
      var actLabel = state === "off" ? "关闭" : "结束";
      if (showBar) {
        if (effKind === "err") bar.classList.add("is-error");
        else if (effKind === "warn") bar.classList.add("is-paused");
      }
      bar.hidden = !showBar;
      if (barTxt && txt) barTxt.textContent = txt;
      if (barCd) barCd.hidden = true;
      if (barAct) barAct.textContent = actLabel;
    }
    if (shell && shell.classList) shell.classList.toggle("has-wake-notice", showBar);

    var isRecUi = !showBar && (state === "awake" || state === "listening" || state === "transcribing" || state === "dispatching");
    if (shell && shell.classList) shell.classList.toggle("is-wake-recording", isRecUi);
    if (wave) wave.hidden = !isRecUi;
    var wStatus = $("ai-wake-wave-status");
    if (wStatus && isRecUi) {
      if (state === "awake") wStatus.textContent = "已唤醒";
      else if (state === "listening") wStatus.textContent = ctx.activeProbeId ? "补充参数" : "聆听中";
      else if (state === "transcribing") wStatus.textContent = "转写中...";
      else if (state === "dispatching") wStatus.textContent = "执行中...";
    }
    var wSendBtn = $("ai-wake-wave-send");
    if (wSendBtn) wSendBtn.hidden = (state !== "listening");

    var pop = $("ai-wake-pop");
    if (pop) {
      pop.hidden = !ctx.popoverOpen;
      if (ctx.popoverOpen && shell && typeof shell.getBoundingClientRect === "function") {
        try {
          var rect = shell.getBoundingClientRect();
          if (pop.classList) pop.classList.toggle("is-below", rect && rect.top > 0 && rect.top < 320);
        } catch (_e) {}
      }
    }

    var stPill = $("ai-wake-stpill");
    var stTxt = $("ai-wake-status-txt");
    var footMsg = $("ai-wake-foot-msg");
    var copyBtn = $("ai-wake-copy-cmd");
    if (remoteBlocked) {
      if (stPill) { stPill.classList.remove("is-ready"); stPill.classList.add("is-down"); }
      if (stTxt) stTxt.textContent = "仅本机";
      if (footMsg) footMsg.textContent = ctx.loopbackReason || "仅限本机浏览器访问时启用";
      if (copyBtn) copyBtn.hidden = true;
    } else if (kwsStatus.ready) {
      var isActListening = (state === "awake" || state === "listening" || state === "followup");
      var isReadyStandby = (state === "standby" && ctx.wsReadyReceived && !ctx.wsConfigAligning && !ctx.audioSuspended);
      var isGreen = (isReadyStandby || isActListening || state === "live_handoff");
      if (stPill) {
        stPill.classList.toggle("is-ready", isGreen);
        stPill.classList.remove("is-down");
      }
      if (stTxt) {
        if (state === "off") stTxt.textContent = "未开启";
        else if (state === "paused") stTxt.textContent = "已暂停";
        else if (state === "live_handoff") stTxt.textContent = "通话中";
        else if (state === "transcribing") stTxt.textContent = "转写中";
        else if (state === "dispatching") stTxt.textContent = "处理中";
        else if (isActListening) stTxt.textContent = "聆听中";
        else if (state === "starting" || ctx.wsConfigAligning || !ctx.wsReadyReceived) stTxt.textContent = "启动中";
        else if (ctx.audioSuspended) stTxt.textContent = "待激活";
        else stTxt.textContent = "待命中";
      }
      if (footMsg) footMsg.textContent = ctx.audioSuspended ? "待点击页面激活收音" : "本机离线语音已就绪";
      if (copyBtn) copyBtn.hidden = true;
    } else {
      if (stPill) { stPill.classList.remove("is-ready"); stPill.classList.add("is-down"); }
      if (stTxt) stTxt.textContent = "未就绪";
      if (footMsg) {
        var rawErr = String(kwsStatus.error || "").toLowerCase();
        if (rawErr.indexOf("18081") >= 0 || rawErr.indexOf("连接") >= 0 || rawErr.indexOf("refused") >= 0 || rawErr.indexOf("timeout") >= 0) {
          footMsg.textContent = "本机语音服务未启动";
        } else if (rawErr.indexOf("key") >= 0 || rawErr.indexOf("密钥") >= 0 || rawErr.indexOf("/") >= 0 || rawErr.indexOf("401") >= 0 || rawErr.indexOf("403") >= 0) {
          footMsg.textContent = "本机语音凭证未就绪";
        } else if (rawErr.indexOf("model") >= 0 || rawErr.indexOf("模型") >= 0 || rawErr.indexOf("sherpa") >= 0) {
          footMsg.textContent = "离线语音模型未安装";
        } else {
          footMsg.textContent = "离线语音暂不可用";
        }
      }
      if (copyBtn) copyBtn.hidden = false;
    }

    var wordInp = $("ai-wake-word");
    var pyEl = $("ai-wake-pinyin");
    if (wordInp && document.activeElement !== wordInp && !wordInp.value) wordInp.value = config.keyword;
    if (pyEl) pyEl.textContent = config.pinyin || "";
    var replyChk = $("ai-wake-reply");
    var fuChk = $("ai-wake-followup");
    var autoChk = $("ai-wake-autostart");
    if (replyChk) replyChk.checked = !!config.reply_enabled;
    if (fuChk) fuChk.checked = !!config.followup_enabled;
    if (autoChk) autoChk.checked = config.auto_start !== false;

    var popEl = $("ai-wake-pop");
    if (popEl && popEl.querySelectorAll) {
      var modeBtns = popEl.querySelectorAll("[data-wake-mode]");
      for (var i = 0; i < modeBtns.length; i++) {
        modeBtns[i].classList.toggle("on", modeBtns[i].getAttribute("data-wake-mode") === config.mode);
      }
      var sensBtns = popEl.querySelectorAll("[data-wake-sens]");
      for (var j = 0; j < sensBtns.length; j++) {
        sensBtns[j].classList.toggle("on", sensBtns[j].getAttribute("data-wake-sens") === config.sensitivity);
      }
    }
    var minBtn = $("ai-wake-pet-min");
    if (minBtn) minBtn.hidden = !(!ctx.petMode && !remoteBlocked && (state !== "off" || kwsStatus.ready));
    renderPetUi(ctx, barMsg);
  }

  function drawListenWave(waveLevels, captureStartAt) {
    var canvas = $("ai-wake-wave-canvas");
    if (!canvas) return false;
    var ctx = canvas.getContext && canvas.getContext("2d");
    if (!ctx) return false;
    var w = (canvas.width = canvas.clientWidth || 200);
    var h = (canvas.height = 24);
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = readBrandColor();
    var maxBars = Math.max(12, Math.floor(w / 5));
    var slice = waveLevels.slice(-maxBars);
    for (var i = 0; i < slice.length; i++) {
      var bh = Math.max(3, Math.round(Math.min(1, slice[i] * 5) * (h - 4)));
      var y = Math.round((h - bh) / 2);
      ctx.fillRect(i * 5, y, 2.5, bh);
    }
    var tEl = $("ai-wake-wave-time");
    if (tEl && captureStartAt) {
      var sec = Math.max(0, Math.floor((Date.now() - captureStartAt) / 1000));
      tEl.textContent = "0:" + (sec < 10 ? "0" : "") + sec;
    }
    return true;
  }

  function bindPetDrag(petOrb, posHolder, onOrbClick) {
    var dragState = null;
    var dragMoved = false;
    petOrb.addEventListener("pointerdown", function (ev) {
      if (ev && ev.button != null && ev.button !== 0) return;
      var petEl = $("ai-wake-pet");
      if (!petEl || typeof petEl.getBoundingClientRect !== "function") return;
      var r = petEl.getBoundingClientRect();
      var vh = Number(root.innerHeight) || 0;
      dragState = {
        sx: ev.clientX || 0,
        sy: ev.clientY || 0,
        left: r.left,
        bottom: Math.max(10, vh - r.bottom),
      };
      dragMoved = false;
      if (petOrb.setPointerCapture && ev.pointerId != null) {
        try { petOrb.setPointerCapture(ev.pointerId); } catch (_e) {}
      }
    });
    petOrb.addEventListener("pointermove", function (ev) {
      if (!dragState) return;
      var dx = (ev.clientX || 0) - dragState.sx;
      var dy = (ev.clientY || 0) - dragState.sy;
      if (!dragMoved && Math.abs(dx) + Math.abs(dy) < 5) return;
      dragMoved = true;
      posHolder.petPos = { left: dragState.left + dx, bottom: dragState.bottom - dy };
      applyPetPos($("ai-wake-pet"), posHolder);
    });
    var finishDrag = function (ev) {
      if (!dragState) return;
      if (petOrb.releasePointerCapture && ev && ev.pointerId != null) {
        try { petOrb.releasePointerCapture(ev.pointerId); } catch (_e) {}
      }
      dragState = null;
      if (dragMoved && posHolder.petPos) {
        try { if (root.localStorage) root.localStorage.setItem(PET_POS_LS_KEY, JSON.stringify(posHolder.petPos)); } catch (_e) {}
      }
    };
    petOrb.addEventListener("pointerup", finishDrag);
    petOrb.addEventListener("pointercancel", finishDrag);
    petOrb.addEventListener("click", function () {
      if (dragMoved) { dragMoved = false; return; }
      if (onOrbClick) onOrbClick();
    });
  }

  function bindUiControls(cbs) {
    if (typeof document !== "undefined" && document.addEventListener) {
      document.addEventListener("visibilitychange", cbs.onVisibility);
      document.addEventListener("click", function (ev) {
        if (!cbs.isPopoverOpen()) return;
        var pop = $("ai-wake-pop");
        var btn = $("ai-wake-menu-btn");
        if (pop && pop.contains && pop.contains(ev.target)) return;
        if (btn && btn.contains && btn.contains(ev.target)) return;
        cbs.onClosePopover();
      });
    }
    var tbtn = $("ai-wake-toggle");
    if (tbtn) tbtn.addEventListener("click", cbs.onToggleClick);
    var minBtn = $("ai-wake-pet-min");
    if (minBtn) minBtn.addEventListener("click", function (ev) { if (ev && ev.stopPropagation) ev.stopPropagation(); cbs.onPetMin(); });
    var fuExitBtn = $("ai-wake-followup-exit");
    if (fuExitBtn) fuExitBtn.addEventListener("click", function (ev) { if (ev && ev.stopPropagation) ev.stopPropagation(); cbs.onFollowupExit(); });
    var petOrb = $("ai-wake-pet-orb");
    if (petOrb) bindPetDrag(petOrb, cbs.posHolder, cbs.onPetClick);
    var petBub = $("ai-wake-pet-bub");
    if (petBub) {
      petBub.addEventListener("click", function () { if (cbs.onBubbleClick) cbs.onBubbleClick(); else if (cbs.onPetClick) cbs.onPetClick(); });
      petBub.addEventListener("mouseenter", function () { if (cbs.onBubbleHover) cbs.onBubbleHover(true); });
      petBub.addEventListener("mouseleave", function () { if (cbs.onBubbleHover) cbs.onBubbleHover(false); });
    }
    var stopTtsBtn = $("ai-wake-pet-stop-tts");
    if (stopTtsBtn) stopTtsBtn.addEventListener("click", function (ev) { if (ev && ev.stopPropagation) ev.stopPropagation(); if (cbs.onStopTts) cbs.onStopTts(); });
    var expandBtn = $("ai-wake-pet-expand");
    if (expandBtn) expandBtn.addEventListener("click", function (ev) { if (ev && ev.stopPropagation) ev.stopPropagation(); cbs.onPetClick(); });
    var petOff = $("ai-wake-pet-off");
    if (petOff) petOff.addEventListener("click", function (ev) { if (ev && ev.stopPropagation) ev.stopPropagation(); cbs.onManualStop(); });
    var petLive = $("ai-wake-pet-live");
    if (petLive) petLive.addEventListener("click", function (ev) { if (ev && ev.stopPropagation) ev.stopPropagation(); if (cbs.onPetLive) cbs.onPetLive(); });
    if (root.addEventListener) {
      root.addEventListener("resize", function () { if (cbs.isPetMode()) applyPetPos($("ai-wake-pet"), cbs.posHolder); });
      root.addEventListener("pagehide", cbs.onUnload);
      root.addEventListener("beforeunload", cbs.onUnload);
    }
    var mbtn = $("ai-wake-menu-btn");
    if (mbtn) mbtn.addEventListener("click", function (ev) {
      if (ev && ev.stopPropagation) ev.stopPropagation();
      var mm = $("ai-model-menu");
      if (mm && !mm.hidden) { mm.hidden = true; if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc("ai-model-menu"); }
      cbs.onMenuToggle();
    });
    var saveBtn = $("ai-wake-save");
    if (saveBtn) saveBtn.addEventListener("click", function () { var inp = $("ai-wake-word"); cbs.onSaveWord(inp ? inp.value : ""); });
    var popEl = $("ai-wake-pop");
    if (popEl) {
      popEl.addEventListener("click", function (ev) {
        var t = ev && ev.target;
        var mNode = t && t.closest ? t.closest("[data-wake-mode]") : null;
        if (mNode) { cbs.onSavePatch({ mode: mNode.getAttribute("data-wake-mode") }); return; }
        var sNode = t && t.closest ? t.closest("[data-wake-sens]") : null;
        if (sNode) cbs.onSavePatch({ sensitivity: sNode.getAttribute("data-wake-sens") });
      });
    }
    var rChk = $("ai-wake-reply");
    if (rChk) rChk.addEventListener("change", function () { cbs.onSavePatch({ reply_enabled: !!rChk.checked }); });
    var fChk = $("ai-wake-followup");
    if (fChk) fChk.addEventListener("change", function () { cbs.onSavePatch({ followup_enabled: !!fChk.checked }); });
    var aChk = $("ai-wake-autostart");
    if (aChk) aChk.addEventListener("change", function () { cbs.onSavePatch({ auto_start: !!aChk.checked }); });
    var cpBtn = $("ai-wake-copy-cmd");
    if (cpBtn) {
      cpBtn.addEventListener("click", function () {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(cbs.getInstallCmd()).catch(function () {});
        }
        cpBtn.textContent = "已复制";
        setTimeout(function () { cpBtn.textContent = "复制安装命令"; }, 1800);
      });
    }
    var wCancel = $("ai-wake-wave-cancel");
    if (wCancel) wCancel.addEventListener("click", cbs.onWaveCancel);
    var wSend = $("ai-wake-wave-send");
    if (wSend) wSend.addEventListener("click", cbs.onWaveSend);
    var barAct = $("ai-wake-bar-act");
    if (barAct) barAct.addEventListener("click", cbs.onBarAct);
  }

  root.DeskAIWakeUI = {
    PET_POS_LS_KEY: PET_POS_LS_KEY,
    ensureMountedDom: ensureMountedDom,
    loadPetPos: loadPetPos,
    applyPetPos: applyPetPos,
    renderPetUi: renderPetUi,
    renderUi: renderUi,
    drawListenWave: drawListenWave,
    bindPetDrag: bindPetDrag,
    bindUiControls: bindUiControls,
  };
})(typeof window !== "undefined" ? window : globalThis);
