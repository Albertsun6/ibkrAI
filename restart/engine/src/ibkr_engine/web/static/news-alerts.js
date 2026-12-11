/* 合天实时股市新闻预警前端控制器（window.DeskNewsAlerts，ADR-0020）：
   管理盯盘右上角弹窗开关、自然女声语音播报开关（统一经由 DeskAITts）、首帧静默水位与增量播报触发。 */
(function (root) {
  "use strict";

  var POPUP_KEY = "desk.newsPopupOn";
  var VOICE_KEY = "desk.newsVoiceOn";

  var popupEnabled = true;
  var voiceEnabled = true;
  var seeded = false;
  var seenAlertIds = {};
  var seenAiIds = {};
  var pendingAiFollowup = {};
  var lastStatus = null;

  function readPref(key, fallback) {
    try {
      if (!root.localStorage) return fallback;
      var raw = root.localStorage.getItem(key);
      if (raw == null) return fallback;
      return raw === "1" || raw === "true";
    } catch (_e) {
      return fallback;
    }
  }

  function writePref(key, val) {
    try {
      if (root.localStorage) root.localStorage.setItem(key, val ? "1" : "0");
    } catch (_e) {}
  }

  popupEnabled = readPref(POPUP_KEY, true);
  voiceEnabled = readPref(VOICE_KEY, true);

  function isPopupEnabled() {
    return !!popupEnabled;
  }

  function isVoiceEnabled() {
    return !!voiceEnabled;
  }

  function unlockTtsIfReady() {
    if (root.DeskAITts && typeof root.DeskAITts.unlockAudio === "function") {
      root.DeskAITts.unlockAudio();
    }
  }

  function syncButtons() {
    if (typeof document === "undefined" || !document.querySelectorAll) return;
    var pBtns = document.querySelectorAll("#news-popup-toggle, [data-news-popup-toggle]");
    for (var i = 0; i < pBtns.length; i++) {
      var pb = pBtns[i];
      if (pb.classList) pb.classList.toggle("is-on", popupEnabled);
      pb.setAttribute("aria-pressed", popupEnabled ? "true" : "false");
      pb.textContent = popupEnabled ? "🔔 弹窗" : "🔕 弹窗";
      pb.setAttribute("data-tip", popupEnabled ? "盯盘突发新闻弹窗：已开启" : "盯盘突发新闻弹窗：已关闭（仅入消息中心）");
    }
    var vBtns = document.querySelectorAll("#news-voice-toggle, [data-news-voice-toggle]");
    for (var j = 0; j < vBtns.length; j++) {
      var vb = vBtns[j];
      if (vb.classList) vb.classList.toggle("is-on", voiceEnabled);
      vb.setAttribute("aria-pressed", voiceEnabled ? "true" : "false");
      vb.textContent = voiceEnabled ? "🔊 播报" : "🔇 播报";
      vb.setAttribute("data-tip", voiceEnabled ? "S 级重大新闻自然女声播报：已开启" : "S 级重大新闻语音播报：已静音");
    }
  }

  function setPopupEnabled(on) {
    popupEnabled = !!on;
    writePref(POPUP_KEY, popupEnabled);
    syncButtons();
    return popupEnabled;
  }

  function setVoiceEnabled(on) {
    voiceEnabled = !!on;
    writePref(VOICE_KEY, voiceEnabled);
    syncButtons();
    if (voiceEnabled) {
      unlockTtsIfReady();
    } else if (root.DeskAITts && typeof root.DeskAITts.stop === "function") {
      root.DeskAITts.stop();
    }
    return voiceEnabled;
  }

  function togglePopup() {
    return setPopupEnabled(!popupEnabled);
  }

  function toggleVoice() {
    return setVoiceEnabled(!voiceEnabled);
  }

  function speakText(text, btnEl, opts) {
    var txt = String(text || "").trim();
    if (!txt) return;
    if (root.DeskAITts && typeof root.DeskAITts.speak === "function") {
      unlockTtsIfReady();
      var o = opts || {};
      root.DeskAITts.speak(txt, { btn: btnEl || null, provider: "auto", full: !!o.full, idleLabel: o.idleLabel });
    }
  }

  function speakFull(text, btnEl) {
    speakText(text, btnEl, { full: true, idleLabel: "🔈 朗读全文" });
  }

  function speakSample(btnEl) {
    speakText("合天实时新闻播报已就绪，重大宏观冲击或持仓突发将第一时间先简明快播，AI 分析完成后自动追加多空判断与理由。", btnEl);
  }

  function applySnapshot(snap) {
    if (!snap || !snap.news_alerts) return;
    var box = snap.news_alerts;
    lastStatus = box;
    var alerts = Array.isArray(box.alerts) ? box.alerts : [];
    if (!seeded) {
      for (var i = 0; i < alerts.length; i++) {
        if (alerts[i] && alerts[i].id) {
          var sid = String(alerts[i].id);
          seenAlertIds[sid] = 1;
          seenAiIds[sid] = 1;
        }
      }
      seeded = true;
      return;
    }
    var now = Date.now();
    // 从旧到新处理新到达的告警与后台 AI 回填更新
    for (var j = alerts.length - 1; j >= 0; j--) {
      var item = alerts[j];
      if (!item || !item.id) continue;
      var id = String(item.id);
      var isS = String(item.tier || "") === "S";
      var aiStage = String(item.ai_stage || "done");
      if (!seenAlertIds[id]) {
        seenAlertIds[id] = 1;
        if (voiceEnabled && isS && root.DeskAITts && typeof root.DeskAITts.enqueueAlert === "function") {
          if (aiStage !== "done") {
            // 第一跳：零等待先播报简明快讯，并登记等待 AI 追加播报
            var quick = String(item.quick_spoken_brief || item.spoken_brief || item.title_zh || item.title || "").trim();
            if (quick) {
              root.DeskAITts.enqueueAlert(quick, {
                dedupeKey: id + ":quick",
                canPlay: isVoiceEnabled,
                maxAgeMs: 60000,
              });
              pendingAiFollowup[id] = now;
            }
          } else {
            // 若在两次快照采样之间已完成 AI 归因且有独立追加稿，仍按两阶段顺序入队（先简明快播，再追加 AI 理由）
            var quickDone = String(item.quick_spoken_brief || "").trim();
            var followupDone = String(item.ai_followup_brief || "").trim();
            if (String(item.via || "") === "llm" && quickDone && followupDone) {
              root.DeskAITts.enqueueAlert(quickDone, {
                dedupeKey: id + ":quick",
                canPlay: isVoiceEnabled,
                maxAgeMs: 60000,
              });
              root.DeskAITts.enqueueAlert(followupDone, {
                dedupeKey: id + ":ai",
                canPlay: isVoiceEnabled,
                maxAgeMs: 90000,
                full: true,
              });
            } else {
              var brief = String(item.spoken_brief || item.title_zh || item.title || "").trim();
              if (brief) {
                root.DeskAITts.enqueueAlert(brief, {
                  dedupeKey: id + ":full",
                  canPlay: isVoiceEnabled,
                  maxAgeMs: 60000,
                  full: true,
                });
              }
            }
            seenAiIds[id] = 1;
          }
        }
        continue;
      }
      // 第二跳：后台 AI 分析完成且在 90s 时效窗内，不打断首跳、无缝排队追加播报 AI 结论与理由
      if (
        pendingAiFollowup[id] &&
        !seenAiIds[id] &&
        aiStage === "done" &&
        voiceEnabled &&
        root.DeskAITts &&
        typeof root.DeskAITts.enqueueAlert === "function"
      ) {
        var age = now - Number(pendingAiFollowup[id] || 0);
        delete pendingAiFollowup[id];
        seenAiIds[id] = 1;
        var followup = String(item.ai_followup_brief || "").trim();
        if (followup && age <= 90000) {
          root.DeskAITts.enqueueAlert(followup, {
            dedupeKey: id + ":ai",
            canPlay: isVoiceEnabled,
            maxAgeMs: 90000,
            full: true,
          });
        }
      }
    }
  }

  function bindGlobal() {
    if (typeof document === "undefined" || !document.addEventListener) return;
    document.addEventListener("click", function (ev) {
      var t = ev && ev.target;
      if (!t || !t.closest) return;
      if (voiceEnabled) unlockTtsIfReady();
      if (t.closest("#news-popup-toggle, [data-news-popup-toggle]")) {
        ev.preventDefault();
        togglePopup();
        return;
      }
      if (t.closest("#news-voice-toggle, [data-news-voice-toggle]")) {
        ev.preventDefault();
        toggleVoice();
        return;
      }
      var testBtn = t.closest("[data-news-tts-test]");
      if (testBtn) {
        ev.preventDefault();
        speakSample(testBtn);
        return;
      }
    });
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", syncButtons);
    } else {
      syncButtons();
    }
  }

  bindGlobal();

  root.DeskNewsAlerts = {
    isPopupEnabled: isPopupEnabled,
    isVoiceEnabled: isVoiceEnabled,
    setPopupEnabled: setPopupEnabled,
    setVoiceEnabled: setVoiceEnabled,
    togglePopup: togglePopup,
    toggleVoice: toggleVoice,
    speakText: speakText,
    speakFull: speakFull,
    speakSample: speakSample,
    applySnapshot: applySnapshot,
    syncButtons: syncButtons,
    lastStatus: function () { return lastStatus; },
  };
})(typeof window !== "undefined" ? window : globalThis);
